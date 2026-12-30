from datetime import timedelta
from decimal import Decimal
import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from customers.models import Customer, Merchant
from invoices.models import Invoice, InvoiceStatus
from payments.models import (
    PaymentSource,
    PaymentTransaction,
    PaymentTransactionStatus,
    Refund,
    RefundStatus,
)
from reconciliation.models import MatchType, ReconciliationRecord, ReconciliationStatus


User = get_user_model()


class CustomerWisePaymentFilteringTests(TestCase):
    def setUp(self):
        self.client_a = APIClient()
        self.user_a = User.objects.create_user(email='owner_a@example.com', password='pw')
        self.merchant_a = Merchant.objects.create(
            owner=self.user_a,
            business_name='Merchant A',
            phone_number='9000000001',
            email='merch_a@example.com',
        )
        self.client_a.force_authenticate(user=self.user_a)

        self.client_b = APIClient()
        self.user_b = User.objects.create_user(email='owner_b@example.com', password='pw')
        self.merchant_b = Merchant.objects.create(
            owner=self.user_b,
            business_name='Merchant B',
            phone_number='9000000002',
            email='merch_b@example.com',
        )
        self.client_b.force_authenticate(user=self.user_b)

        self.cust_alpha = Customer.objects.create(
            merchant=self.merchant_a,
            name='Alpha Enterprises',
            email='billing@alpha.test',
            phone_number='9876543210',
        )
        self.cust_beta = Customer.objects.create(
            merchant=self.merchant_a,
            name='Beta Retail',
            email='accounts@betaretail.test',
            phone_number='9123456789',
        )
        self.cust_other = Customer.objects.create(
            merchant=self.merchant_b,
            name='Alpha Other Merchant',
            email='alpha@other.test',
            phone_number='9876543210',
        )

        self.inv_alpha = Invoice.objects.create(
            merchant=self.merchant_a,
            customer=self.cust_alpha,
            invoice_number='INV-ALPHA-1',
            subtotal=Decimal('1000.00'),
            total_amount=Decimal('1000.00'),
            status=InvoiceStatus.ISSUED,
        )
        self.inv_beta = Invoice.objects.create(
            merchant=self.merchant_a,
            customer=self.cust_beta,
            invoice_number='INV-BETA-1',
            subtotal=Decimal('500.00'),
            total_amount=Decimal('500.00'),
            status=InvoiceStatus.ISSUED,
        )
        self.inv_other = Invoice.objects.create(
            merchant=self.merchant_b,
            customer=self.cust_other,
            invoice_number='INV-OTHER-1',
            subtotal=Decimal('800.00'),
            total_amount=Decimal('800.00'),
            status=InvoiceStatus.ISSUED,
        )

        now = timezone.now()
        self.tx_alpha_applied = PaymentTransaction.objects.create(
            merchant=self.merchant_a,
            customer=self.cust_alpha,
            invoice=self.inv_alpha,
            amount=Decimal('600.00'),
            applied_amount=Decimal('600.00'),
            transaction_reference='TX-ALPHA-APPLIED',
            provider_transaction_id='PROV-ALPHA-1',
            utr='UTR111ALPHA',
            source=PaymentSource.UPI,
            payment_method='UPI',
            status=PaymentTransactionStatus.SUCCESS,
            payment_timestamp=now - timedelta(days=2),
        )
        self.tx_alpha_unlinked = PaymentTransaction.objects.create(
            merchant=self.merchant_a,
            customer=self.cust_alpha,
            invoice=None,
            amount=Decimal('250.50'),
            applied_amount=Decimal('0.00'),
            transaction_reference='TX-ALPHA-UNLINKED',
            provider_transaction_id='PROV-ALPHA-2',
            utr='UTR222ALPHA',
            source=PaymentSource.BANK,
            payment_method='NEFT',
            status=PaymentTransactionStatus.SUCCESS,
            payment_timestamp=now - timedelta(days=1),
        )
        self.tx_alpha_pending = PaymentTransaction.objects.create(
            merchant=self.merchant_a,
            customer=self.cust_alpha,
            invoice=self.inv_alpha,
            amount=Decimal('400.00'),
            applied_amount=Decimal('0.00'),
            transaction_reference='TX-ALPHA-PENDING',
            source=PaymentSource.UPI,
            payment_method='UPI',
            status=PaymentTransactionStatus.PENDING,
            payment_timestamp=now,
        )
        self.tx_alpha_failed = PaymentTransaction.objects.create(
            merchant=self.merchant_a,
            customer=self.cust_alpha,
            invoice=self.inv_alpha,
            amount=Decimal('300.00'),
            applied_amount=Decimal('0.00'),
            transaction_reference='TX-ALPHA-FAILED',
            source=PaymentSource.CARD,
            payment_method='CARD',
            status=PaymentTransactionStatus.FAILED,
            payment_timestamp=now,
        )
        self.tx_beta_success = PaymentTransaction.objects.create(
            merchant=self.merchant_a,
            customer=self.cust_beta,
            invoice=self.inv_beta,
            amount=Decimal('500.00'),
            applied_amount=Decimal('500.00'),
            transaction_reference='TX-BETA-OK',
            source=PaymentSource.CASH,
            payment_method='CASH',
            status=PaymentTransactionStatus.SUCCESS,
            payment_timestamp=now - timedelta(days=5),
        )
        self.tx_other = PaymentTransaction.objects.create(
            merchant=self.merchant_b,
            customer=self.cust_other,
            invoice=self.inv_other,
            amount=Decimal('800.00'),
            applied_amount=Decimal('800.00'),
            transaction_reference='TX-OTHER-OK',
            source=PaymentSource.UPI,
            payment_method='UPI',
            status=PaymentTransactionStatus.SUCCESS,
            payment_timestamp=now,
        )

        ReconciliationRecord.objects.create(
            merchant=self.merchant_a,
            payment=self.tx_alpha_applied,
            invoice=self.inv_alpha,
            match_type=MatchType.PARTIAL_MATCH,
            status=ReconciliationStatus.CONFIRMED,
            expected_amount=Decimal('1000.00'),
            received_amount=Decimal('600.00'),
            difference_amount=Decimal('400.00'),
        )
        ReconciliationRecord.objects.create(
            merchant=self.merchant_a,
            payment=self.tx_alpha_unlinked,
            match_type=MatchType.UNMATCHED_PAYMENT,
            status=ReconciliationStatus.PENDING_REVIEW,
            expected_amount=Decimal('0.00'),
            received_amount=Decimal('250.50'),
            difference_amount=Decimal('250.50'),
        )

        self.list_url = reverse('payment_transaction_list')
        self.summary_url = reverse('payment_transaction_summary')
        self.customers_url = reverse('customer_list_create')

    def test_customer_search_supports_name_email_and_phone_with_isolation(self):
        for term in ('Alpha', 'billing@alpha.test', '9876543210'):
            res = self.client_a.get(self.customers_url, {'search': term})
            self.assertEqual(res.status_code, status.HTTP_200_OK)
            ids = [row['id'] for row in res.data['results']]
            self.assertEqual(ids, [str(self.cust_alpha.pk)])

        res_email = self.client_a.get(self.customers_url, {'search': 'betaretail.test'})
        self.assertEqual(res_email.status_code, status.HTTP_200_OK)
        self.assertEqual([r['id'] for r in res_email.data['results']], [str(self.cust_beta.pk)])

    def test_filter_by_customer_and_summary_excludes_pending_and_failed(self):
        res = self.client_a.get(self.list_url, {'customer': str(self.cust_alpha.pk)})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['count'], 4)

        summary = res.data['summary']
        self.assertEqual(summary['total_payments'], 4)
        self.assertEqual(summary['successful_payments'], 2)
        self.assertEqual(summary['pending_payments'], 1)
        self.assertEqual(summary['failed_payments'], 1)
        self.assertEqual(summary['total_received'], '850.50')
        self.assertEqual(summary['total_applied'], '600.00')
        self.assertEqual(summary['total_unapplied'], '250.50')
        self.assertIsNotNone(summary['latest_payment_at'])

        # Standalone summary endpoint matches identically
        sum_res = self.client_a.get(self.summary_url, {'customer': str(self.cust_alpha.pk)})
        self.assertEqual(sum_res.status_code, status.HTTP_200_OK)
        self.assertEqual(sum_res.data, summary)

        # Serializer enriches display fields without extra client fetches
        sample = next(r for r in res.data['results'] if r['transaction_reference'] == 'TX-ALPHA-APPLIED')
        self.assertEqual(sample['customer_name'], 'Alpha Enterprises')
        self.assertEqual(sample['customer_email'], 'billing@alpha.test')
        self.assertEqual(sample['invoice_number'], 'INV-ALPHA-1')
        self.assertEqual(sample['invoice_total_amount'], '1000.00')

    def test_combined_filters_and_search(self):
        # Customer + status + payment_method + reconciliation_status + search (UTR)
        res = self.client_a.get(self.list_url, {
            'customer': str(self.cust_alpha.pk),
            'status': 'SUCCESS',
            'payment_method': 'neft',
            'reconciliation_status': 'PENDING_REVIEW',
            'search': 'UTR222',
        })
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['count'], 1)
        self.assertEqual(res.data['results'][0]['transaction_reference'], 'TX-ALPHA-UNLINKED')

        # NOT_PROCESSED reconciliation filter
        unproc = self.client_a.get(self.list_url, {'reconciliation_status': 'NOT_PROCESSED'})
        self.assertEqual(unproc.status_code, status.HTTP_200_OK)
        refs = {r['transaction_reference'] for r in unproc.data['results']}
        self.assertEqual(refs, {'TX-BETA-OK'})

        # Date range filter
        start = (timezone.now() - timedelta(days=3)).date().isoformat()
        end = (timezone.now() - timedelta(days=1)).date().isoformat()
        date_res = self.client_a.get(self.list_url, {'start_date': start, 'end_date': end})
        self.assertEqual(date_res.status_code, status.HTTP_200_OK)
        date_refs = {r['transaction_reference'] for r in date_res.data['results']}
        self.assertEqual(date_refs, {'TX-ALPHA-APPLIED', 'TX-ALPHA-UNLINKED'})

        # Invoice filter
        inv_res = self.client_a.get(self.list_url, {'invoice': str(self.inv_beta.pk)})
        self.assertEqual(inv_res.status_code, status.HTTP_200_OK)
        self.assertEqual([r['transaction_reference'] for r in inv_res.data['results']], ['TX-BETA-OK'])

    def test_invoice_customer_ownership_is_authoritative(self):
        # Simulate mismatched payment.customer pointing to beta while linked to alpha's invoice
        tx = PaymentTransaction.objects.create(
            merchant=self.merchant_a,
            customer=self.cust_beta,
            invoice=self.inv_alpha,
            amount=Decimal('100.00'),
            applied_amount=Decimal('100.00'),
            transaction_reference='TX-OWNER-CHECK',
            source=PaymentSource.UPI,
            payment_method='UPI',
            status=PaymentTransactionStatus.SUCCESS,
            payment_timestamp=timezone.now(),
        )
        res_alpha = self.client_a.get(self.list_url, {'customer': str(self.cust_alpha.pk)})
        alpha_ids = {r['id'] for r in res_alpha.data['results']}
        self.assertIn(str(tx.pk), alpha_ids)

        res_beta = self.client_a.get(self.list_url, {'customer': str(self.cust_beta.pk)})
        beta_ids = {r['id'] for r in res_beta.data['results']}
        self.assertNotIn(str(tx.pk), beta_ids)

    def test_cross_merchant_filter_returns_empty_and_zero_summary(self):
        res_cust = self.client_a.get(self.list_url, {'customer': str(self.cust_other.pk)})
        self.assertEqual(res_cust.status_code, status.HTTP_200_OK)
        self.assertEqual(res_cust.data['count'], 0)
        self.assertEqual(res_cust.data['summary']['total_received'], '0.00')

        res_inv = self.client_a.get(self.list_url, {'invoice': str(self.inv_other.pk)})
        self.assertEqual(res_inv.status_code, status.HTTP_200_OK)
        self.assertEqual(res_inv.data['count'], 0)

    def test_invalid_query_params_return_400(self):
        bad_cust = self.client_a.get(self.list_url, {'customer': 'not-a-uuid'})
        self.assertEqual(bad_cust.status_code, status.HTTP_400_BAD_REQUEST)

        bad_inv = self.client_a.get(self.list_url, {'invoice': 'bad-id'})
        self.assertEqual(bad_inv.status_code, status.HTTP_400_BAD_REQUEST)

        bad_status = self.client_a.get(self.list_url, {'status': 'FAKE_STATUS'})
        self.assertEqual(bad_status.status_code, status.HTTP_400_BAD_REQUEST)

        bad_date = self.client_a.get(self.list_url, {'start_date': '2026-99-99'})
        self.assertEqual(bad_date.status_code, status.HTTP_400_BAD_REQUEST)

        inverted = self.client_a.get(self.list_url, {'start_date': '2026-12-20', 'end_date': '2026-12-10'})
        self.assertEqual(inverted.status_code, status.HTTP_400_BAD_REQUEST)

    def test_refund_detail_financial_breakdown_consistency(self):
        inv = Invoice.objects.create(
            merchant=self.merchant_a,
            customer=self.cust_alpha,
            invoice_number='INV-OVERPAY-1',
            subtotal=Decimal('1000.00'),
            total_amount=Decimal('1000.00'),
            status=InvoiceStatus.PAID,
        )
        tx = PaymentTransaction.objects.create(
            merchant=self.merchant_a,
            customer=self.cust_alpha,
            invoice=inv,
            amount=Decimal('1250.00'),
            applied_amount=Decimal('1000.00'),
            transaction_reference='TX-OVERPAY-REFUND',
            source=PaymentSource.UPI,
            payment_method='UPI',
            status=PaymentTransactionStatus.SUCCESS,
            payment_timestamp=timezone.now(),
        )
        refund = Refund.objects.create(
            merchant=self.merchant_a,
            customer=self.cust_alpha,
            original_payment=tx,
            invoice=inv,
            amount=Decimal('250.00'),
            status=RefundStatus.PENDING,
            reason='Customer overpayment detected during reconciliation',
        )
        res = self.client_a.get(reverse('refund_detail', kwargs={'pk': refund.pk}))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        fb = res.data['financial_breakdown']
        self.assertEqual(fb['original_payment_amount'], '1250.00')
        self.assertEqual(fb['original_payment_applied_amount'], '1000.00')
        self.assertEqual(fb['original_payment_unapplied_amount'], '250.00')
        self.assertEqual(fb['invoice_total_amount'], '1000.00')
        self.assertEqual(fb['invoice_outstanding_amount'], '0.00')
        self.assertEqual(fb['already_refunded_on_payment'], '0.00')
        self.assertEqual(fb['remaining_refundable_amount'], '1250.00')
        self.assertEqual(fb['refund_amount'], '250.00')
        self.assertFalse(fb['is_full_refund'])
        self.assertEqual(res.data['origin_type'], 'OVERPAYMENT')
