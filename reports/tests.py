from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status
from decimal import Decimal
from datetime import timedelta
from django.utils import timezone

from authentication.models import User
from customers.models import Customer, Merchant
from invoices.models import Invoice, InvoiceStatus
from payments.models import PaymentRequest, PaymentTransaction, PaymentTransactionStatus
from reconciliation.models import ReconciliationRecord, MatchType, ReconciliationStatus

class ReportAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.merchant_user = User.objects.create_user(email='test@merchant.com', password='password123')
        self.merchant = Merchant.objects.create(owner=self.merchant_user, business_name='Test Merchant', email='test@merchant.com', phone_number='1234567890')
        
        self.other_merchant_user = User.objects.create_user(email='other@merchant.com', password='password123')
        self.other_merchant = Merchant.objects.create(owner=self.other_merchant_user, business_name='Other Merchant', email='other@merchant.com', phone_number='0987654321')
        
        self.customer = Customer.objects.create(merchant=self.merchant, name='Test Customer', email='test@customer.com')
        self.other_customer = Customer.objects.create(merchant=self.other_merchant, name='Other Customer', email='other@customer.com')

        self.client.force_authenticate(user=self.merchant_user)

    def test_empty_report_summary(self):
        response = self.client.get(reverse('report-summary'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['financials']['total_invoiced'], 0)
        self.assertEqual(data['financials']['total_received'], 0)
        self.assertEqual(data['financials']['total_pending'], 0)

    def test_invoice_totals_and_isolation(self):
        Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-1', total_amount=Decimal('100.00'), status=InvoiceStatus.ISSUED, due_date=timezone.now().date() + timedelta(days=5))
        Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-2', total_amount=Decimal('50.00'), status=InvoiceStatus.DRAFT, due_date=timezone.now().date() + timedelta(days=5))
        # Other merchant invoice
        Invoice.objects.create(merchant=self.other_merchant, customer=self.other_customer, invoice_number='INV-OTHER', total_amount=Decimal('500.00'), status=InvoiceStatus.ISSUED, due_date=timezone.now().date() + timedelta(days=5))

        response = self.client.get(reverse('report-summary'))
        data = response.json()
        self.assertEqual(data['financials']['total_invoiced'], 100.00) # Draft should be excluded
        self.assertEqual(data['financials']['total_pending'], 100.00)
        self.assertEqual(data['invoices']['count'], 2)
        self.assertEqual(data['invoices']['draft_count'], 1)
        self.assertEqual(data['invoices']['pending_count'], 1)

    def test_payment_totals_and_isolation(self):
        inv = Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-1', total_amount=Decimal('100.00'), status=InvoiceStatus.ISSUED, due_date=timezone.now().date() + timedelta(days=5))
        pr = PaymentRequest.objects.create(merchant=self.merchant, invoice=inv, amount=Decimal('60.00'), reference='ref1')
        PaymentTransaction.objects.create(merchant=self.merchant, invoice=inv, amount=Decimal('60.00'), applied_amount=Decimal('60.00'), status=PaymentTransactionStatus.SUCCESS, transaction_reference='txn1')
        
        # Failed payment
        PaymentTransaction.objects.create(merchant=self.merchant, invoice=inv, amount=Decimal('20.00'), status=PaymentTransactionStatus.FAILED, transaction_reference='txn_fail')

        # Other merchant payment
        other_pr = PaymentRequest.objects.create(merchant=self.other_merchant, amount=Decimal('500.00'), reference='ref2')
        PaymentTransaction.objects.create(merchant=self.other_merchant, amount=Decimal('500.00'), status=PaymentTransactionStatus.SUCCESS, transaction_reference='txn2')

        response = self.client.get(reverse('report-summary'))
        data = response.json()
        self.assertEqual(data['financials']['total_received'], 60.00)
        self.assertEqual(data['financials']['total_pending'], 40.00)
        self.assertEqual(data['payments']['count'], 2)
        self.assertEqual(data['payments']['success_count'], 1)
        self.assertEqual(data['payments']['failed_count'], 1)

    def test_overdue_invoices(self):
        past_date = timezone.now().date() - timedelta(days=5)
        future_date = timezone.now().date() + timedelta(days=5)
        
        # Overdue
        Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-1', total_amount=Decimal('100.00'), status=InvoiceStatus.ISSUED, due_date=past_date)
        # Not overdue
        Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-2', total_amount=Decimal('100.00'), status=InvoiceStatus.ISSUED, due_date=future_date)
        # Paid (should not be overdue)
        Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-3', total_amount=Decimal('100.00'), status=InvoiceStatus.PAID, due_date=past_date)

        response = self.client.get(reverse('report-overdue'))
        data = response.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['invoice_number'], 'INV-1')
        self.assertEqual(data[0]['days_overdue'], 5)

    def test_top_customers(self):
        inv1 = Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-1', total_amount=Decimal('100.00'), status=InvoiceStatus.ISSUED, due_date=timezone.now().date() + timedelta(days=5))
        pr = PaymentRequest.objects.create(merchant=self.merchant, invoice=inv1, amount=Decimal('60.00'), reference='ref1')
        PaymentTransaction.objects.create(merchant=self.merchant, customer=self.customer, invoice=inv1, amount=Decimal('60.00'), applied_amount=Decimal('60.00'), status=PaymentTransactionStatus.SUCCESS, transaction_reference='txn1')

        customer2 = Customer.objects.create(merchant=self.merchant, name='Customer 2', email='c2@test.com')
        inv2 = Invoice.objects.create(merchant=self.merchant, customer=customer2, invoice_number='INV-2', total_amount=Decimal('200.00'), status=InvoiceStatus.ISSUED, due_date=timezone.now().date() + timedelta(days=5))
        pr2 = PaymentRequest.objects.create(merchant=self.merchant, invoice=inv2, amount=Decimal('200.00'), reference='ref2')
        PaymentTransaction.objects.create(merchant=self.merchant, customer=customer2, invoice=inv2, amount=Decimal('200.00'), applied_amount=Decimal('200.00'), status=PaymentTransactionStatus.SUCCESS, transaction_reference='txn2')

        response = self.client.get(reverse('report-top-customers'))
        data = response.json()
        self.assertEqual(len(data), 2)
        # Sorted by highest received by default
        self.assertEqual(data[0]['name'], 'Customer 2')
        self.assertEqual(data[0]['total_received'], 200.00)
        self.assertEqual(data[1]['name'], 'Test Customer')
        self.assertEqual(data[1]['total_received'], 60.00)
        self.assertEqual(data[1]['pending_amount'], 40.00)

    def test_date_filtering(self):
        response = self.client.get(reverse('report-summary') + '?start_date=2026-08-01&end_date=2026-08-10')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = self.client.get(reverse('report-summary') + '?start_date=2026-08-10&end_date=2026-08-01')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        
    def test_csv_export(self):
        inv = Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-1', total_amount=Decimal('100.00'), status=InvoiceStatus.ISSUED, due_date=timezone.now().date() + timedelta(days=5))
        response = self.client.get(reverse('report-export'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn(b'INV-1', response.content)
