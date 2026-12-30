from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from django.contrib.auth import get_user_model
from decimal import Decimal
from datetime import timedelta
from django.utils import timezone
from customers.models import Merchant, Customer
from invoices.models import Invoice, InvoiceStatus, InvoiceItem
from payments.models import PaymentTransaction, PaymentTransactionStatus, Refund, RefundStatus
from reconciliation.services import run_reconciliation_for_merchant, confirm_match
from reconciliation.models import ReconciliationRecord, ReconciliationStatus
from payments.services import process_refund_in_dev
from customers.serializers import CustomerDetailSerializer

User = get_user_model()

class RefundWorkflowTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="testmerchant@test.com", password="password")
        self.merchant = Merchant.objects.create(
            owner=self.user,
            business_name="Test Merchant",
            currency="INR"
        )
        self.customer = Customer.objects.create(
            merchant=self.merchant,
            name="Test Customer",
            email="cust@test.com"
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def create_invoice(self, amount, invoice_number="INV-001", status=InvoiceStatus.ISSUED):
        inv = Invoice.objects.create(
            merchant=self.merchant,
            customer=self.customer,
            invoice_number=invoice_number,
            total_amount=Decimal(str(amount)),
            status=status,
            issue_date=timezone.now().date(),
            due_date=timezone.now().date() + timedelta(days=7)
        )
        # Add an item so we can match metadata for extra points
        InvoiceItem.objects.create(
            invoice=inv,
            name="Service XYZ",
            quantity=Decimal('1.00'),
            unit_price=Decimal(str(amount))
        )
        inv.recalculate_totals()
        return inv

    def create_payment(self, amount, reference="TXN123", customer=None, status=PaymentTransactionStatus.SUCCESS, narration=""):
        return PaymentTransaction.objects.create(
            merchant=self.merchant,
            amount=Decimal(str(amount)),
            currency="INR",
            source="PAYMENT_GATEWAY",
            provider="internal_simulator",
            provider_transaction_id=reference,
            transaction_reference=reference,
            payment_timestamp=timezone.now(),
            customer=customer,
            status=status,
            applied_amount=Decimal('0.00'),
            metadata={'narration': narration}
        )

    def test_1_exact_match_no_refund(self):
        inv = self.create_invoice(100, "INV-EXACT")
        # To auto-match: amount exactly same (+20), reference has invoice number (+40), customer match (+25), date (+10) -> 95 points
        pay = self.create_payment(100, "INV-EXACT-TXN", customer=self.customer)
        
        run_reconciliation_for_merchant(self.merchant)
        
        rec = ReconciliationRecord.objects.get(payment=pay)
        self.assertEqual(rec.status, ReconciliationStatus.AUTO_MATCHED)
        self.assertEqual(rec.difference_amount, Decimal('0.00'))
        
        pay.refresh_from_db()
        self.assertEqual(pay.applied_amount, Decimal('100.00'))
        self.assertEqual(pay.invoice, inv)
        
        self.assertEqual(Refund.objects.count(), 0)

    def test_2_auto_matched_overpayment(self):
        inv = self.create_invoice(700, "INV-OVER")
        # To auto-match overpayment: amount within 10% (750 on 700) -> (+10)
        # reference (+40), customer (+25), date (+10), metadata (+5) -> 90 points
        pay = self.create_payment(750, "INV-OVER-TXN", customer=self.customer, narration="Payment for Service XYZ")
        
        run_reconciliation_for_merchant(self.merchant)
        
        rec = ReconciliationRecord.objects.get(payment=pay)
        self.assertEqual(rec.status, ReconciliationStatus.AUTO_MATCHED)
        self.assertEqual(rec.difference_amount, Decimal('50.00'))
        
        pay.refresh_from_db()
        self.assertEqual(pay.applied_amount, Decimal('700.00'))
        
        refund = Refund.objects.get(original_payment=pay)
        self.assertEqual(refund.amount, Decimal('50.00'))
        self.assertEqual(refund.status, RefundStatus.PENDING)
        self.assertEqual(refund.invoice, inv)
        self.assertEqual(refund.customer, self.customer)

    def test_3_partial_match_manual_confirm(self):
        inv = self.create_invoice(1000, "INV-PARTIAL")
        # Score < 90 goes to review
        pay = self.create_payment(500, "INV-PARTIAL-TXN") # amount mismatch (-10), customer mismatch (-25) -> score 40+10 = 50 -> goes to UNMATCHED or PENDING_REVIEW
        
        run_reconciliation_for_merchant(self.merchant)
        rec = ReconciliationRecord.objects.get(payment=pay)
        self.assertTrue(rec.status in [ReconciliationStatus.PENDING_REVIEW, ReconciliationStatus.UNMATCHED])
        
        confirm_match(rec.id, self.merchant, self.user, str(inv.id))
        
        rec.refresh_from_db()
        self.assertEqual(rec.status, ReconciliationStatus.CONFIRMED)
        
        pay.refresh_from_db()
        self.assertEqual(pay.applied_amount, Decimal('500.00'))
        
        self.assertEqual(Refund.objects.count(), 0)

    def test_4_overpayment_manual_confirm(self):
        inv = self.create_invoice(500, "INV-OVER-MAN")
        # Score < 90 -> manual confirm
        pay = self.create_payment(600, "INV-OVER-MAN-TXN") 
        
        run_reconciliation_for_merchant(self.merchant)
        rec = ReconciliationRecord.objects.get(payment=pay)
        self.assertTrue(rec.status in [ReconciliationStatus.PENDING_REVIEW, ReconciliationStatus.UNMATCHED])
        
        confirm_match(rec.id, self.merchant, self.user, str(inv.id))
        
        rec.refresh_from_db()
        self.assertEqual(rec.status, ReconciliationStatus.CONFIRMED)
        
        pay.refresh_from_db()
        self.assertEqual(pay.applied_amount, Decimal('500.00'))
        
        refund = Refund.objects.get(original_payment=pay)
        self.assertEqual(refund.amount, Decimal('100.00'))
        self.assertEqual(refund.status, RefundStatus.PENDING)

    def test_5_overpayment_on_partially_paid_invoice(self):
        inv = self.create_invoice(1000, "INV-MULTIPAY")
        
        # Payment 1
        pay1 = self.create_payment(600, "INV-MULTIPAY-1")
        run_reconciliation_for_merchant(self.merchant)
        rec1 = ReconciliationRecord.objects.get(payment=pay1)
        confirm_match(rec1.id, self.merchant, self.user, str(inv.id))
        
        # Payment 2 (overpays by 100)
        pay2 = self.create_payment(500, "INV-MULTIPAY-2")
        run_reconciliation_for_merchant(self.merchant)
        rec2 = ReconciliationRecord.objects.get(payment=pay2)
        confirm_match(rec2.id, self.merchant, self.user, str(inv.id))
        
        pay2.refresh_from_db()
        self.assertEqual(pay2.applied_amount, Decimal('400.00'))
        
        refund = Refund.objects.get(original_payment=pay2)
        self.assertEqual(refund.amount, Decimal('100.00'))
        self.assertEqual(refund.invoice, inv)

    def test_6_no_duplicate_refunds_on_retry(self):
        inv = self.create_invoice(700, "INV-NO-DUP")
        pay = self.create_payment(750, "INV-NO-DUP-TXN", customer=self.customer, narration="Service XYZ")
        
        run_reconciliation_for_merchant(self.merchant)
        self.assertEqual(Refund.objects.count(), 1)
        
        # Run reconciliation again
        run_reconciliation_for_merchant(self.merchant)
        self.assertEqual(Refund.objects.count(), 1)  # Should still be 1

    def test_7_multiple_payments_exceed(self):
        inv = self.create_invoice(500, "INV-M-OVER")
        # Pay exactly
        pay1 = self.create_payment(500, "INV-M-OVER-1", customer=self.customer)
        run_reconciliation_for_merchant(self.merchant)
        
        # Pay again
        pay2 = self.create_payment(200, "INV-M-OVER-2", customer=self.customer)
        run_reconciliation_for_merchant(self.merchant)
        rec2 = ReconciliationRecord.objects.get(payment=pay2)
        confirm_match(rec2.id, self.merchant, self.user, str(inv.id))
        
        pay2.refresh_from_db()
        self.assertEqual(pay2.applied_amount, Decimal('0.00')) # Already fully paid
        
        refund = Refund.objects.get(original_payment=pay2)
        self.assertEqual(refund.amount, Decimal('200.00'))

    def test_8_process_refund_success(self):
        inv = self.create_invoice(700, "INV-PROC")
        pay = self.create_payment(750, "INV-PROC-TXN", customer=self.customer, narration="Service XYZ")
        run_reconciliation_for_merchant(self.merchant)
        
        refund = Refund.objects.get(original_payment=pay)
        self.assertEqual(refund.status, RefundStatus.PENDING)
        
        processed_refund = process_refund_in_dev(refund.id, self.merchant, method='BANK_TRANSFER', reference='REF-123')
        self.assertEqual(processed_refund.status, RefundStatus.REFUNDED)
        self.assertIsNotNone(processed_refund.processed_at)

    def test_9_process_non_pending_refund_fails(self):
        inv = self.create_invoice(700, "INV-FAIL")
        pay = self.create_payment(750, "INV-FAIL-TXN", customer=self.customer, narration="Service XYZ")
        run_reconciliation_for_merchant(self.merchant)
        
        refund = Refund.objects.get(original_payment=pay)
        process_refund_in_dev(refund.id, self.merchant, method='BANK_TRANSFER', reference='REF-123')
        
        # Attempt again
        with self.assertRaisesMessage(ValueError, "Refund is already processed."):
            process_refund_in_dev(refund.id, self.merchant, method='BANK_TRANSFER', reference='REF-123')

    def test_full_refund_marks_original_transaction_refunded(self):
        payment = self.create_payment(100, "FULL-REFUND-TXN", customer=self.customer)
        refund = Refund.objects.create(
            merchant=self.merchant,
            customer=self.customer,
            original_payment=payment,
            amount=Decimal("100.00"),
            status=RefundStatus.PENDING,
        )

        process_refund_in_dev(refund.id, self.merchant, method="BANK_TRANSFER", reference="FULL-REF")

        payment.refresh_from_db()
        self.assertEqual(payment.status, PaymentTransactionStatus.REFUNDED)

    @override_settings(DEBUG=False)
    def test_10_process_refund_prod_fails(self):
        inv = self.create_invoice(700, "INV-PROD")
        pay = self.create_payment(750, "INV-PROD-TXN", customer=self.customer, narration="Service XYZ")
        run_reconciliation_for_merchant(self.merchant)
        
        refund = Refund.objects.get(original_payment=pay)
        
        # API test
        response = self.client.post(f'/api/v1/refunds/{refund.id}/process/')
        self.assertEqual(response.status_code, 404)

    def test_11_serializer_fields_and_12_viewset_list(self):
        inv = self.create_invoice(700, "INV-API")
        pay = self.create_payment(750, "INV-API-TXN", customer=self.customer, narration="Service XYZ")
        run_reconciliation_for_merchant(self.merchant)
        
        # Another merchant
        merchant2 = Merchant.objects.create(
            owner=User.objects.create_user("m2@test.com", "pass"),
            business_name="M2", currency="INR"
        )
        customer2 = Customer.objects.create(merchant=merchant2, name="C2")
        inv2 = Invoice.objects.create(merchant=merchant2, customer=customer2, invoice_number="INV2", total_amount=100, status=InvoiceStatus.ISSUED)
        pay2 = PaymentTransaction.objects.create(
            merchant=merchant2, amount=200, transaction_reference="INV2-TXN2", status='SUCCESS', applied_amount=0, customer=customer2
        )
        run_reconciliation_for_merchant(merchant2)
        rec2 = ReconciliationRecord.objects.get(payment=pay2)
        confirm_match(rec2.id, merchant2, merchant2.owner, str(inv2.id))
        
        response = self.client.get('/api/v1/refunds/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data['results']), 1)
        self.assertEqual(response.data['results'][0]['amount'], '50.00')
        self.assertEqual(response.data['results'][0]['original_payment_reference'], 'INV-API-TXN')

    def test_13_customer_financial_summary(self):
        inv = self.create_invoice(700, "INV-SUMM")
        pay = self.create_payment(900, "INV-SUMM-TXN", customer=self.customer)
        run_reconciliation_for_merchant(self.merchant)
        
        rec = ReconciliationRecord.objects.get(payment=pay)
        confirm_match(rec.id, self.merchant, self.user, str(inv.id))
        
        serializer = CustomerDetailSerializer(self.customer)
        data = serializer.data
        
        self.assertEqual(data['total_invoiced'], Decimal('700.00'))
        self.assertEqual(data['total_received'], Decimal('900.00'))
        self.assertEqual(data['total_applied'], Decimal('700.00'))
        self.assertEqual(data['outstanding_amount'], Decimal('0.00'))
        self.assertEqual(data['overpayment_amount'], Decimal('200.00'))
        self.assertEqual(data['refund_due'], Decimal('200.00'))

    def test_14_rejected_match_no_refund(self):
        pay = self.create_payment(900, "TXN-REJECT", customer=self.customer)
        run_reconciliation_for_merchant(self.merchant)
        
        rec = ReconciliationRecord.objects.get(payment=pay)
        rec.status = ReconciliationStatus.REJECTED
        rec.save()
        
        self.assertEqual(Refund.objects.count(), 0)

    def test_15_refund_detail_returns_explanation_breakdown_and_audit_timeline(self):
        inv = self.create_invoice(700, "INV-EXP-DETAIL")
        pay = self.create_payment(900, "INV-EXP-DETAIL-TXN", customer=self.customer)
        run_reconciliation_for_merchant(self.merchant)
        rec = ReconciliationRecord.objects.get(payment=pay)
        confirm_match(rec.id, self.merchant, self.user, str(inv.id))
        refund = Refund.objects.get(original_payment=pay)

        res = self.client.get(f'/api/v1/refunds/{refund.id}/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['origin_type'], 'OVERPAYMENT')
        self.assertIn('900.00', res.data['explanation'])
        self.assertIn('200.00', res.data['explanation'])
        self.assertEqual(res.data['financial_breakdown']['original_payment_amount'], '900.00')
        self.assertEqual(res.data['financial_breakdown']['original_payment_applied_amount'], '700.00')
        self.assertEqual(res.data['financial_breakdown']['original_payment_unapplied_amount'], '200.00')
        self.assertEqual(res.data['financial_breakdown']['invoice_total_amount'], '700.00')
        self.assertEqual(res.data['financial_breakdown']['refund_amount'], '200.00')
        self.assertFalse(res.data['financial_breakdown']['is_full_refund'])
        self.assertEqual(res.data['customer_detail']['name'], self.customer.name)
        self.assertIsNotNone(res.data['reconciliation_summary'])
        events = [e['event'] for e in res.data['audit_timeline']]
        self.assertIn('PAYMENT_RECEIVED', events)
        self.assertIn('REFUND_OBLIGATION_CREATED', events)
        self.assertIn('not integrated', res.data['settlement_disclaimer'].lower())

        # Cross-merchant access to refund detail must return 404
        other_user = User.objects.create_user(email="other_ref@test.com", password="pw")
        Merchant.objects.create(owner=other_user, business_name="Other Biz", currency="INR")
        other_client = APIClient()
        other_client.force_authenticate(user=other_user)
        self.assertEqual(other_client.get(f'/api/v1/refunds/{refund.id}/').status_code, 404)
