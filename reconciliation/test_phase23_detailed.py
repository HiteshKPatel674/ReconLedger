import uuid
from decimal import Decimal
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from django.urls import reverse

from customers.models import Merchant, Customer
from invoices.models import Invoice, InvoiceStatus
from payments.models import PaymentTransaction, PaymentTransactionStatus
from reconciliation.models import ReconciliationRecord, MatchType, ReconciliationStatus
from reconciliation.services import run_reconciliation_for_merchant, confirm_match
from reconciliation.engine import ReconciliationEngine

User = get_user_model()

class Phase23DetailedTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email='test_phase23@example.com', password='foo')
        self.merchant = Merchant.objects.create(owner=self.user, business_name='Test Merchant 23')
        self.customer = Customer.objects.create(merchant=self.merchant, name='Rahul Traders', phone_number='1234567890')
        self.customer2 = Customer.objects.create(merchant=self.merchant, name='Another Customer')
        
        self.userB = User.objects.create_user(email='test_phase23B@example.com', password='foo')
        self.merchantB = Merchant.objects.create(owner=self.userB, business_name='Merchant B')

    def test_1_exact_match(self):
        now = timezone.now()
        # Invoice: INV-001, Amount: 1000
        inv = Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-001', total_amount=Decimal('1000.00'), status=InvoiceStatus.ISSUED, issue_date=now.date())
        # Payment: 1000, Ref contains INV-001, same customer
        pay = PaymentTransaction.objects.create(merchant=self.merchant, customer=self.customer, amount=Decimal('1000.00'), transaction_reference='PAY-INV-001-X', status=PaymentTransactionStatus.SUCCESS, payment_timestamp=now)
        
        run_reconciliation_for_merchant(self.merchant)
        
        rec = ReconciliationRecord.objects.get(payment=pay)
        self.assertGreaterEqual(rec.confidence_score, 90)
        self.assertEqual(rec.match_type, MatchType.EXACT_MATCH)
        self.assertEqual(rec.status, ReconciliationStatus.AUTO_MATCHED)
        self.assertEqual(rec.candidate_invoice, inv)
        # Verify candidate amount vs payment amount
        self.assertEqual(rec.candidate_invoice.total_amount, Decimal('1000.00'))
        self.assertEqual(rec.received_amount, Decimal('1000.00'))

    def test_2_partial_amount(self):
        # Invoice: 120
        inv = Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-002', total_amount=Decimal('120.00'), status=InvoiceStatus.ISSUED)
        # Payment: 60 (same ref to trigger a match)
        pay = PaymentTransaction.objects.create(merchant=self.merchant, customer=self.customer, amount=Decimal('60.00'), transaction_reference='INV-002-PART', status=PaymentTransactionStatus.SUCCESS)
        
        run_reconciliation_for_merchant(self.merchant)
        
        rec = ReconciliationRecord.objects.get(payment=pay)
        # Ensure it is not scored perfectly on amount
        self.assertEqual(rec.match_signals.get('amount', {}).get('score', 0), 10)
        self.assertNotEqual(rec.match_signals.get('amount', {}).get('score', 0), 20)
        
        # Must not be an exact match
        self.assertNotEqual(rec.match_type, MatchType.EXACT_MATCH)
        self.assertEqual(rec.candidate_invoice.total_amount, Decimal('120.00'))
        self.assertEqual(rec.received_amount, Decimal('60.00'))
        
        # Test confirmation of partial match
        confirm_match(rec.id, self.merchant, self.user)
        inv.refresh_from_db()
        self.assertNotEqual(inv.status, InvoiceStatus.PAID)

    def test_3_multiple_candidates(self):
        # Create multiple identical invoices
        invA = Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-A', total_amount=Decimal('120.00'), status=InvoiceStatus.ISSUED)
        invB = Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-B', total_amount=Decimal('120.00'), status=InvoiceStatus.ISSUED)
        invC = Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-C', total_amount=Decimal('120.00'), status=InvoiceStatus.ISSUED)
        
        pay = PaymentTransaction.objects.create(merchant=self.merchant, customer=self.customer, amount=Decimal('60.00'), transaction_reference='PAY-MULTI', status=PaymentTransactionStatus.SUCCESS)
        
        scoreA, _ = ReconciliationEngine.score_candidate(invA, pay)
        scoreB, _ = ReconciliationEngine.score_candidate(invB, pay)
        scoreC, _ = ReconciliationEngine.score_candidate(invC, pay)
        
        # Candidate count must not affect individual scores (they all have identical criteria)
        self.assertEqual(scoreA, scoreB)
        self.assertEqual(scoreB, scoreC)

    def test_4_add_another_candidate(self):
        invA = Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-X', total_amount=Decimal('120.00'), status=InvoiceStatus.ISSUED)
        pay = PaymentTransaction.objects.create(merchant=self.merchant, customer=self.customer, amount=Decimal('60.00'), transaction_reference='PAY-XYZ', status=PaymentTransactionStatus.SUCCESS)
        
        score_before, _ = ReconciliationEngine.score_candidate(invA, pay)
        
        # Add another candidate
        invB = Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-Y', total_amount=Decimal('120.00'), status=InvoiceStatus.ISSUED)
        
        score_after, _ = ReconciliationEngine.score_candidate(invA, pay)
        
        # Scores should remain independent and unchanged
        self.assertEqual(score_before, score_after)

    def test_9_review_queue_includes_unmatched(self):
        # Create an UNMATCHED record
        pay = PaymentTransaction.objects.create(merchant=self.merchant, amount=Decimal('500.00'), transaction_reference='PAY-UNMATCHED-1', status=PaymentTransactionStatus.SUCCESS)
        run_reconciliation_for_merchant(self.merchant)
        
        # Verify it is UNMATCHED
        rec = ReconciliationRecord.objects.get(payment=pay)
        self.assertEqual(rec.status, ReconciliationStatus.UNMATCHED)
        
        # Now hit the API
        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.get(reverse('dashboard-review-queue'))
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Should be in the queue
        self.assertTrue(any(item['id'] == str(rec.id) for item in response.data))

    def test_10_invoice_creation_triggers_reconciliation(self):
        from unittest.mock import patch
        from invoices.services import create_invoice
        
        with patch('reconciliation.tasks.run_reconciliation_task.delay') as mock_delay:
            with self.captureOnCommitCallbacks(execute=True) as callbacks:
                invoice_data = {
                    'invoice_number': 'INV-AUTO-TRIG',
                    'tax_amount': '0.00',
                    'discount_amount': '0.00',
                }
                items_data = [{'name': 'Test Item', 'quantity': 1, 'unit_price': 500.00}]

                # Creating as ISSUED queues reconciliation only after commit.
                inv = create_invoice(
                    self.merchant, self.customer, invoice_data, items_data,
                    status=InvoiceStatus.ISSUED,
                )
                mock_delay.assert_not_called()

            self.assertEqual(len(callbacks), 1)
            mock_delay.assert_called_once_with(self.merchant.id)

    def test_5_selected_candidate_removed_from_alternatives(self):
        invA = Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-AA', total_amount=Decimal('120.00'), status=InvoiceStatus.ISSUED)
        invB = Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-BB', total_amount=Decimal('120.00'), status=InvoiceStatus.ISSUED)
        pay = PaymentTransaction.objects.create(merchant=self.merchant, customer=self.customer, amount=Decimal('120.00'), transaction_reference='INV-AA INV-BB', status=PaymentTransactionStatus.SUCCESS)
        
        run_reconciliation_for_merchant(self.merchant)
        rec = ReconciliationRecord.objects.get(payment=pay)
        
        # Ensure it has alternatives
        self.assertGreater(len(rec.alternative_candidates), 0)
        
        orig_candidate_id = rec.candidate_invoice.id
        target_alt = rec.alternative_candidates[0]
        target_id = uuid.UUID(target_alt['invoice_id'])
        
        # Confirm with alternative
        confirm_match(rec.id, self.merchant, self.user, target_invoice_id=str(target_id))
        rec.refresh_from_db()
        
        # Selected candidate must be the target
        self.assertEqual(rec.candidate_invoice.id, target_id)
        
        # The target must not be in alternatives anymore
        alt_ids = [a['invoice_id'] for a in rec.alternative_candidates]
        self.assertNotIn(str(target_id), alt_ids)
        
        # The original candidate should now be in alternatives
        self.assertIn(str(orig_candidate_id), alt_ids)

    def test_6_candidate_amount_serialization(self):
        inv = Invoice.objects.create(merchant=self.merchant, customer=self.customer, invoice_number='INV-S1', total_amount=Decimal('120.00'), status=InvoiceStatus.ISSUED)
        pay = PaymentTransaction.objects.create(merchant=self.merchant, customer=self.customer, amount=Decimal('60.00'), transaction_reference='INV-S1', status=PaymentTransactionStatus.SUCCESS)
        
        run_reconciliation_for_merchant(self.merchant)
        rec = ReconciliationRecord.objects.get(payment=pay)
        
        client = APIClient()
        client.force_authenticate(user=self.user)
        res = client.get(reverse('reconciliation_detail', kwargs={'pk': rec.id}))
        
        data = res.json()
        self.assertEqual(data['candidate_invoice']['total_amount'], '120.00')

    def test_7_unmatched_payment(self):
        pay = PaymentTransaction.objects.create(merchant=self.merchant, amount=Decimal('5000.00'), transaction_reference='RANDOM-TRX', status=PaymentTransactionStatus.SUCCESS)
        
        run_reconciliation_for_merchant(self.merchant)
        rec = ReconciliationRecord.objects.get(payment=pay)
        
        self.assertEqual(rec.match_type, MatchType.UNMATCHED_PAYMENT)
        self.assertEqual(rec.status, ReconciliationStatus.UNMATCHED)

    def test_8_merchant_isolation(self):
        inv_b = Invoice.objects.create(merchant=self.merchantB, customer=Customer.objects.create(merchant=self.merchantB, name='Cust B'), invoice_number='INV-B01', total_amount=Decimal('500.00'), status=InvoiceStatus.ISSUED)
        pay_a = PaymentTransaction.objects.create(merchant=self.merchant, amount=Decimal('500.00'), transaction_reference='INV-B01', status=PaymentTransactionStatus.SUCCESS)
        
        run_reconciliation_for_merchant(self.merchant)
        rec = ReconciliationRecord.objects.get(payment=pay_a)
        
        # Should not suggest merchantB's invoice
        self.assertIsNone(rec.candidate_invoice)
        self.assertEqual(len(rec.alternative_candidates), 0)
