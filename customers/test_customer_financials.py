from decimal import Decimal
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.test import TransactionTestCase
from django.db import connection, close_old_connections
from django.utils import timezone
from concurrent.futures import ThreadPoolExecutor
from django.urls import reverse
from rest_framework.test import APIClient

from common.models import FinancialAuditLog
from customers.models import Customer, Merchant
from invoices.models import InvoiceStatus
from invoices.services import create_invoice
from payments.ingestion import PaymentIngestionService
from payments.models import (
    PaymentRequest, PaymentRequestStatus, PaymentSource,
    PaymentTransaction, PaymentTransactionStatus, Refund, RefundStatus, RefundMethod,
)
from payments.services import collect_invoice_payment, create_payment_request
from reconciliation.test_postgres_concurrency import validate_postgres_test_database_identity


class CustomerFinancialsApiTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(email='financials@example.test', password='test-pass')
        self.other_user = user_model.objects.create_user(email='other-financials@example.test', password='test-pass')
        self.merchant = Merchant.objects.create(owner=self.user, business_name='Main merchant', phone_number='111')
        self.other_merchant = Merchant.objects.create(owner=self.other_user, business_name='Other merchant', phone_number='222')
        self.customer = Customer.objects.create(merchant=self.merchant, name='Alpha customer', email='alpha@example.test')
        self.other_customer = Customer.objects.create(merchant=self.other_merchant, name='Private customer')
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.invoice = create_invoice(
            self.merchant, self.customer,
            {'invoice_number': 'CF-001', 'due_date': None, 'tax_amount': Decimal('0'), 'discount_amount': Decimal('0')},
            [{'name': 'Service', 'quantity': Decimal('2'), 'unit_price': Decimal('100')}],
            status=InvoiceStatus.ISSUED,
        )

    def record(self, amount, status=PaymentTransactionStatus.SUCCESS, reference='CF-TXN-1', invoice=None):
        return PaymentIngestionService.ingest_transaction(
            merchant=self.merchant, amount=Decimal(amount), currency='INR', source=PaymentSource.CASH,
            payment_method='CASH', provider='test-provider', provider_transaction_id=reference,
            transaction_reference=reference, target_invoice=invoice or self.invoice, status=status,
        )

    def test_customer_financial_summary_and_invoice_counts_are_backend_calculated(self):
        self.record('50.00')
        response = self.client.get(reverse('customer_financials'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['results'][0]['total_invoiced'], Decimal('200.00'))
        self.assertEqual(response.data['results'][0]['total_received'], Decimal('50.00'))
        self.assertEqual(response.data['results'][0]['outstanding_amount'], Decimal('150.00'))
        self.assertEqual(response.data['results'][0]['partially_paid_invoice_count'], 1)
        self.assertEqual(response.data['overview']['partially_paid_invoices'], 1)

    def test_pending_and_failed_transactions_are_not_received(self):
        self.record('25.00', PaymentTransactionStatus.PENDING, 'CF-PENDING')
        self.record('30.00', PaymentTransactionStatus.FAILED, 'CF-FAILED')
        response = self.client.get(reverse('customer_detail', kwargs={'pk': self.customer.pk}))
        self.assertEqual(response.data['total_received'], Decimal('0.00'))
        statuses = {payment['status'] for payment in response.data['payments']}
        self.assertEqual(statuses, {'PENDING', 'FAILED'})

    def test_multiple_invoices_and_refund_reduce_net_applied_balance(self):
        payment = self.record('80.00', reference='CF-REFUND')
        Refund.objects.create(
            merchant=self.merchant, customer=self.customer, original_payment=payment,
            invoice=self.invoice, amount=Decimal('20.00'), status=RefundStatus.REFUNDED,
            method=RefundMethod.CASH,
        )
        second = create_invoice(
            self.merchant, self.customer, {'invoice_number': 'CF-002'},
            [{'name': 'Additional', 'quantity': 1, 'unit_price': 40}], status=InvoiceStatus.ISSUED,
        )
        response = self.client.get(reverse('customer_detail', kwargs={'pk': self.customer.pk}))
        self.assertEqual(len(response.data['invoices']), 2)
        first = next(invoice for invoice in response.data['invoices'] if invoice['id'] == str(self.invoice.pk))
        self.assertEqual(first['net_applied'], Decimal('60.00'))
        self.assertEqual(first['outstanding'], Decimal('140.00'))
        self.assertEqual(response.data['successful_refunds'], Decimal('20.00'))
        self.assertIn(str(second.pk), {invoice['id'] for invoice in response.data['invoices']})

    def test_collection_records_partial_payment_and_rejects_overpayment(self):
        url = reverse('invoice_collect_payment', kwargs={'pk': self.invoice.pk})
        response = self.client.post(url, {'amount': '75.00', 'payment_method': 'CASH', 'idempotency_key': 'partial-collect-1'}, format='json')
        self.assertEqual(response.status_code, 201)
        self.invoice.refresh_from_db()
        detail = self.client.get(reverse('customer_detail', kwargs={'pk': self.customer.pk}))
        self.assertEqual(detail.data['outstanding_amount'], Decimal('125.00'))
        duplicate = self.client.post(url, {'amount': '75.00', 'payment_method': 'CASH', 'idempotency_key': 'partial-collect-1'}, format='json')
        self.assertEqual(duplicate.status_code, 201)
        self.assertEqual(PaymentTransactionStatus.SUCCESS, duplicate.data['status'])
        self.assertEqual(response.data['id'], duplicate.data['id'])
        self.assertEqual(PaymentTransaction.objects.filter(invoice=self.invoice).count(), 1)
        too_much = self.client.post(url, {'amount': '125.01', 'payment_method': 'UPI', 'idempotency_key': 'overpay-attempt-1'}, format='json')
        self.assertEqual(too_much.status_code, 400)
        self.assertIn('outstanding', too_much.data['detail'].lower())

    def test_full_collection_marks_invoice_paid_through_existing_lifecycle_service(self):
        response = self.client.post(reverse('invoice_collect_payment', kwargs={'pk': self.invoice.pk}), {
            'amount': '200.00', 'payment_method': 'BANK', 'idempotency_key': 'full-collect-1',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, InvoiceStatus.PAID)

    def test_collection_is_merchant_scoped(self):
        other_invoice = create_invoice(
            self.other_merchant, self.other_customer, {'invoice_number': 'OTHER-1'},
            [{'name': 'Private', 'quantity': 1, 'unit_price': 10}], status=InvoiceStatus.ISSUED,
        )
        response = self.client.post(reverse('invoice_collect_payment', kwargs={'pk': other_invoice.pk}), {'amount': '1.00', 'payment_method': 'CASH'}, format='json')
        self.assertEqual(response.status_code, 404)

    def test_financial_detail_ignores_inconsistent_cross_merchant_relationships(self):
        from invoices.models import Invoice
        Invoice.objects.create(
            merchant=self.other_merchant, customer=self.customer, invoice_number='WRONG-MERCHANT',
            total_amount=Decimal('999.00'), status=InvoiceStatus.ISSUED,
        )
        PaymentTransaction.objects.create(
            merchant=self.other_merchant, customer=self.customer, invoice=self.invoice,
            amount=Decimal('90.00'), applied_amount=Decimal('90.00'), currency='INR',
            source=PaymentSource.CASH, payment_method='CASH', provider='test',
            transaction_reference='CROSS-MERCHANT-PAYMENT', status=PaymentTransactionStatus.SUCCESS,
        )
        response = self.client.get(reverse('customer_detail', kwargs={'pk': self.customer.pk}))
        self.assertEqual(response.data['total_invoiced'], Decimal('200.00'))
        self.assertEqual(response.data['total_received'], Decimal('0.00'))
        self.assertEqual([invoice['invoice_number'] for invoice in response.data['invoices']], ['CF-001'])

    def test_invoice_creation_supports_multiple_items_and_draft(self):
        response = self.client.post(reverse('invoice_list_create'), {
            'customer': str(self.customer.pk), 'save_as_draft': True, 'tax_amount': '10.00', 'discount_amount': '5.00',
            'items': [
                {'name': 'First', 'quantity': '2', 'unit_price': '20.00'},
                {'name': 'Second', 'quantity': '1', 'unit_price': '15.00'},
            ],
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['status'], 'DRAFT')
        self.assertEqual(response.data['total_amount'], '60.00')

    def test_invoice_creation_validation_rejects_bad_inputs_and_cross_merchant_customer(self):
        # Cross-merchant customer rejected
        res = self.client.post(reverse('invoice_list_create'), {
            'customer': str(self.other_customer.pk),
            'items': [{'name': 'Item', 'quantity': '1', 'unit_price': '10.00'}],
        }, format='json')
        self.assertEqual(res.status_code, 400)
        # Negative total (discount > subtotal + tax) rejected
        res = self.client.post(reverse('invoice_list_create'), {
            'customer': str(self.customer.pk), 'discount_amount': '500.00',
            'items': [{'name': 'Item', 'quantity': '1', 'unit_price': '10.00'}],
        }, format='json')
        self.assertEqual(res.status_code, 400)
        # Missing items rejected
        res = self.client.post(reverse('invoice_list_create'), {
            'customer': str(self.customer.pk), 'items': [],
        }, format='json')
        self.assertEqual(res.status_code, 400)

    def test_customer_without_invoices_and_overview_includes_unpaid_invoices(self):
        empty_customer = Customer.objects.create(merchant=self.merchant, name='No Invoices Customer')
        # Also create an inactive customer with an invoice to verify no KeyError
        inactive_customer = Customer.objects.create(merchant=self.merchant, name='Inactive Customer', is_active=False)
        create_invoice(
            self.merchant, inactive_customer, {'invoice_number': 'INACT-1'},
            [{'name': 'Old', 'quantity': 1, 'unit_price': 50}], status=InvoiceStatus.ISSUED,
        )
        response = self.client.get(reverse('customer_financials'))
        self.assertEqual(response.status_code, 200)
        by_id = {row['id']: row for row in response.data['results']}
        self.assertIn(str(empty_customer.pk), by_id)
        self.assertEqual(by_id[str(empty_customer.pk)]['financial_status'], 'NO_INVOICES')
        self.assertEqual(by_id[str(empty_customer.pk)]['total_invoiced'], Decimal('0.00'))
        self.assertEqual(by_id[str(empty_customer.pk)]['invoice_count'], 0)
        self.assertEqual(by_id[str(self.customer.pk)]['financial_status'], 'UNPAID')
        self.assertEqual(response.data['overview']['unpaid_invoices'], 1)
        self.assertEqual(response.data['overview']['total_invoiced'], Decimal('200.00'))

    def test_sorting_with_zero_amounts_and_null_last_payment_does_not_crash(self):
        Customer.objects.create(merchant=self.merchant, name='Zero Customer')
        for ordering in (
            'total_invoiced', '-total_invoiced',
            'total_received', '-total_received',
            'net_applied', '-net_applied',
            'outstanding_amount', '-outstanding_amount',
            'invoice_count', '-invoice_count',
            'last_payment_at', '-last_payment_at',
        ):
            res = self.client.get(reverse('customer_financials'), {'ordering': ordering})
            self.assertEqual(res.status_code, 200, f'Failed ordering={ordering}')

    def test_customer_financial_status_filters_and_multiple_payments_settle_invoice(self):
        paid_customer = Customer.objects.create(merchant=self.merchant, name='Paid Customer')
        paid_inv = create_invoice(
            self.merchant, paid_customer, {'invoice_number': 'PAID-1'},
            [{'name': 'Work', 'quantity': 1, 'unit_price': 100}], status=InvoiceStatus.ISSUED,
        )
        # Multiple payments settling one invoice
        self.record('40.00', reference='MP-1', invoice=paid_inv)
        self.record('60.00', reference='MP-2', invoice=paid_inv)

        partial_customer = Customer.objects.create(merchant=self.merchant, name='Partial Customer')
        partial_inv = create_invoice(
            self.merchant, partial_customer, {'invoice_number': 'PART-1'},
            [{'name': 'Work', 'quantity': 1, 'unit_price': 100}], status=InvoiceStatus.ISSUED,
        )
        self.record('30.00', reference='MP-3', invoice=partial_inv)

        for status_filter, expected_names in (
            ('unpaid', {'Alpha customer'}),
            ('partially_paid', {'Partial Customer'}),
            ('paid', {'Paid Customer'}),
            ('outstanding', {'Alpha customer', 'Partial Customer'}),
        ):
            res = self.client.get(reverse('customer_financials'), {'status': status_filter})
            self.assertEqual(res.status_code, 200)
            self.assertEqual({r['name'] for r in res.data['results']}, expected_names, f'Filter {status_filter}')
            # Overview remains merchant-wide regardless of active filter
            self.assertEqual(res.data['overview']['unpaid_invoices'], 1)
            self.assertEqual(res.data['overview']['partially_paid_invoices'], 1)
            self.assertEqual(res.data['overview']['fully_paid_invoices'], 1)

    def test_unallocated_payment_counts_received_but_not_applied_or_outstanding(self):
        PaymentTransaction.objects.create(
            merchant=self.merchant, customer=self.customer, invoice=None,
            amount=Decimal('50.00'), applied_amount=Decimal('0.00'), currency='INR',
            source=PaymentSource.BANK, payment_method='BANK', provider='test',
            transaction_reference='UNLINKED-1', status=PaymentTransactionStatus.SUCCESS,
            payment_timestamp=timezone.now(),
        )
        detail = self.client.get(reverse('customer_detail', kwargs={'pk': self.customer.pk}))
        self.assertEqual(detail.data['total_received'], Decimal('50.00'))
        self.assertEqual(detail.data['net_applied'], Decimal('0.00'))
        self.assertEqual(detail.data['unapplied_amount'], Decimal('50.00'))
        self.assertEqual(detail.data['outstanding_amount'], Decimal('200.00'))

    def test_collection_rejects_conflicting_idempotency_key_draft_invoice_and_bad_amount(self):
        url = reverse('invoice_collect_payment', kwargs={'pk': self.invoice.pk})
        first = self.client.post(url, {'amount': '50.00', 'payment_method': 'CASH', 'idempotency_key': 'idem-key-1'}, format='json')
        self.assertEqual(first.status_code, 201)
        self.assertTrue(FinancialAuditLog.objects.filter(
            merchant=self.merchant, event_type='INVOICE_PAYMENT_COLLECTED', entity_id=first.data['id']
        ).exists())
        # Conflicting payload with same key rejected
        conflict = self.client.post(url, {'amount': '60.00', 'payment_method': 'CASH', 'idempotency_key': 'idem-key-1'}, format='json')
        self.assertEqual(conflict.status_code, 400)
        # Zero/negative rejected
        zero = self.client.post(url, {'amount': '0.00', 'payment_method': 'CASH', 'idempotency_key': 'zero-1'}, format='json')
        self.assertEqual(zero.status_code, 400)
        # More than 2 decimal places rejected by serializer
        bad_prec = self.client.post(url, {'amount': '10.125', 'payment_method': 'CASH', 'idempotency_key': 'prec-1'}, format='json')
        self.assertEqual(bad_prec.status_code, 400)
        # Draft invoice collection rejected
        draft = create_invoice(
            self.merchant, self.customer, {'invoice_number': 'DRAFT-COL-1'},
            [{'name': 'Draft Item', 'quantity': 1, 'unit_price': 100}], status=InvoiceStatus.DRAFT,
        )
        draft_res = self.client.post(reverse('invoice_collect_payment', kwargs={'pk': draft.pk}), {
            'amount': '50.00', 'payment_method': 'CASH', 'idempotency_key': 'draft-col-1',
        }, format='json')
        self.assertEqual(draft_res.status_code, 400)

    def test_cash_received_rejects_expired_cancelled_and_mismatched_requests(self):
        # Cancelled request
        cancelled_pr = create_payment_request(self.merchant, Decimal('50.00'), customer=self.customer, invoice=self.invoice)
        cancelled_pr.status = PaymentRequestStatus.CANCELLED
        cancelled_pr.save(update_fields=['status'])
        res = self.client.post(reverse('payment_request_confirm_cash', kwargs={'pk': cancelled_pr.pk}))
        self.assertEqual(res.status_code, 400)

        # Expired request
        expired_pr = create_payment_request(self.merchant, Decimal('50.00'), customer=self.customer, invoice=self.invoice)
        expired_pr.expires_at = timezone.now() - timedelta(minutes=5)
        expired_pr.save(update_fields=['expires_at'])
        res = self.client.post(reverse('payment_request_confirm_cash', kwargs={'pk': expired_pr.pk}))
        self.assertEqual(res.status_code, 400)

        # Customer / invoice mismatch (simulating corrupted row)
        other_same_merchant_customer = Customer.objects.create(merchant=self.merchant, name='Mismatch Customer')
        mismatch_pr = PaymentRequest.objects.create(
            merchant=self.merchant, customer=other_same_merchant_customer, invoice=self.invoice,
            amount=Decimal('50.00'), currency='INR', reference='PREQ-MISMATCH-1', status=PaymentRequestStatus.CREATED,
        )
        res = self.client.post(reverse('payment_request_confirm_cash', kwargs={'pk': mismatch_pr.pk}))
        self.assertEqual(res.status_code, 400)

        # Valid cash received updates invoice balance accurately
        valid_pr = create_payment_request(self.merchant, Decimal('80.00'), customer=self.customer, invoice=self.invoice)
        res = self.client.post(reverse('payment_request_confirm_cash', kwargs={'pk': valid_pr.pk}))
        self.assertEqual(res.status_code, 201)
        detail = self.client.get(reverse('customer_detail', kwargs={'pk': self.customer.pk}))
        self.assertEqual(detail.data['outstanding_amount'], Decimal('120.00'))

    def test_draft_and_cancelled_invoices_have_not_applicable_payment_status(self):
        create_invoice(
            self.merchant, self.customer, {'invoice_number': 'DRAFT-STAT-1'},
            [{'name': 'Item', 'quantity': 1, 'unit_price': 0}], status=InvoiceStatus.DRAFT,
        )
        detail = self.client.get(reverse('customer_detail', kwargs={'pk': self.customer.pk}))
        draft_row = next(inv for inv in detail.data['invoices'] if inv['invoice_number'] == 'DRAFT-STAT-1')
        self.assertEqual(draft_row['payment_status'], 'NOT_APPLICABLE')


class ConcurrentInvoiceCollectionTests(TransactionTestCase):
    reset_sequences = True

    @classmethod
    def setUpClass(cls):
        if connection.vendor == 'postgresql':
            validate_postgres_test_database_identity(connection)
        super().setUpClass()

    def setUp(self):
        user = get_user_model().objects.create_user(email='concurrent@example.test', password='test-pass')
        self.merchant = Merchant.objects.create(owner=user, business_name='Concurrent merchant', phone_number='333')
        self.customer = Customer.objects.create(merchant=self.merchant, name='Concurrent customer')
        self.invoice = create_invoice(
            self.merchant, self.customer, {'invoice_number': 'CONCURRENT-1'},
            [{'name': 'Only item', 'quantity': 1, 'unit_price': 100}], status=InvoiceStatus.ISSUED,
        )

    def test_concurrent_collections_cannot_overapply_invoice(self):
        if connection.vendor != 'postgresql':
            self.skipTest('Row-level concurrency behavior requires PostgreSQL.')

        def collect(reference):
            close_old_connections()
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET lock_timeout = '5s'")
                    cursor.execute("SET statement_timeout = '15s'")
                return collect_invoice_payment(
                    merchant=self.merchant, invoice=self.invoice, amount=Decimal('70.00'),
                    payment_method='CASH', idempotency_key=reference,
                )
            except ValueError as exc:
                return exc
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(collect, ('CONCURRENT-A', 'CONCURRENT-B')))
        self.assertEqual(sum(not isinstance(result, ValueError) for result in results), 1)
        from payments.balances import calculate_invoice_balance
        self.assertEqual(calculate_invoice_balance(self.invoice)['outstanding'], Decimal('30.00'))

