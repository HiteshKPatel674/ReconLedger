import uuid
from unittest.mock import patch
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from datetime import timedelta
from rest_framework.test import APIClient, APITestCase
from invoices.services import create_invoice
from rest_framework import status
from decimal import Decimal
from customers.models import Merchant, Customer
from invoices.models import Invoice, InvoiceItem, InvoiceStatus
from .models import (
    PaymentRequest,
    PaymentTransaction,
    PaymentRequestStatus,
    PaymentTransactionStatus,
    Refund,
    RefundStatus,
    StatementImportJob,
    StatementImportJobStatus,
)
from .services import create_payment_request, cancel_payment_request, generate_payment_request_qr_uri, MockPaymentProvider, process_refund_in_dev
from .ingestion import PaymentIngestionService
from .models import PaymentSource
from django.utils import timezone
from .tasks import process_statement_import_job

User = get_user_model()

class PaymentTests(TestCase):
    def setUp(self):
        self.userA = User.objects.create_user(email='merchA@example.com', password='foo')
        self.userB = User.objects.create_user(email='merchB@example.com', password='foo')
        
        self.merchantA = Merchant.objects.create(owner=self.userA, business_name='Biz A', merchant_upi_id='mabiz@upi')
        self.merchantB = Merchant.objects.create(owner=self.userB, business_name='Biz B', merchant_upi_id='mbbiz@upi')
        
        self.customerA = Customer.objects.create(merchant=self.merchantA, name='Cust A')
        self.customerB = Customer.objects.create(merchant=self.merchantB, name='Cust B')
        
        self.invoiceA = Invoice.objects.create(merchant=self.merchantA, customer=self.customerA, invoice_number='INV-1', total_amount=Decimal('500.00'), status=InvoiceStatus.ISSUED)
        InvoiceItem.objects.create(invoice=self.invoiceA, name='Item', quantity=1, unit_price=Decimal('500.00'), total_price=Decimal('500.00'))
        
        self.invoiceB = Invoice.objects.create(merchant=self.merchantB, customer=self.customerB, invoice_number='INV-B1', total_amount=Decimal('200.00'))

        self.clientA = APIClient()
        self.clientA.force_authenticate(user=self.userA)
        self.clientB = APIClient()
        self.clientB.force_authenticate(user=self.userB)

        self.pr_list_url = reverse('payment_request_list_create')

    # PAYMENT REQUEST TESTS
    def test_create_payment_request(self):
        pr = create_payment_request(self.merchantA, Decimal('30.00'))
        self.assertEqual(pr.amount, Decimal('30.00'))
        self.assertIsNone(pr.invoice)

    def test_request_without_invoice(self):
        response = self.clientA.post(self.pr_list_url, {'amount': '30.00', 'customer': str(self.customerA.pk)})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('invoice', response.data)

    def test_payment_request_api_requires_customer_and_matching_invoice(self):
        other_customer = Customer.objects.create(merchant=self.merchantA, name='Other customer')
        missing_customer = self.clientA.post(self.pr_list_url, {
            'amount': '100.00', 'invoice': str(self.invoiceA.pk),
        })
        self.assertEqual(missing_customer.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('customer', missing_customer.data)

        mismatch = self.clientA.post(self.pr_list_url, {
            'amount': '100.00', 'customer': str(other_customer.pk), 'invoice': str(self.invoiceA.pk),
        })
        self.assertEqual(mismatch.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Invoice customer does not match', mismatch.data['detail'])

        valid = self.clientA.post(self.pr_list_url, {
            'amount': '100.00', 'customer': str(self.customerA.pk), 'invoice': str(self.invoiceA.pk),
        })
        self.assertEqual(valid.status_code, status.HTTP_201_CREATED, valid.data)

    def test_merchant_can_confirm_cash_received_for_request(self):
        request = create_payment_request(self.merchantA, Decimal('125.00'), customer=self.customerA, invoice=self.invoiceA)
        url = reverse('payment_request_confirm_cash', kwargs={'pk': request.pk})

        response = self.clientA.post(url)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        request.refresh_from_db()
        payment = PaymentTransaction.objects.get(metadata__payment_request_id=str(request.pk))
        self.assertEqual(request.status, PaymentRequestStatus.COMPLETED)
        self.assertEqual(payment.status, PaymentTransactionStatus.SUCCESS)
        self.assertEqual(payment.source, PaymentSource.CASH)
        self.assertEqual(payment.payment_method, 'CASH')
        self.assertEqual(payment.invoice, self.invoiceA)
        self.assertEqual(payment.customer, self.customerA)
        self.assertEqual(payment.applied_amount, Decimal('125.00'))
        self.assertNotEqual(response.data['reconciliation_state'], 'Not processed')

    @patch('payments.views.run_reconciliation_for_merchant', side_effect=RuntimeError('reconciliation unavailable'))
    def test_cash_is_recorded_even_if_reconciliation_fails(self, _mock_reconcile):
        request = create_payment_request(self.merchantA, Decimal('30.00'))
        response = self.clientA.post(reverse('payment_request_confirm_cash', kwargs={'pk': request.pk}))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertIn('reconciliation_warning', response.data)
        request.refresh_from_db()
        self.assertEqual(request.status, PaymentRequestStatus.COMPLETED)
        self.assertEqual(PaymentTransaction.objects.filter(metadata__payment_request_id=str(request.pk)).count(), 1)

    def test_cash_confirmation_is_merchant_scoped_and_one_time(self):
        request = create_payment_request(self.merchantA, Decimal('30.00'))
        url = reverse('payment_request_confirm_cash', kwargs={'pk': request.pk})

        self.assertEqual(self.clientB.post(url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.clientA.post(url).status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.clientA.post(url).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(PaymentTransaction.objects.filter(metadata__payment_request_id=str(request.pk)).count(), 1)

    def test_unlinked_payment_api_includes_candidate_invoice_matches(self):
        payment = PaymentTransaction.objects.create(
            merchant=self.merchantA,
            amount=Decimal('100.00'),
            currency='INR',
            source=PaymentSource.BANK,
            provider='SBI',
            transaction_reference='UNLINKED-CANDIDATES-1',
            status=PaymentTransactionStatus.SUCCESS,
        )
        from reconciliation.models import ReconciliationRecord, MatchType, ReconciliationStatus
        record = ReconciliationRecord.objects.create(
            merchant=self.merchantA,
            payment=payment,
            candidate_invoice=self.invoiceA,
            match_type=MatchType.POSSIBLE_MATCH,
            status=ReconciliationStatus.PENDING_REVIEW,
            confidence_score=75,
            alternative_candidates=[{
                'invoice_id': str(self.invoiceA.pk),
                'invoice_number': 'INV-ALT',
                'customer_name': self.customerA.name,
                'amount': 500,
                'score': 62,
            }],
        )

        response = self.clientA.get(reverse('payment_transaction_list'))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payload = next(row for row in response.data['results'] if row['id'] == str(payment.pk))
        self.assertEqual(payload['reconciliation_record_id'], str(record.pk))
        self.assertEqual(payload['candidate_matches'][0]['invoice_number'], 'INV-1')
        self.assertEqual(payload['candidate_matches'][0]['score'], 75)
        self.assertEqual(payload['candidate_matches'][1]['invoice_number'], 'INV-ALT')

    def test_request_with_invoice(self):
        res = self.clientA.post(self.pr_list_url, {'amount': '30.00', 'customer': self.customerA.id, 'invoice': self.invoiceA.id})
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['invoice'], self.invoiceA.id)

    def test_request_with_customer(self):
        res = self.clientA.post(self.pr_list_url, {'amount': '30.00', 'customer': self.customerA.id})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('invoice', res.data)

    def test_customer_ownership_validation(self):
        with self.assertRaises(ValueError):
            create_payment_request(self.merchantA, Decimal('30.00'), customer=self.customerB)

    def test_invoice_ownership_validation(self):
        with self.assertRaises(ValueError):
            create_payment_request(self.merchantA, Decimal('30.00'), invoice=self.invoiceB)

    def test_customer_invoice_mismatch_rejection(self):
        customerA2 = Customer.objects.create(merchant=self.merchantA, name='Cust A2')
        with self.assertRaises(ValueError):
            create_payment_request(self.merchantA, Decimal('30.00'), customer=customerA2, invoice=self.invoiceA)

    def test_amount_must_be_positive(self):
        with self.assertRaises(ValueError):
            create_payment_request(self.merchantA, Decimal('-30.00'))

    def test_request_cannot_exceed_invoice_remaining_amount(self):
        with self.assertRaises(ValueError):
            create_payment_request(self.merchantA, Decimal('501.00'), invoice=self.invoiceA)

    def test_missing_merchant_upi_id_prevents_qr_generation(self):
        self.merchantA.merchant_upi_id = ''
        self.merchantA.save()
        pr = create_payment_request(self.merchantA, Decimal('30.00'))
        with self.assertRaises(ValueError):
            generate_payment_request_qr_uri(pr)

    # QR TESTS
    def test_correct_upi_uri_generated(self):
        pr = create_payment_request(self.merchantA, Decimal('30.00'))
        uri = generate_payment_request_qr_uri(pr)
        self.assertIn('mabiz%40upi', uri)
        self.assertIn('30.00', uri)
        self.assertIn('INR', uri)
        self.assertIn('Biz%20A', uri)

    def test_qr_cannot_be_generated_for_another_merchants_request(self):
        pr = create_payment_request(self.merchantA, Decimal('30.00'))
        qr_url = reverse('payment_request_qr', kwargs={'pk': pr.id})
        res = self.clientB.get(qr_url)
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    # PAYMENT TRANSACTION
    def test_successful_payment_creation_and_immutability(self):
        pr = create_payment_request(self.merchantA, Decimal('30.00'))
        tx = MockPaymentProvider.simulate_success(pr, 'TX123', 'UTR123')
        self.assertEqual(tx.status, PaymentTransactionStatus.SUCCESS)
        pr.refresh_from_db()
        self.assertEqual(pr.status, PaymentRequestStatus.COMPLETED)

    def test_reconciliation_task_is_dispatched_after_payment_request_commit(self):
        request = create_payment_request(self.merchantA, Decimal('30.00'))
        with patch('payments.services.run_reconciliation_task.delay') as delay:
            with self.captureOnCommitCallbacks(execute=True) as callbacks:
                MockPaymentProvider.simulate_success(request, 'COMMIT-TX', 'COMMIT-UTR')
                delay.assert_not_called()
            self.assertEqual(len(callbacks), 1)
            delay.assert_called_once_with(self.merchantA.pk)

    def test_statement_import_task_ignores_duplicate_delivery_after_terminal_state(self):
        job = StatementImportJob.objects.create(
            merchant=self.merchantA,
            provider='HDFC',
            filename='statement.csv',
            file_content='fixture',
        )
        with patch('payments.tasks.BankStatementImportService.import_statement_for_job') as import_job, \
                patch('payments.tasks.run_reconciliation_for_merchant'):
            first = process_statement_import_job.apply(args=(str(job.pk),)).get()
            second = process_statement_import_job.apply(args=(str(job.pk),)).get()

        job.refresh_from_db()
        self.assertEqual(first, StatementImportJobStatus.COMPLETED)
        self.assertEqual(second, StatementImportJobStatus.COMPLETED)
        self.assertEqual(job.status, StatementImportJobStatus.COMPLETED)
        import_job.assert_called_once()

    def test_statement_import_reconciliation_failure_rolls_back_import_counters(self):
        job = StatementImportJob.objects.create(
            merchant=self.merchantA,
            provider='HDFC',
            filename='statement.csv',
            file_content='fixture',
        )

        def mark_one_imported(import_job, adapter_class):
            import_job.created = 1
            import_job.save(update_fields=['created', 'updated_at'])

        with patch(
            'payments.tasks.BankStatementImportService.import_statement_for_job',
            side_effect=mark_one_imported,
        ), patch(
            'payments.tasks.run_reconciliation_for_merchant',
            side_effect=RuntimeError('synthetic reconciliation failure'),
        ):
            result = process_statement_import_job.apply(args=(str(job.pk),)).get()

        job.refresh_from_db()
        self.assertEqual(result, StatementImportJobStatus.FAILED)
        self.assertEqual(job.status, StatementImportJobStatus.FAILED)
        self.assertEqual(job.created, 0)
        self.assertEqual(len(job.errors), 1)

    def test_failed_cancelled_payment_not_implemented_via_mock(self):
        # Mock currently only supports success per instructions
        pass

    def test_unmatched_transaction(self):
        pr = create_payment_request(self.merchantA, Decimal('30.00'))
        tx = MockPaymentProvider.simulate_success(pr, 'TX123', 'UTR123')
        self.assertIsNone(tx.invoice)

    def test_multiple_payments_against_invoice(self):
        pr1 = create_payment_request(self.merchantA, Decimal('100.00'), invoice=self.invoiceA)
        MockPaymentProvider.simulate_success(pr1, 'TX1', 'UTR1')
        pr2 = create_payment_request(self.merchantA, Decimal('150.00'), invoice=self.invoiceA)
        MockPaymentProvider.simulate_success(pr2, 'TX2', 'UTR2')
        self.assertEqual(PaymentTransaction.objects.filter(invoice=self.invoiceA).count(), 2)

    def test_open_payment_requests_cannot_reserve_more_than_invoice_outstanding(self):
        create_payment_request(self.merchantA, Decimal('400.00'), invoice=self.invoiceA)
        with self.assertRaisesMessage(ValueError, "exceeds remaining invoice balance"):
            create_payment_request(self.merchantA, Decimal('150.00'), invoice=self.invoiceA)

    def test_capture_after_outstanding_decreases_tracks_actual_excess(self):
        request = create_payment_request(self.merchantA, Decimal('300.00'), invoice=self.invoiceA)
        PaymentIngestionService.ingest_transaction(
            merchant=self.merchantA,
            amount=Decimal('250.00'),
            currency='INR',
            source=PaymentSource.BANK,
            payment_method='NEFT',
            provider='independent-capture',
            provider_transaction_id='CAPTURE-BEFORE-REQUEST',
            transaction_reference='CAPTURE-BEFORE-REQUEST',
            target_invoice=self.invoiceA,
        )

        captured = MockPaymentProvider.simulate_success(request, 'CAPTURE-REQUEST', 'UTR-CAPTURE-REQUEST')

        self.assertEqual(captured.applied_amount, Decimal('250.00'))
        refund = Refund.objects.get(original_payment=captured)
        self.assertEqual(refund.amount, Decimal('50.00'))
        self.assertEqual(refund.status, RefundStatus.PENDING)

    # IDEMPOTENCY
    def test_same_provider_transaction_processed_twice(self):
        pr = create_payment_request(self.merchantA, Decimal('30.00'))
        tx1 = MockPaymentProvider.simulate_success(pr, 'TX123', 'UTR123')
        tx2 = MockPaymentProvider.simulate_success(pr, 'TX123', 'UTR123') # Already completed actually, but let's test idempotency explicitly
        self.assertEqual(tx1.id, tx2.id)

    def test_provider_transaction_retry_with_conflicting_payload_is_rejected(self):
        first_request = create_payment_request(self.merchantA, Decimal('30.00'))
        other_request = create_payment_request(self.merchantA, Decimal('40.00'))
        MockPaymentProvider.simulate_success(first_request, 'TX-CONFLICT', 'UTR-1')

        with self.assertRaisesMessage(ValueError, "Provider transaction ID was already used"):
            MockPaymentProvider.simulate_success(other_request, 'TX-CONFLICT', 'UTR-2')

    def _create_refundable_payment(self, amount=Decimal("500.00"), invoice=None):
        return PaymentIngestionService.ingest_transaction(
            merchant=self.merchantA, amount=amount, currency="INR",
            source=PaymentSource.BANK, payment_method="NEFT",
            provider="refund-test", provider_transaction_id=uuid.uuid4().hex,
            transaction_reference=uuid.uuid4().hex, target_invoice=invoice,
        )

    def test_failed_and_cancelled_refunds_cannot_be_processed(self):
        for status_value in (RefundStatus.FAILED, RefundStatus.CANCELLED):
            payment = self._create_refundable_payment(invoice=None)
            refund = Refund.objects.create(
                merchant=self.merchantA, customer=self.customerA,
                original_payment=payment, invoice=None,
                amount=Decimal("100.00"), status=status_value,
            )
            with self.assertRaisesMessage(ValueError, "Only pending or processing refunds"):
                process_refund_in_dev(refund.id, self.merchantA, "UPI", "REF-FAILED")
            refund.refresh_from_db()
            self.assertEqual(refund.status, status_value)

    def test_refund_cannot_exceed_remaining_refundable_amount(self):
        payment = self._create_refundable_payment(invoice=self.invoiceA)
        Refund.objects.create(
            merchant=self.merchantA, customer=self.customerA,
            original_payment=payment, invoice=self.invoiceA,
            amount=Decimal("501.00"), status=RefundStatus.PENDING,
        )
        refund = payment.refund_obligation
        with self.assertRaisesMessage(ValueError, "Refund exceeds the remaining refundable amount"):
            process_refund_in_dev(refund.id, self.merchantA, "UPI", "REF-TOO-LARGE")

    def test_partial_refund_reopens_invoice_balance_but_payment_stays_successful(self):
        payment = self._create_refundable_payment(invoice=self.invoiceA)
        refund = Refund.objects.create(
            merchant=self.merchantA, customer=self.customerA,
            original_payment=payment, invoice=self.invoiceA,
            amount=Decimal("200.00"), status=RefundStatus.PENDING,
        )
        process_refund_in_dev(refund.id, self.merchantA, "UPI", "REF-PARTIAL")
        payment.refresh_from_db()
        self.invoiceA.refresh_from_db()
        from .balances import calculate_invoice_balance

        self.assertEqual(payment.status, PaymentTransactionStatus.SUCCESS)
        self.assertEqual(calculate_invoice_balance(self.invoiceA)["outstanding"], Decimal("200.00"))

    def test_full_refund_marks_original_payment_refunded_and_reopens_invoice(self):
        payment = self._create_refundable_payment(invoice=self.invoiceA)
        refund = Refund.objects.create(
            merchant=self.merchantA, customer=self.customerA,
            original_payment=payment, invoice=self.invoiceA,
            amount=Decimal("500.00"), status=RefundStatus.PENDING,
        )
        process_refund_in_dev(refund.id, self.merchantA, "UPI", "REF-FULL")
        payment.refresh_from_db()
        self.invoiceA.refresh_from_db()
        from .balances import calculate_invoice_balance

        self.assertEqual(payment.status, PaymentTransactionStatus.REFUNDED)
        self.assertEqual(calculate_invoice_balance(self.invoiceA)["outstanding"], Decimal("500.00"))

    # PARTIAL PAYMENT & OVERPAYMENT
    def test_partial_payment_and_remaining_calculation(self):
        pr1 = create_payment_request(self.merchantA, Decimal('300.00'), invoice=self.invoiceA)
        MockPaymentProvider.simulate_success(pr1, 'TX1', 'UTR1')
        pr2 = create_payment_request(self.merchantA, Decimal('200.00'), invoice=self.invoiceA)
        MockPaymentProvider.simulate_success(pr2, 'TX2', 'UTR2')
        
        from payments.services import get_successful_payment_total
        self.assertEqual(get_successful_payment_total(self.invoiceA), Decimal('500.00'))
        
    def test_overpayment(self):
        pr1 = create_payment_request(self.merchantA, Decimal('500.00'), invoice=self.invoiceA)
        MockPaymentProvider.simulate_success(pr1, 'TX1', 'UTR1')
        # Simulate an overpayment that bypassed validation (e.g. concurrent webhook or unmatched payment later matched)
        tx2 = PaymentTransaction.objects.create(merchant=self.merchantA, invoice=self.invoiceA, amount=Decimal('100.00'), status=PaymentTransactionStatus.SUCCESS, transaction_reference='TX-O')
        from payments.services import get_successful_payment_total
        self.assertEqual(get_successful_payment_total(self.invoiceA), Decimal('600.00'))

    # ISOLATION
    def test_merchant_isolation(self):
        prA = create_payment_request(self.merchantA, Decimal('30.00'))
        txA = MockPaymentProvider.simulate_success(prA, 'TX1', 'UTR1')
        
        detail_pr_url = reverse('payment_request_detail', kwargs={'pk': prA.id})
        res = self.clientB.get(detail_pr_url)
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

        detail_tx_url = reverse('payment_transaction_detail', kwargs={'pk': txA.id})
        res = self.clientB.get(detail_tx_url)
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

        res = self.clientB.post(self.pr_list_url, {'amount': '30.00', 'invoice': self.invoiceA.id})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    # ATOMICITY & CONCURRENCY
    def test_atomicity(self):
        pr = create_payment_request(self.merchantA, Decimal('30.00'))
        pr.status = PaymentRequestStatus.CANCELLED
        pr.save()
        with self.assertRaises(ValueError):
            MockPaymentProvider.simulate_success(pr, 'TX1', 'UTR1')
        self.assertEqual(PaymentTransaction.objects.count(), 0) # No partial creation

class PaymentSimulatorTests(TestCase):
    def setUp(self):
        self.userA = User.objects.create_user(email='simA@test.com', password='foo')
        self.merchantA = Merchant.objects.create(owner=self.userA, business_name='Sim A')
        
        self.userB = User.objects.create_user(email='simB@test.com', password='foo')
        self.merchantB = Merchant.objects.create(owner=self.userB, business_name='Sim B')
        
        self.customerA = Customer.objects.create(merchant=self.merchantA, name='Sim Customer A')
        
        self.invoiceA = Invoice.objects.create(
            merchant=self.merchantA,
            customer=self.customerA,
            invoice_number='INV-SIM-A', 
            total_amount=Decimal('1000.00'),
            status='ISSUED'
        )
        
        self.clientA = APIClient()
        self.clientA.force_authenticate(user=self.userA)
        
        self.clientB = APIClient()
        self.clientB.force_authenticate(user=self.userB)
        
        self.simulate_url = reverse('payment_simulate')
        
    def test_simulator_unavailable_when_debug_false(self):
        with self.settings(DEBUG=False):
            res = self.clientA.post(self.simulate_url, {
                'amount': '1000.00',
                'transaction_reference': 'TEST-REF-1',
                'status': 'SUCCESS'
            })
            self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_successful_simulated_payment(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '1000.00',
                'transaction_reference': 'TEST-REF-2',
                'status': 'SUCCESS'
            })
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)
            self.assertEqual(PaymentTransaction.objects.count(), 1)
            
            # Check provenance fields are set correctly
            tx = PaymentTransaction.objects.get(transaction_reference='TEST-REF-2')
            self.assertEqual(tx.source, 'PAYMENT_GATEWAY')
            self.assertEqual(tx.provider, 'internal_simulator')
            self.assertEqual(tx.payment_method, 'UPI')
            
            # Check reconciliation triggered for this payment
            from reconciliation.models import ReconciliationRecord
            self.assertEqual(ReconciliationRecord.objects.filter(payment=tx).count(), 1)
            
    def test_duplicate_transaction_reference_rejected(self):
        with self.settings(DEBUG=True):
            res1 = self.clientA.post(self.simulate_url, {
                'amount': '1000.00',
                'transaction_reference': 'TEST-REF-DUP',
                'status': 'SUCCESS'
            })
            self.assertEqual(res1.status_code, status.HTTP_201_CREATED)
            
            res2 = self.clientA.post(self.simulate_url, {
                'amount': '500.00',
                'transaction_reference': 'TEST-REF-DUP',
                'status': 'PENDING'
            })
            self.assertEqual(res2.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn('A transaction with this reference already exists.', res2.data['detail'])

    def test_invalid_amount_rejected(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '-100.00',
                'transaction_reference': 'TEST-REF-3',
                'status': 'SUCCESS'
            })
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cross_merchant_invoice_rejected(self):
        with self.settings(DEBUG=True):
            # Merchant B tries to create a payment for Merchant A's invoice
            res = self.clientB.post(self.simulate_url, {
                'amount': '1000.00',
                'transaction_reference': 'TEST-REF-4',
                'status': 'SUCCESS',
                'invoice': self.invoiceA.id
            })
            self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
            self.assertIn('Invoice does not belong to this merchant', res.data['detail'])

    def test_merchant_isolation_on_payment_creation(self):
        with self.settings(DEBUG=True):
            # Try to pass merchant manually in payload - should be ignored and derived from user
            res = self.clientB.post(self.simulate_url, {
                'amount': '1000.00',
                'transaction_reference': 'TEST-REF-5',
                'status': 'SUCCESS',
                'merchant': self.merchantA.id
            })
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)
            tx = PaymentTransaction.objects.get(transaction_reference='TEST-REF-5')
            self.assertEqual(tx.merchant, self.merchantB) # Enforces derivation

    def test_partial_payment_does_not_mark_invoice_paid(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '500.00', # Invoice is 1000
                'transaction_reference': 'TEST-REF-6',
                'status': 'SUCCESS',
                'invoice': self.invoiceA.id
            })
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)
            
            self.invoiceA.refresh_from_db()
            self.assertEqual(self.invoiceA.status, 'ISSUED') # Not PAID
            
    def test_exact_payment_marks_invoice_paid(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '1000.00',
                'transaction_reference': 'TEST-REF-7',
                'status': 'SUCCESS',
                'invoice': self.invoiceA.id
            })
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)
            
            self.invoiceA.refresh_from_db()
            self.assertEqual(self.invoiceA.status, 'PAID')

    def test_failed_payment_does_not_mark_invoice_paid(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '1000.00',
                'transaction_reference': 'TEST-REF-8',
                'status': 'FAILED',
                'invoice': self.invoiceA.id
            })
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)
            
            self.invoiceA.refresh_from_db()
            self.assertEqual(self.invoiceA.status, 'ISSUED') # Remains ISSUED
            
    def test_unmatched_payment_handled_correctly(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '9999.00',
                'transaction_reference': 'TEST-REF-9',
                'status': 'SUCCESS'
            })
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)
            from reconciliation.models import ReconciliationRecord
            record = ReconciliationRecord.objects.get(payment_id=res.data['id'])
            self.assertEqual(record.match_type, 'UNMATCHED_PAYMENT')

    def test_prov_1_default_simulator(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '100.00', 'transaction_reference': 'PROV-1', 'status': 'SUCCESS'
            })
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)
            tx = PaymentTransaction.objects.get(transaction_reference='PROV-1')
            self.assertEqual(tx.source, 'PAYMENT_GATEWAY')
            self.assertEqual(tx.provider, 'internal_simulator')
            self.assertEqual(tx.payment_method, 'UPI')

    def test_prov_2_bank_hdfc_neft(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '100.00', 'transaction_reference': 'PROV-2', 'status': 'SUCCESS',
                'source': 'BANK', 'provider': 'HDFC', 'payment_method': 'NEFT'
            })
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)
            tx = PaymentTransaction.objects.get(transaction_reference='PROV-2')
            self.assertEqual(tx.source, 'BANK')
            self.assertEqual(tx.provider, 'HDFC')
            self.assertEqual(tx.payment_method, 'NEFT')

    def test_prov_3_bank_sbi_imps(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '100.00', 'transaction_reference': 'PROV-3', 'status': 'SUCCESS',
                'source': 'BANK', 'provider': 'SBI', 'payment_method': 'IMPS'
            })
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)

    def test_prov_4_bank_icici_rtgs(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '100.00', 'transaction_reference': 'PROV-4', 'status': 'SUCCESS',
                'source': 'BANK', 'provider': 'ICICI', 'payment_method': 'RTGS'
            })
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)

    def test_prov_5_pg_simulator_card(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '100.00', 'transaction_reference': 'PROV-5', 'status': 'SUCCESS',
                'source': 'PAYMENT_GATEWAY', 'provider': 'internal_simulator', 'payment_method': 'CARD'
            })
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)

    def test_prov_6_manual_entry_cash(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '100.00', 'transaction_reference': 'PROV-6', 'status': 'SUCCESS',
                'source': 'MANUAL', 'provider': 'manual_entry', 'payment_method': 'CASH'
            })
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)

    def test_prov_7_invalid_source(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '100.00', 'transaction_reference': 'PROV-7', 'status': 'SUCCESS',
                'source': 'INVALID_SOURCE', 'provider': 'internal_simulator', 'payment_method': 'UPI'
            })
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn('source', res.data)

    def test_prov_8_invalid_payment_method(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '100.00', 'transaction_reference': 'PROV-8', 'status': 'SUCCESS',
                'source': 'PAYMENT_GATEWAY', 'provider': 'internal_simulator', 'payment_method': 'INVALID_METHOD'
            })
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn('payment_method', res.data)

    def test_prov_9_invalid_provider_source_combo(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '100.00', 'transaction_reference': 'PROV-9', 'status': 'SUCCESS',
                'source': 'BANK', 'provider': 'internal_simulator', 'payment_method': 'UPI'
            })
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn('provider', res.data)

    def test_prov_10_provenance_persistence_through_ingestion(self):
        # The simulator now calls PaymentIngestionService.ingest_transaction under the hood
        # By verifying the simulated transaction's provenance we essentially verify ingestion persistence
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '100.00', 'transaction_reference': 'PROV-10', 'status': 'SUCCESS',
                'source': 'IMPORT', 'provider': 'bank_statement_import', 'payment_method': 'UNKNOWN'
            })
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)
            tx = PaymentTransaction.objects.get(transaction_reference='PROV-10')
            self.assertEqual(tx.source, 'IMPORT')
            self.assertEqual(tx.provider, 'bank_statement_import')
            self.assertEqual(tx.payment_method, 'UNKNOWN')

    def test_prov_11_merchant_isolation_provenance(self):
        with self.settings(DEBUG=True):
            res = self.clientA.post(self.simulate_url, {
                'amount': '100.00', 'transaction_reference': 'PROV-11', 'status': 'SUCCESS',
                'source': 'BANK', 'provider': 'HDFC', 'payment_method': 'NEFT'
            })
            tx_id = res.data['id']
            # Merchant B tries to view
            detail_url = reverse('payment_transaction_detail', kwargs={'pk': tx_id})
            resB = self.clientB.get(detail_url)
            self.assertEqual(resB.status_code, status.HTTP_404_NOT_FOUND)

class PaymentIngestionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email='ingest@test.com', password='foo')
        self.merchant = Merchant.objects.create(owner=self.user, business_name='Ingest Biz')
        self.customer = Customer.objects.create(merchant=self.merchant, name='Ingest Cust')
        self.invoice = Invoice.objects.create(
            merchant=self.merchant,
            customer=self.customer,
            invoice_number='INV-INGEST-1', 
            total_amount=Decimal('100.00'),
            status='ISSUED'
        )

    def test_ingest_transaction_success_and_audit(self):
        tx = PaymentIngestionService.ingest_transaction(
            merchant=self.merchant,
            amount=Decimal('50.00'),
            currency='INR',
            source=PaymentSource.BANK,
            payment_method='NEFT',
            provider='TestBank',
            provider_transaction_id='TB123',
            transaction_reference='TX-123'
        )
        self.assertEqual(tx.amount, Decimal('50.00'))
        self.assertEqual(tx.source, PaymentSource.BANK)
        
        from common.models import FinancialAuditLog
        self.assertEqual(FinancialAuditLog.objects.filter(entity_type='PAYMENT', entity_id=tx.id, event_type='PAYMENT_CREATED').count(), 1)

    def test_idempotency_by_provider_tx_id(self):
        tx1 = PaymentIngestionService.ingest_transaction(
            merchant=self.merchant, amount=Decimal('50.00'), currency='INR',
            source=PaymentSource.BANK, payment_method='NEFT', provider='TestBank', provider_transaction_id='TB123', transaction_reference='TX-123'
        )
        tx2 = PaymentIngestionService.ingest_transaction(
            merchant=self.merchant, amount=Decimal('50.00'), currency='INR',
            source=PaymentSource.BANK, payment_method='NEFT', provider='TestBank', provider_transaction_id='TB123', transaction_reference='TX-456' # Different reference, same provider ID
        )
        self.assertEqual(tx1.id, tx2.id)

    def test_idempotency_by_transaction_reference(self):
        tx1 = PaymentIngestionService.ingest_transaction(
            merchant=self.merchant, amount=Decimal('50.00'), currency='INR',
            source=PaymentSource.BANK, payment_method='NEFT', provider='TestBank', provider_transaction_id='', transaction_reference='TX-123'
        )
        tx2 = PaymentIngestionService.ingest_transaction(
            merchant=self.merchant, amount=Decimal('50.00'), currency='INR',
            source=PaymentSource.BANK, payment_method='NEFT', provider='TestBank', provider_transaction_id='', transaction_reference='TX-123'
        )
        self.assertEqual(tx1.id, tx2.id)

    def test_cancelled_invoice_rejection(self):
        self.invoice.status = 'CANCELLED'
        self.invoice.save()
        
        with self.assertRaises(ValueError):
            PaymentIngestionService.ingest_transaction(
                merchant=self.merchant, amount=Decimal('50.00'), currency='INR',
                source=PaymentSource.BANK, payment_method='NEFT', provider='TestBank', provider_transaction_id='TB123', transaction_reference='TX-123',
                target_invoice=self.invoice
            )

    def test_cross_merchant_invoice_rejection(self):
        merchant2 = Merchant.objects.create(owner=User.objects.create_user(email='m2@test.com', password='foo'), business_name='M2')
        with self.assertRaises(ValueError):
            PaymentIngestionService.ingest_transaction(
                merchant=merchant2, amount=Decimal('50.00'), currency='INR',
                source=PaymentSource.BANK, payment_method='NEFT', provider='TestBank', provider_transaction_id='TB123', transaction_reference='TX-123',
                target_invoice=self.invoice
            )

    def test_zero_or_negative_amount_rejection(self):
        with self.assertRaises(ValueError):
            PaymentIngestionService.ingest_transaction(
                merchant=self.merchant, amount=Decimal('0.00'), currency='INR',
                source=PaymentSource.BANK, payment_method='NEFT', provider='TestBank', provider_transaction_id='TB123', transaction_reference='TX-123'
            )

class BankStatementAdapterTests(TestCase):
    def test_hdfc_adapter(self):
        from payments.adapters import HDFCStatementAdapter
        csv_content = (
            "Date,Narration,Withdrawal,Deposit,Ref No\n"
            "01/01/2023,Test UPI Payment,0,100.00,REF1\n"
            "01/01/2023,Test Debit,50.00,0,REF2\n"
        )
        adapter = HDFCStatementAdapter()
        results = adapter.parse(csv_content)
        
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].type, 'CREDIT')
        self.assertEqual(results[0].amount, Decimal('100.00'))
        self.assertEqual(results[0].payment_method, 'UPI')
        
        self.assertEqual(results[1].type, 'DEBIT')
        self.assertEqual(results[1].amount, Decimal('50.00'))

    def test_sbi_adapter(self):
        from payments.adapters import SBIStatementAdapter
        csv_content = (
            "Txn Date,Description,Debit,Credit,UTR\n"
            "2023-01-01,Test NEFT Payment,0,200.00,UTR1\n"
            "2023-01-01,Test Debit,75.00,0,UTR2\n"
        )
        adapter = SBIStatementAdapter()
        results = adapter.parse(csv_content)
        
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].type, 'CREDIT')
        self.assertEqual(results[0].amount, Decimal('200.00'))
        self.assertEqual(results[0].payment_method, 'NEFT')

class BankStatementImportServiceTests(TestCase):
    def setUp(self):
        self.merchant = Merchant.objects.create(owner=User.objects.create_user(email='import@test.com', password='foo'), business_name='Import Biz')
        
    def test_import_credits_and_skip_debits(self):
        from payments.import_service import BankStatementImportService
        from payments.adapters import HDFCStatementAdapter
        csv_content = (
            "Date,Narration,Withdrawal,Deposit,Ref No\n"
            "01/01/2023,Test UPI Payment,0,100.00,REF1\n"
            "01/01/2023,Test Debit,50.00,0,REF2\n"
            "01/01/2023,Another Credit,0,200.00,REF3\n"
        )
        
        result = BankStatementImportService.import_statement(
            merchant=self.merchant,
            adapter_class=HDFCStatementAdapter,
            file_content=csv_content,
            provider='HDFC'
        )
        
        self.assertEqual(result['total_rows'], 3)
        self.assertEqual(result['credits'], 2)
        self.assertEqual(result['debits_skipped'], 1)
        self.assertEqual(result['created'], 2)
        self.assertEqual(result['duplicates'], 0)
        
        self.assertEqual(PaymentTransaction.objects.count(), 2)

    def test_idempotency(self):
        from payments.import_service import BankStatementImportService
        from payments.adapters import SBIStatementAdapter
        csv_content = (
            "Txn Date,Description,Debit,Credit,UTR\n"
            "2023-01-01,Test Credit,0,200.00,UTR1\n"
        )
        
        # First import
        res1 = BankStatementImportService.import_statement(self.merchant, SBIStatementAdapter, csv_content, 'SBI')
        self.assertEqual(res1['created'], 1)
        
        # Second identical import
        res2 = BankStatementImportService.import_statement(self.merchant, SBIStatementAdapter, csv_content, 'SBI')
        self.assertEqual(res2['created'], 0)
        self.assertEqual(res2['duplicates'], 1)
        
        self.assertEqual(PaymentTransaction.objects.count(), 1)

from django.core.files.uploadedfile import SimpleUploadedFile

class BankStatementImportAPIViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email='api_import@test.com', password='foo')
        self.merchant = Merchant.objects.create(owner=self.user, business_name='API Import Biz')
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.import_url = reverse('payment_statement_import')

    def test_unauthenticated_request(self):
        anon_client = APIClient()
        res = anon_client.post(self.import_url, {})
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        
    def test_missing_file_rejected(self):
        res = self.client.post(self.import_url, {'provider': 'HDFC'}, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('No file uploaded', res.data['detail'])

    def test_missing_provider_rejected(self):
        csv_file = SimpleUploadedFile("test.csv", b"Date,Deposit\n01/01/2023,100", content_type="text/csv")
        res = self.client.post(self.import_url, {'file': csv_file}, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Provider is required', res.data['detail'])

    def test_invalid_provider_rejected(self):
        csv_file = SimpleUploadedFile("test.csv", b"Date,Deposit\n01/01/2023,100", content_type="text/csv")
        res = self.client.post(self.import_url, {'file': csv_file, 'provider': 'INVALID_BANK'}, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Unsupported provider', res.data['detail'])
        
    def test_invalid_file_extension_rejected(self):
        txt_file = SimpleUploadedFile("test.txt", b"Date,Deposit\n01/01/2023,100", content_type="text/plain")
        res = self.client.post(self.import_url, {'file': txt_file, 'provider': 'HDFC'}, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Only CSV and XLSX files are allowed', res.data['detail'])

    def test_valid_hdfc_import(self):
        csv_content = (
            "Date,Narration,Withdrawal,Deposit,Ref No\n"
            "01/01/2023,Test UPI,0,100.00,REF1\n"
            "01/01/2023,Test Debit,50.00,0,REF2\n"
        ).encode('utf-8')
        csv_file = SimpleUploadedFile("statement.csv", csv_content, content_type="text/csv")
        
        res = self.client.post(self.import_url, {'file': csv_file, 'provider': 'HDFC'}, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_202_ACCEPTED)
        self.assertIn('job_id', res.data)
        
        tx = PaymentTransaction.objects.get(provider_transaction_id='REF1')
        self.assertEqual(tx.merchant, self.merchant)
        self.assertEqual(tx.source, 'BANK')
        self.assertEqual(tx.provider, 'HDFC')
        self.assertEqual(tx.payment_method, 'UPI')

    def test_idempotent_import(self):
        csv_content = (
            "Txn Date,Description,Debit,Credit,UTR\n"
            "2023-01-01,Test NEFT,0,200.00,UTR1\n"
        ).encode('utf-8')
        
        csv_file1 = SimpleUploadedFile("statement1.csv", csv_content, content_type="text/csv")
        res1 = self.client.post(self.import_url, {'file': csv_file1, 'provider': 'SBI'}, format='multipart')
        self.assertEqual(res1.status_code, status.HTTP_202_ACCEPTED)
        self.assertIn('job_id', res1.data)
        
        # Exact same file again
        csv_file2 = SimpleUploadedFile("statement2.csv", csv_content, content_type="text/csv")
        res2 = self.client.post(self.import_url, {'file': csv_file2, 'provider': 'SBI'}, format='multipart')
        self.assertEqual(res2.status_code, status.HTTP_202_ACCEPTED)
        self.assertIn('job_id', res2.data)
        
        # Verify transaction created once
        self.assertEqual(PaymentTransaction.objects.filter(merchant=self.merchant, provider_transaction_id='UTR1').count(), 1)

    def test_real_world_hdfc_csv(self):
        csv_content = (
            "Date,Narration,Withdrawal Amt,Deposit Amt,Closing Balance,Reference\n"
            "27-08-2026,UPI/RAHUL TRADERS/INV-101,,5000.00,5000.00,UTR-HDFC-001\n"
            "27-08-2026,NEFT/ABC SUPPLIERS,,12000.00,17000.00,UTR-HDFC-002\n"
            "27-08-2026,ATM CASH,2000.00,,15000.00,ATM-001\n"
        ).encode('utf-8')
        
        csv_file1 = SimpleUploadedFile("statement1.csv", csv_content, content_type="text/csv")
        res1 = self.client.post(self.import_url, {'file': csv_file1, 'provider': 'HDFC'}, format='multipart')
        self.assertEqual(res1.status_code, status.HTTP_202_ACCEPTED)
        self.assertIn('job_id', res1.data)
        
        # Test provenance
        tx = PaymentTransaction.objects.get(provider_transaction_id='UTR-HDFC-001')
        self.assertEqual(tx.source, 'BANK')
        self.assertEqual(tx.provider, 'HDFC')
        self.assertEqual(tx.payment_method, 'UPI')
        
        # Test duplicate import
        csv_file2 = SimpleUploadedFile("statement2.csv", csv_content, content_type="text/csv")
        res2 = self.client.post(self.import_url, {'file': csv_file2, 'provider': 'HDFC'}, format='multipart')
        self.assertEqual(res2.status_code, status.HTTP_202_ACCEPTED)
        self.assertIn('job_id', res2.data)
        
        # Verify no additional transactions created (count remains 2)
        self.assertEqual(PaymentTransaction.objects.filter(merchant=self.merchant, source='BANK').count(), 2)

    def test_idempotent_import_missing_references(self):
        csv_content = (
            "Txn Date,Description,Debit,Credit,UTR\n"
            "2023-01-01,Test Missing Ref,0,200.00,\n" # Missing UTR
        ).encode('utf-8')
        
        csv_file1 = SimpleUploadedFile("statement1.csv", csv_content, content_type="text/csv")
        res1 = self.client.post(self.import_url, {'file': csv_file1, 'provider': 'SBI'}, format='multipart')
        self.assertEqual(res1.status_code, status.HTTP_202_ACCEPTED)
        
        # Second identical import
        csv_file2 = SimpleUploadedFile("statement2.csv", csv_content, content_type="text/csv")
        res2 = self.client.post(self.import_url, {'file': csv_file2, 'provider': 'SBI'}, format='multipart')
        self.assertEqual(res2.status_code, status.HTTP_202_ACCEPTED)
        
        # Verify transaction created exactly once because of deterministic hash
        self.assertEqual(PaymentTransaction.objects.filter(merchant=self.merchant, source='BANK').count(), 1)

    def test_xlsx_import(self):
        import pandas as pd
        import io
        
        # Create an XLSX file in memory
        df = pd.DataFrame({
            'Date': ['01/01/2023'],
            'Narration': ['Test XLSX'],
            'Withdrawal': ['0'],
            'Deposit': ['100.00'],
            'Ref No': ['XLSX1']
        })
        excel_buffer = io.BytesIO()
        df.to_excel(excel_buffer, index=False)
        excel_buffer.seek(0)
        
        xlsx_file = SimpleUploadedFile("statement.xlsx", excel_buffer.read(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        
        res = self.client.post(self.import_url, {'file': xlsx_file, 'provider': 'HDFC'}, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_202_ACCEPTED)
        
        tx = PaymentTransaction.objects.get(provider_transaction_id='XLSX1')
        self.assertEqual(tx.merchant, self.merchant)


class CashReceivedIntegrityTests(APITestCase):
    """Comprehensive Cash Received workflow verification against DB state & balances."""

    def setUp(self):
        self.userA = User.objects.create_user(email='cashA@test.com', password='pw')
        self.merchantA = Merchant.objects.create(owner=self.userA, business_name='Cash Merchant A', merchant_upi_id='casha@upi')
        self.customerA = Customer.objects.create(merchant=self.merchantA, name='Cash Customer A')
        self.invoiceA = create_invoice(
            self.merchantA, self.customerA, {'invoice_number': 'CASH-INV-1'},
            [{'name': 'Consulting', 'quantity': 1, 'unit_price': 500}],
            status=InvoiceStatus.ISSUED,
        )
        self.clientA = APIClient()
        self.clientA.force_authenticate(user=self.userA)

        self.userB = User.objects.create_user(email='cashB@test.com', password='pw')
        self.merchantB = Merchant.objects.create(owner=self.userB, business_name='Cash Merchant B', merchant_upi_id='cashb@upi')
        self.customerB = Customer.objects.create(merchant=self.merchantB, name='Cash Customer B')
        self.invoiceB = create_invoice(
            self.merchantB, self.customerB, {'invoice_number': 'CASH-INV-B1'},
            [{'name': 'Other', 'quantity': 1, 'unit_price': 500}],
            status=InvoiceStatus.ISSUED,
        )
        self.clientB = APIClient()
        self.clientB.force_authenticate(user=self.userB)

    def _confirm_url(self, pr):
        return reverse('payment_request_confirm_cash', kwargs={'pk': pr.pk})

    def test_cash_received_partial_and_multiple_payments_settle_invoice(self):
        from payments.balances import calculate_invoice_balance
        from common.models import FinancialAuditLog

        pr1 = create_payment_request(self.merchantA, Decimal('200.00'), customer=self.customerA, invoice=self.invoiceA)
        pr2 = create_payment_request(self.merchantA, Decimal('300.00'), customer=self.customerA, invoice=self.invoiceA)

        res1 = self.clientA.post(self._confirm_url(pr1))
        self.assertEqual(res1.status_code, status.HTTP_201_CREATED, res1.data)
        pr1.refresh_from_db()
        self.invoiceA.refresh_from_db()
        self.assertEqual(pr1.status, PaymentRequestStatus.COMPLETED)
        self.assertEqual(self.invoiceA.status, InvoiceStatus.ISSUED)
        bal1 = calculate_invoice_balance(self.invoiceA)
        self.assertEqual(bal1['gross_received'], Decimal('200.00'))
        self.assertEqual(bal1['applied_amount'], Decimal('200.00'))
        self.assertEqual(bal1['net_applied'], Decimal('200.00'))
        self.assertEqual(bal1['outstanding'], Decimal('300.00'))
        self.assertEqual(bal1['unapplied_amount'], Decimal('0.00'))

        # Verify PaymentTransaction attributes and audit log
        tx1 = PaymentTransaction.objects.get(metadata__payment_request_id=str(pr1.pk))
        self.assertEqual(tx1.amount, Decimal('200.00'))
        self.assertEqual(tx1.applied_amount, Decimal('200.00'))
        self.assertEqual(tx1.currency, 'INR')
        self.assertEqual(tx1.source, PaymentSource.CASH)
        self.assertEqual(tx1.payment_method, 'CASH')
        self.assertEqual(tx1.provider, 'manual_cash')
        self.assertEqual(tx1.status, PaymentTransactionStatus.SUCCESS)
        self.assertEqual(tx1.invoice_id, self.invoiceA.pk)
        self.assertEqual(tx1.customer_id, self.customerA.pk)
        self.assertEqual(tx1.metadata['confirmation_method'], 'merchant_cash_confirmation')
        self.assertEqual(tx1.metadata['confirmed_by_user_id'], str(self.userA.pk))
        self.assertTrue(FinancialAuditLog.objects.filter(
            merchant=self.merchantA, event_type='CASH_PAYMENT_CONFIRMED', entity_id=str(tx1.pk), actor=self.userA,
        ).exists())

        res2 = self.clientA.post(self._confirm_url(pr2))
        self.assertEqual(res2.status_code, status.HTTP_201_CREATED, res2.data)
        pr2.refresh_from_db()
        self.invoiceA.refresh_from_db()
        self.assertEqual(pr2.status, PaymentRequestStatus.COMPLETED)
        self.assertEqual(self.invoiceA.status, InvoiceStatus.PAID)
        bal2 = calculate_invoice_balance(self.invoiceA)
        self.assertEqual(bal2['applied_amount'], Decimal('500.00'))
        self.assertEqual(bal2['net_applied'], Decimal('500.00'))
        self.assertEqual(bal2['outstanding'], Decimal('0.00'))
        self.assertEqual(PaymentTransaction.objects.filter(invoice=self.invoiceA).count(), 2)

    def test_cash_received_without_invoice_records_unapplied_cash_and_does_not_reduce_invoices(self):
        from payments.balances import calculate_invoice_balance, calculate_customer_financials

        pr = create_payment_request(self.merchantA, Decimal('75.00'), customer=self.customerA, invoice=None)
        res = self.clientA.post(self._confirm_url(pr))
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)

        pr.refresh_from_db()
        self.assertEqual(pr.status, PaymentRequestStatus.COMPLETED)
        tx = PaymentTransaction.objects.get(metadata__payment_request_id=str(pr.pk))
        self.assertIsNone(tx.invoice_id)
        self.assertEqual(tx.customer_id, self.customerA.pk)
        self.assertEqual(tx.amount, Decimal('75.00'))
        self.assertEqual(tx.applied_amount, Decimal('0.00'))
        self.assertEqual(tx.unapplied_amount, Decimal('75.00'))

        # Unrelated invoice balance must be untouched
        self.assertEqual(calculate_invoice_balance(self.invoiceA)['outstanding'], Decimal('500.00'))
        cust_fin = calculate_customer_financials(self.customerA)
        self.assertEqual(cust_fin['total_received'], Decimal('75.00'))
        self.assertEqual(cust_fin['unapplied_amount'], Decimal('75.00'))
        self.assertEqual(cust_fin['net_applied'], Decimal('0.00'))
        self.assertEqual(cust_fin['outstanding_amount'], Decimal('500.00'))

    def test_cash_received_overpayment_caps_applied_and_creates_pending_refund(self):
        from payments.balances import calculate_invoice_balance
        from payments.models import Refund, RefundStatus

        pr = create_payment_request(self.merchantA, Decimal('400.00'), customer=self.customerA, invoice=self.invoiceA)
        # Simulate another ₹300 payment settling part of the invoice first
        PaymentIngestionService.ingest_transaction(
            merchant=self.merchantA, amount=Decimal('300.00'), currency='INR',
            source=PaymentSource.BANK, payment_method='UPI', provider='test',
            provider_transaction_id='PRIOR-300', transaction_reference='PRIOR-300',
            target_invoice=self.invoiceA, status=PaymentTransactionStatus.SUCCESS,
        )

        res = self.clientA.post(self._confirm_url(pr))
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        tx = PaymentTransaction.objects.get(metadata__payment_request_id=str(pr.pk))
        self.assertEqual(tx.amount, Decimal('400.00'))
        self.assertEqual(tx.applied_amount, Decimal('200.00'))
        self.assertEqual(tx.unapplied_amount, Decimal('200.00'))

        refund = Refund.objects.get(original_payment=tx)
        self.assertEqual(refund.amount, Decimal('200.00'))
        self.assertEqual(refund.status, RefundStatus.PENDING)
        self.assertEqual(refund.invoice_id, self.invoiceA.pk)

        bal = calculate_invoice_balance(self.invoiceA)
        self.assertEqual(bal['gross_received'], Decimal('700.00'))
        self.assertEqual(bal['applied_amount'], Decimal('500.00'))
        self.assertEqual(bal['unapplied_amount'], Decimal('200.00'))
        self.assertEqual(bal['outstanding'], Decimal('0.00'))
        self.assertEqual(bal['overpayment'], Decimal('200.00'))
        self.assertEqual(bal['pending_refund_due'], Decimal('200.00'))

    def test_cash_received_rejects_expired_cancelled_completed_and_draft_invoice(self):
        # Expired via status
        pr_exp_status = PaymentRequest.objects.create(
            merchant=self.merchantA, customer=self.customerA, invoice=self.invoiceA,
            amount=Decimal('50.00'), currency='INR', reference='CASH-EXP-STAT', status=PaymentRequestStatus.EXPIRED,
        )
        # Expired via timestamp
        pr_exp_time = PaymentRequest.objects.create(
            merchant=self.merchantA, customer=self.customerA, invoice=self.invoiceA,
            amount=Decimal('50.00'), currency='INR', reference='CASH-EXP-TIME', status=PaymentRequestStatus.ACTIVE,
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        # Cancelled
        pr_cancel = create_payment_request(self.merchantA, Decimal('50.00'), customer=self.customerA, invoice=self.invoiceA)
        pr_cancel.status = PaymentRequestStatus.CANCELLED
        pr_cancel.save(update_fields=['status'])
        # Already completed
        pr_done = create_payment_request(self.merchantA, Decimal('50.00'), customer=self.customerA, invoice=self.invoiceA)
        pr_done.status = PaymentRequestStatus.COMPLETED
        pr_done.save(update_fields=['status'])

        for pr in (pr_exp_status, pr_exp_time, pr_cancel, pr_done):
            res = self.clientA.post(self._confirm_url(pr))
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST, pr.reference)
            self.assertFalse(PaymentTransaction.objects.filter(metadata__payment_request_id=str(pr.pk)).exists())

        # Request pointing at a cancelled invoice
        pr_bad_inv = create_payment_request(self.merchantA, Decimal('50.00'), customer=self.customerA, invoice=self.invoiceA)
        self.invoiceA.status = InvoiceStatus.CANCELLED
        self.invoiceA.save(update_fields=['status'])
        res_bad_inv = self.clientA.post(self._confirm_url(pr_bad_inv))
        self.assertEqual(res_bad_inv.status_code, status.HTTP_400_BAD_REQUEST)
        pr_bad_inv.refresh_from_db()
        self.assertEqual(pr_bad_inv.status, PaymentRequestStatus.CREATED)
        self.assertEqual(PaymentTransaction.objects.filter(merchant=self.merchantA).count(), 0)

    def test_cash_received_rejects_invalid_amount_mismatch_and_cross_merchant(self):
        # Zero amount (corrupted row bypassing model validators via update)
        pr_zero = create_payment_request(self.merchantA, Decimal('50.00'), customer=self.customerA, invoice=self.invoiceA)
        PaymentRequest.objects.filter(pk=pr_zero.pk).update(amount=Decimal('0.00'))
        res_zero = self.clientA.post(self._confirm_url(pr_zero))
        self.assertEqual(res_zero.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(PaymentTransaction.objects.filter(metadata__payment_request_id=str(pr_zero.pk)).exists())

        # Customer / invoice mismatch
        other_cust = Customer.objects.create(merchant=self.merchantA, name='Other Cust A')
        pr_mismatch = PaymentRequest.objects.create(
            merchant=self.merchantA, customer=other_cust, invoice=self.invoiceA,
            amount=Decimal('50.00'), currency='INR', reference='CASH-MISMATCH', status=PaymentRequestStatus.CREATED,
        )
        res_mismatch = self.clientA.post(self._confirm_url(pr_mismatch))
        self.assertEqual(res_mismatch.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(PaymentTransaction.objects.filter(metadata__payment_request_id=str(pr_mismatch.pk)).exists())

        # Cross-merchant customer attached to request (corrupted row)
        pr_x_cust = PaymentRequest.objects.create(
            merchant=self.merchantA, customer=self.customerB, invoice=None,
            amount=Decimal('50.00'), currency='INR', reference='CASH-XCUST', status=PaymentRequestStatus.CREATED,
        )
        res_x_cust = self.clientA.post(self._confirm_url(pr_x_cust))
        self.assertEqual(res_x_cust.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(PaymentTransaction.objects.filter(metadata__payment_request_id=str(pr_x_cust.pk)).exists())

        # Cross-merchant invoice attached to request (corrupted row)
        pr_x_inv = PaymentRequest.objects.create(
            merchant=self.merchantA, customer=None, invoice=self.invoiceB,
            amount=Decimal('50.00'), currency='INR', reference='CASH-XINV', status=PaymentRequestStatus.CREATED,
        )
        res_x_inv = self.clientA.post(self._confirm_url(pr_x_inv))
        self.assertEqual(res_x_inv.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(PaymentTransaction.objects.filter(metadata__payment_request_id=str(pr_x_inv.pk)).exists())

        # Cross-merchant API call returns 404
        pr_b = create_payment_request(self.merchantB, Decimal('50.00'), customer=self.customerB, invoice=self.invoiceB)
        self.assertEqual(self.clientA.post(self._confirm_url(pr_b)).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(PaymentTransaction.objects.filter(merchant=self.merchantB).count(), 0)

    def test_cash_received_revalidates_status_and_expiry_after_acquiring_lock(self):
        # Verify that even if the pre-check reads CREATED, a concurrent state
        # transition before select_for_update() is rejected under the lock.
        pr = create_payment_request(self.merchantA, Decimal('50.00'), customer=self.customerA, invoice=self.invoiceA)
        original_sfu = PaymentRequest.objects.select_for_update

        def flip_then_lock(*args, **kwargs):
            PaymentRequest.objects.filter(pk=pr.pk).update(status=PaymentRequestStatus.COMPLETED)
            return original_sfu(*args, **kwargs)

        with patch('payments.views.PaymentRequest.objects.select_for_update', side_effect=flip_then_lock) as mock_sfu:
            res = self.clientA.post(self._confirm_url(pr))
        mock_sfu.assert_called_once()
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(PaymentTransaction.objects.filter(metadata__payment_request_id=str(pr.pk)).exists())

        pr2 = create_payment_request(self.merchantA, Decimal('50.00'), customer=self.customerA, invoice=self.invoiceA)

        def expire_then_lock(*args, **kwargs):
            PaymentRequest.objects.filter(pk=pr2.pk).update(expires_at=timezone.now() - timedelta(seconds=10))
            return original_sfu(*args, **kwargs)

        with patch('payments.views.PaymentRequest.objects.select_for_update', side_effect=expire_then_lock):
            res2 = self.clientA.post(self._confirm_url(pr2))
        self.assertEqual(res2.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(PaymentTransaction.objects.filter(metadata__payment_request_id=str(pr2.pk)).exists())

    def test_cash_received_rolls_back_all_writes_on_audit_failure(self):
        from payments.balances import calculate_invoice_balance
        from payments.models import Refund

        pr = create_payment_request(self.merchantA, Decimal('500.00'), customer=self.customerA, invoice=self.invoiceA)
        with patch('payments.views.FinancialAuditService.record', side_effect=RuntimeError('audit db failure')):
            res = self.clientA.post(self._confirm_url(pr))

        self.assertEqual(res.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        pr.refresh_from_db()
        self.assertEqual(pr.status, PaymentRequestStatus.CREATED)
        self.assertEqual(PaymentTransaction.objects.filter(merchant=self.merchantA).count(), 0)
        self.assertEqual(Refund.objects.filter(merchant=self.merchantA).count(), 0)
        self.assertEqual(calculate_invoice_balance(self.invoiceA)['outstanding'], Decimal('500.00'))

    def test_cash_received_with_pending_and_failed_transactions_ignores_them_in_balance(self):
        from payments.balances import calculate_invoice_balance

        PaymentTransaction.objects.create(
            merchant=self.merchantA, customer=self.customerA, invoice=self.invoiceA,
            amount=Decimal('200.00'), applied_amount=Decimal('0.00'), currency='INR',
            source=PaymentSource.BANK, payment_method='UPI', provider='test',
            transaction_reference='CASH-PEND-1', status=PaymentTransactionStatus.PENDING,
        )
        PaymentTransaction.objects.create(
            merchant=self.merchantA, customer=self.customerA, invoice=self.invoiceA,
            amount=Decimal('150.00'), applied_amount=Decimal('0.00'), currency='INR',
            source=PaymentSource.BANK, payment_method='UPI', provider='test',
            transaction_reference='CASH-FAIL-1', status=PaymentTransactionStatus.FAILED,
        )
        pr = create_payment_request(self.merchantA, Decimal('100.00'), customer=self.customerA, invoice=self.invoiceA)
        res = self.clientA.post(self._confirm_url(pr))
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)

        bal = calculate_invoice_balance(self.invoiceA)
        self.assertEqual(bal['gross_received'], Decimal('100.00'))
        self.assertEqual(bal['net_applied'], Decimal('100.00'))
        self.assertEqual(bal['outstanding'], Decimal('400.00'))

    @patch('payments.views.run_reconciliation_for_merchant', side_effect=RuntimeError('reconciliation down'))
    def test_cash_received_commits_payment_even_when_reconciliation_fails_with_invoice(self, _mock_reconcile):
        from payments.balances import calculate_invoice_balance
        from common.models import FinancialAuditLog

        pr = create_payment_request(self.merchantA, Decimal('125.00'), customer=self.customerA, invoice=self.invoiceA)
        res = self.clientA.post(self._confirm_url(pr))
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        self.assertIn('reconciliation_warning', res.data)

        pr.refresh_from_db()
        self.assertEqual(pr.status, PaymentRequestStatus.COMPLETED)
        tx = PaymentTransaction.objects.get(metadata__payment_request_id=str(pr.pk))
        self.assertEqual(tx.status, PaymentTransactionStatus.SUCCESS)
        self.assertEqual(tx.applied_amount, Decimal('125.00'))
        self.assertEqual(calculate_invoice_balance(self.invoiceA)['outstanding'], Decimal('375.00'))
        self.assertTrue(FinancialAuditLog.objects.filter(
            merchant=self.merchantA, event_type='CASH_PAYMENT_CONFIRMED', entity_id=str(tx.pk),
        ).exists())
