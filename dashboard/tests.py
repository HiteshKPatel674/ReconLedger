from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status
from decimal import Decimal
from django.contrib.auth import get_user_model
import datetime

from customers.models import Merchant, Customer
from invoices.models import Invoice, InvoiceStatus
from payments.models import PaymentTransaction, PaymentTransactionStatus
from reconciliation.models import ReconciliationRecord, MatchType, ReconciliationStatus

User = get_user_model()

class DashboardTests(TestCase):
    def setUp(self):
        self.userA = User.objects.create_user(email='merchA@test.com', password='foo')
        self.merchantA = Merchant.objects.create(owner=self.userA, business_name='Biz A')
        
        self.userB = User.objects.create_user(email='merchB@test.com', password='foo')
        self.merchantB = Merchant.objects.create(owner=self.userB, business_name='Biz B')
        
        self.clientA = APIClient()
        self.clientA.force_authenticate(user=self.userA)
        
        self.clientB = APIClient()
        self.clientB.force_authenticate(user=self.userB)
        
    def test_scenario_a_empty_dashboard(self):
        # 1. Empty dashboard. 11. Empty merchant dashboard.
        res = self.clientA.get(reverse('dashboard-summary'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        
        data = res.data
        self.assertEqual(data['total_invoiced_value'], '0.00')
        self.assertEqual(data['total_received'], '0.00')
        self.assertEqual(data['total_outstanding'], '0.00')
        self.assertEqual(data['review_required_count'], 0)
        self.assertEqual(len(data['outstanding_customers']), 0)
        self.assertEqual(len(data['recent_payments']), 0)
        self.assertEqual(len(data['recent_reconciliations']), 0)
        self.assertEqual(len(data['overdue_invoices']), 0)

    def test_scenarios_b_c_d_e_invoices_and_payments(self):
        # Setup for B, C, D
        customer = Customer.objects.create(merchant=self.merchantA, name='Cust A')
        
        # 2. Invoice creation (SCENARIO B)
        invoice = Invoice.objects.create(
            merchant=self.merchantA, customer=customer, 
            invoice_number='INV-TEST-01', total_amount=Decimal('100.00'),
            status=InvoiceStatus.ISSUED
        )
        
        res = self.clientA.get(reverse('dashboard-summary'))
        self.assertEqual(res.data['total_invoiced_value'], '100.00')
        self.assertEqual(res.data['total_received'], '0.00')
        self.assertEqual(res.data['total_outstanding'], '100.00')
        self.assertEqual(len(res.data['outstanding_customers']), 1)
        self.assertEqual(res.data['outstanding_customers'][0]['outstanding_amount'], '100.00')

        # 3. Partial payment (SCENARIO C)
        payment1 = PaymentTransaction.objects.create(
            merchant=self.merchantA, invoice=invoice, amount=Decimal('60.00'), applied_amount=Decimal('60.00'), customer=customer,
            status=PaymentTransactionStatus.SUCCESS, transaction_reference='txn1'
        )
        # Assuming reconciliation happens, we don't need to manually create reconciliation 
        # for total_received since it looks at payment status=SUCCESS. 
        # But outstanding_amount uses CustomerSerializer logic which looks at SUCCESS payments.
        
        res = self.clientA.get(reverse('dashboard-summary'))
        self.assertEqual(res.data['total_invoiced_value'], '100.00')
        self.assertEqual(res.data['total_received'], '60.00')
        self.assertEqual(res.data['total_outstanding'], '40.00')
        self.assertEqual(res.data['outstanding_customers'][0]['outstanding_amount'], '40.00')
        self.assertEqual(res.data['outstanding_customers'][0]['payment_status'], 'PAYMENT PENDING')

        # 4. Full payment / Additional payment (SCENARIO D)
        payment2 = PaymentTransaction.objects.create(
            merchant=self.merchantA, invoice=invoice, amount=Decimal('40.00'), applied_amount=Decimal('40.00'), customer=customer,
            status=PaymentTransactionStatus.SUCCESS, transaction_reference='txn2'
        )
        # Mark invoice as PAID to mimic real workflow
        invoice.status = InvoiceStatus.PAID
        invoice.save()

        res = self.clientA.get(reverse('dashboard-summary'))
        self.assertEqual(res.data['total_invoiced_value'], '100.00')
        self.assertEqual(res.data['total_received'], '100.00')
        self.assertEqual(res.data['total_outstanding'], '0.00')
        self.assertEqual(len(res.data['outstanding_customers']), 0)
        self.assertEqual(res.data['invoices_by_status']['PAID'], 1)

        # 5. Review queue count (SCENARIO E)
        ReconciliationRecord.objects.create(
            merchant=self.merchantA, candidate_invoice=invoice, payment=payment1,
            match_type=MatchType.POSSIBLE_MATCH, status=ReconciliationStatus.PENDING_REVIEW,
            expected_amount=Decimal('100.00'), received_amount=Decimal('60.00'), confidence_score=80
        )
        res = self.clientA.get(reverse('dashboard-summary'))
        self.assertEqual(res.data['review_required_count'], 1)
        self.assertEqual(len(res.data['recent_reconciliations']), 1)

    def test_scenario_f_merchant_isolation(self):
        customerA = Customer.objects.create(merchant=self.merchantA, name='Cust A')
        Invoice.objects.create(
            merchant=self.merchantA, customer=customerA, 
            invoice_number='INV-A', total_amount=Decimal('500.00'),
            status=InvoiceStatus.ISSUED
        )
        
        resB = self.clientB.get(reverse('dashboard-summary'))
        self.assertEqual(resB.data['total_invoiced_value'], '0.00')
        self.assertEqual(resB.data['total_outstanding'], '0.00')
        self.assertEqual(len(resB.data['outstanding_customers']), 0)
        self.assertEqual(resB.data['invoices_by_status']['ISSUED'], 0)

    def test_scenario_g_overdue_invoices(self):
        customer = Customer.objects.create(merchant=self.merchantA, name='Cust G')
        past_date = datetime.date.today() - datetime.timedelta(days=5)
        
        inv = Invoice.objects.create(
            merchant=self.merchantA, customer=customer, 
            invoice_number='INV-OVER', total_amount=Decimal('200.00'),
            status=InvoiceStatus.ISSUED, due_date=past_date
        )
        
        res = self.clientA.get(reverse('dashboard-summary'))
        self.assertEqual(len(res.data['overdue_invoices']), 1)
        self.assertEqual(res.data['overdue_invoices'][0]['invoice_number'], 'INV-OVER')
        self.assertEqual(res.data['overdue_invoices'][0]['status'], 'OVERDUE')
        
        # Verify db status hasn't changed
        inv.refresh_from_db()
        self.assertEqual(inv.status, InvoiceStatus.ISSUED)

    def test_scenario_h_payment_trend(self):
        payment = PaymentTransaction.objects.create(
            merchant=self.merchantA, amount=Decimal('250.00'),
            status=PaymentTransactionStatus.SUCCESS, transaction_reference='txn3'
        )
        # Payment trend should include today
        res = self.clientA.get(reverse('dashboard-summary'))
        trend = res.data['payment_trend']
        self.assertEqual(len(trend), 7)
        # The last one is today
        self.assertEqual(trend[-1]['received'], '250.00')

    def test_review_queue_isolation_and_sorting(self):
        customer = Customer.objects.create(merchant=self.merchantA, name='Cust A')
        invoice = Invoice.objects.create(
            merchant=self.merchantA, customer=customer, 
            invoice_number='INV-1', total_amount=Decimal('1000.00'),
            status=InvoiceStatus.ISSUED
        )
        payment = PaymentTransaction.objects.create(
            merchant=self.merchantA, amount=Decimal('1000.00'),
            status=PaymentTransactionStatus.SUCCESS
        )
        record = ReconciliationRecord.objects.create(
            merchant=self.merchantA, candidate_invoice=invoice, payment=payment,
            match_type=MatchType.POSSIBLE_MATCH, status=ReconciliationStatus.PENDING_REVIEW,
            expected_amount=Decimal('1000.00'), received_amount=Decimal('1000.00'), confidence_score=95
        )
        
        ReconciliationRecord.objects.create(
            merchant=self.merchantA, match_type=MatchType.POSSIBLE_MATCH,
            status=ReconciliationStatus.PENDING_REVIEW, confidence_score=40
        )
        ReconciliationRecord.objects.create(
            merchant=self.merchantA, match_type=MatchType.UNMATCHED_PAYMENT,
            status=ReconciliationStatus.PENDING_REVIEW, received_amount=Decimal('500.00')
        )
        
        res = self.clientA.get(reverse('dashboard-review-queue'))
        self.assertEqual(len(res.data), 3)
        self.assertEqual(res.data[0]['review_priority'], 'HIGH')
        self.assertEqual(res.data[1]['review_priority'], 'MEDIUM')
        self.assertEqual(res.data[2]['review_priority'], 'LOW')
        
        resB = self.clientB.get(reverse('dashboard-review-queue'))
        self.assertEqual(len(resB.data), 0)

    def test_newly_registered_merchant_dashboard_end_to_end(self):
        # 1. Register new merchant through API
        new_merchant_data = {
            'email': 'brand_new_merchant@example.com',
            'password': 'StrongPassword123!',
            'password_confirm': 'StrongPassword123!',
            'first_name': 'New',
            'last_name': 'Merchant'
        }
        reg_res = self.client.post(reverse('auth_register'), new_merchant_data)
        self.assertEqual(reg_res.status_code, status.HTTP_201_CREATED)

        # 2. Login to get JWT
        login_res = self.client.post(reverse('auth_login'), {
            'email': new_merchant_data['email'],
            'password': new_merchant_data['password']
        })
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        token = login_res.data['access']

        # 3. Request Dashboard Summary
        new_client = APIClient()
        new_client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        dash_res = new_client.get(reverse('dashboard-summary'))
        
        self.assertEqual(dash_res.status_code, status.HTTP_200_OK)
        self.assertEqual(dash_res.data['total_invoiced_value'], '0.00')
        self.assertEqual(dash_res.data['total_received'], '0.00')
        self.assertEqual(dash_res.data['total_outstanding'], '0.00')
        self.assertEqual(dash_res.data['review_required_count'], 0)
        self.assertEqual(len(dash_res.data['outstanding_customers']), 0)
        self.assertEqual(len(dash_res.data['recent_payments']), 0)
        self.assertEqual(len(dash_res.data['recent_reconciliations']), 0)

    def test_merchant_lifecycle_and_switching_isolation(self):
        # Merchant A creates data
        custA = Customer.objects.create(merchant=self.merchantA, name='Hitesh')
        invA = Invoice.objects.create(
            merchant=self.merchantA,
            customer=custA,
            invoice_number='INV-500',
            total_amount=Decimal('500.00'),
            status=InvoiceStatus.PAID
        )
        PaymentTransaction.objects.create(
            merchant=self.merchantA,
            customer=custA,
            invoice=invA,
            amount=Decimal('500.00'),
            status=PaymentTransactionStatus.SUCCESS,
            transaction_reference='TXN-500'
        )

        # Merchant A dashboard shows 500
        resA = self.clientA.get(reverse('dashboard-summary'))
        self.assertEqual(resA.status_code, status.HTTP_200_OK)
        self.assertEqual(resA.data['total_invoiced_value'], '500.00')
        self.assertEqual(resA.data['total_received'], '500.00')

        # Merchant B dashboard is completely empty
        resB = self.clientB.get(reverse('dashboard-summary'))
        self.assertEqual(resB.status_code, status.HTTP_200_OK)
        self.assertEqual(resB.data['total_invoiced_value'], '0.00')
        self.assertEqual(resB.data['total_received'], '0.00')
        self.assertEqual(len(resB.data['recent_payments']), 0)

        # Switch back to Merchant A - data is intact
        resA2 = self.clientA.get(reverse('dashboard-summary'))
        self.assertEqual(resA2.data['total_invoiced_value'], '500.00')
        self.assertEqual(resA2.data['total_received'], '500.00')

    def test_outstanding_customers_sort_numerically_not_lexicographically(self):
        # FI-01 regression: 1000.00 must sort before 900.00 (not '900.00' > '1000.00')
        cust_900 = Customer.objects.create(merchant=self.merchantA, name='Cust 900')
        cust_1000 = Customer.objects.create(merchant=self.merchantA, name='Cust 1000')
        Invoice.objects.create(
            merchant=self.merchantA, customer=cust_900, invoice_number='INV-900',
            total_amount=Decimal('900.00'), status=InvoiceStatus.ISSUED,
        )
        Invoice.objects.create(
            merchant=self.merchantA, customer=cust_1000, invoice_number='INV-1000',
            total_amount=Decimal('1000.00'), status=InvoiceStatus.ISSUED,
        )
        res = self.clientA.get(reverse('dashboard-summary'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        names = [c['name'] for c in res.data['outstanding_customers']]
        self.assertEqual(names[:2], ['Cust 1000', 'Cust 900'])

    def test_unpaid_and_partially_paid_invoice_counts_are_canonical(self):
        # FI-02 regression: partial ISSUED invoice is NOT counted as unpaid; OVERDUE unpaid IS counted
        cust = Customer.objects.create(merchant=self.merchantA, name='Canonical Cust')
        Invoice.objects.create(
            merchant=self.merchantA, customer=cust, invoice_number='INV-UNP-1',
            total_amount=Decimal('100.00'), status=InvoiceStatus.ISSUED,
        )
        Invoice.objects.create(
            merchant=self.merchantA, customer=cust, invoice_number='INV-OVD-1',
            total_amount=Decimal('150.00'), status=InvoiceStatus.OVERDUE,
        )
        inv_part = Invoice.objects.create(
            merchant=self.merchantA, customer=cust, invoice_number='INV-PART-1',
            total_amount=Decimal('200.00'), status=InvoiceStatus.ISSUED,
        )
        PaymentTransaction.objects.create(
            merchant=self.merchantA, customer=cust, invoice=inv_part,
            amount=Decimal('50.00'), applied_amount=Decimal('50.00'),
            status=PaymentTransactionStatus.SUCCESS, transaction_reference='TXN-PART-1',
        )
        res = self.clientA.get(reverse('dashboard-summary'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['unpaid_invoices'], 2)
        self.assertEqual(res.data['partially_paid_invoices'], 1)
