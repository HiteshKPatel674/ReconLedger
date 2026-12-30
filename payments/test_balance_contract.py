"""Characterization tests for the approved payment-to-invoice balance contract.

These tests exercise the approved payment-to-invoice balance contract and the
financial integrity guards added by the consolidated Phase 3.2 remediation.
"""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from customers.models import Customer, Merchant
from customers.serializers import CustomerDetailSerializer
from invoices.models import Invoice, InvoiceStatus
from payments.models import (
    PaymentSource,
    PaymentTransaction,
    PaymentTransactionStatus,
    Refund,
    RefundStatus,
)
from payments.services import process_refund_in_dev
from payments.ingestion import PaymentIngestionService
from reconciliation.models import MatchType, ReconciliationRecord, ReconciliationStatus
from reconciliation.serializers import ReconciliationRecordSerializer
from reconciliation.services import confirm_match, run_reconciliation_for_merchant
from payments.balances import (
    calculate_customer_financials,
    calculate_invoice_balance,
    calculate_merchant_financials,
    apply_payment_to_invoice,
)


User = get_user_model()


class FinancialBalanceContractTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="balance@example.com", password="test")
        self.merchant = Merchant.objects.create(
            owner=self.user, business_name="Balance Merchant", currency="INR"
        )
        self.customer = Customer.objects.create(
            merchant=self.merchant, name="Balance Customer", email="customer@example.com"
        )
        self.invoice = Invoice.objects.create(
            merchant=self.merchant,
            customer=self.customer,
            invoice_number="BAL-001",
            total_amount=Decimal("10000.00"),
            subtotal=Decimal("10000.00"),
            status=InvoiceStatus.ISSUED,
            issue_date=timezone.localdate(),
            due_date=timezone.localdate() + timedelta(days=7),
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def create_payment(self, reference, amount, *, applied=None, invoice=None):
        amount = Decimal(amount)
        return PaymentTransaction.objects.create(
            merchant=self.merchant,
            customer=self.customer,
            invoice=invoice,
            amount=amount,
            applied_amount=Decimal(applied) if applied is not None else Decimal("0.00"),
            currency="INR",
            source=PaymentSource.PAYMENT_GATEWAY,
            provider="balance-contract-test",
            provider_transaction_id=reference,
            transaction_reference=reference,
            status=PaymentTransactionStatus.SUCCESS,
            payment_timestamp=timezone.now(),
        )

    def create_refund(self, payment, amount, status=RefundStatus.PENDING):
        return Refund.objects.create(
            merchant=self.merchant,
            customer=self.customer,
            original_payment=payment,
            invoice=self.invoice,
            amount=Decimal(amount),
            status=status,
        )

    def ingest_linked_payment(self, reference, amount):
        return PaymentIngestionService.ingest_transaction(
            merchant=self.merchant,
            amount=Decimal(amount),
            currency="INR",
            source=PaymentSource.PAYMENT_GATEWAY,
            payment_method="UPI",
            provider="balance-contract-ingestion-test",
            provider_transaction_id=reference,
            transaction_reference=reference,
            target_invoice=self.invoice,
        )

    def test_multiple_partial_payments_remain_linked_and_add_to_applied_balance(self):
        """One payment has at most one invoice; many payments may cover one invoice."""
        first = self.create_payment("PART-1", "4000.00", applied="4000.00", invoice=self.invoice)
        second = self.create_payment("PART-2", "3000.00", applied="3000.00", invoice=self.invoice)

        run_reconciliation_for_merchant(self.merchant)

        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.invoice_id, self.invoice.id)
        self.assertEqual(second.invoice_id, self.invoice.id)
        self.assertEqual(first.applied_amount + second.applied_amount, Decimal("7000.00"))
        self.assertEqual(first.unapplied_amount + second.unapplied_amount, Decimal("0.00"))
        self.assertEqual(
            CustomerDetailSerializer(self.customer).data["outstanding_amount"],
            Decimal("3000.00"),
        )

    def test_direct_invoice_payments_allocate_only_the_remaining_balance(self):
        first = self.ingest_linked_payment("DIRECT-PART-1", "4000.00")
        second = self.ingest_linked_payment("DIRECT-PART-2", "3000.00")
        run_reconciliation_for_merchant(self.merchant)

        first.refresh_from_db()
        second.refresh_from_db()
        balance = calculate_invoice_balance(self.invoice)
        self.assertEqual(first.applied_amount, Decimal("4000.00"))
        self.assertEqual(second.applied_amount, Decimal("3000.00"))
        self.assertEqual(balance["applied_amount"], Decimal("7000.00"))
        self.assertEqual(balance["unapplied_amount"], Decimal("0.00"))
        self.assertEqual(balance["outstanding"], Decimal("3000.00"))

    def test_manual_reconciliation_keeps_prior_payment_links_and_caps_application(self):
        payments = []
        for reference, amount in (("MANUAL-PART-1", "4000.00"), ("MANUAL-PART-2", "3000.00")):
            payment = self.create_payment(reference, amount)
            record = ReconciliationRecord.objects.create(
                merchant=self.merchant,
                payment=payment,
                candidate_invoice=self.invoice,
                match_type=MatchType.UNMATCHED_PAYMENT,
                status=ReconciliationStatus.UNMATCHED,
            )
            confirm_match(record.id, self.merchant, self.user, str(self.invoice.id))
            payments.append(payment)

        for payment in payments:
            payment.refresh_from_db()
            self.assertEqual(payment.invoice_id, self.invoice.id)
        balance = calculate_invoice_balance(self.invoice)
        self.assertEqual(balance["applied_amount"], Decimal("7000.00"))
        self.assertEqual(balance["outstanding"], Decimal("3000.00"))

    def test_manual_overpayment_is_capped_and_excess_has_refund_obligation(self):
        payment = self.create_payment("MANUAL-OVER", "12000.00")
        record = ReconciliationRecord.objects.create(
            merchant=self.merchant,
            payment=payment,
            candidate_invoice=self.invoice,
            match_type=MatchType.UNMATCHED_PAYMENT,
            status=ReconciliationStatus.UNMATCHED,
        )
        confirm_match(record.id, self.merchant, self.user, str(self.invoice.id))

        payment.refresh_from_db()
        refund = Refund.objects.get(original_payment=payment)
        balance = calculate_invoice_balance(self.invoice)
        self.assertEqual(payment.applied_amount, Decimal("10000.00"))
        self.assertEqual(payment.unapplied_amount, Decimal("2000.00"))
        self.assertEqual(refund.amount, Decimal("2000.00"))
        self.assertEqual(refund.status, RefundStatus.PENDING)
        self.assertEqual(balance["outstanding"], Decimal("0.00"))
        self.assertEqual(balance["overpayment"], Decimal("2000.00"))

    def test_payment_application_rejects_a_different_same_merchant_customer(self):
        other_customer = Customer.objects.create(
            merchant=self.merchant, name="Different Customer"
        )
        payment = self.create_payment("WRONG-CUSTOMER", "100.00")
        payment.customer = other_customer
        payment.save(update_fields=["customer"])

        with self.assertRaisesMessage(ValueError, "Payment customer must match the invoice customer"):
            with transaction.atomic():
                apply_payment_to_invoice(payment, self.invoice)

    def test_linked_successful_payment_is_applied_in_customer_balance(self):
        """A direct invoice-linked successful receipt must not disappear from applied totals."""
        self.ingest_linked_payment("DIRECT-1", "4000.00")
        run_reconciliation_for_merchant(self.merchant)

        customer_data = CustomerDetailSerializer(self.customer).data
        self.assertEqual(customer_data["total_received"], Decimal("4000.00"))
        self.assertEqual(customer_data["total_applied"], Decimal("4000.00"))
        self.assertEqual(customer_data["outstanding_amount"], Decimal("6000.00"))

    def test_invoice_customer_dashboard_and_report_share_one_outstanding_value(self):
        self.ingest_linked_payment("API-DIRECT", "4000.00")
        run_reconciliation_for_merchant(self.merchant)

        invoice_response = self.client.get(f"/api/v1/invoices/{self.invoice.id}/")
        customer_response = self.client.get(f"/api/v1/customers/{self.customer.id}/")
        dashboard_response = self.client.get("/api/v1/dashboard/summary/")
        report_response = self.client.get("/api/v1/reports/summary/")
        reconciliation_response = self.client.get("/api/v1/reconciliation/summary/")
        reconciliation_record = ReconciliationRecord.objects.get(invoice=self.invoice)
        reconciliation_detail = self.client.get(f"/api/v1/reconciliation/{reconciliation_record.id}/")

        for name, response in (
            ("invoice", invoice_response),
            ("customer", customer_response),
            ("dashboard", dashboard_response),
            ("report", report_response),
            ("reconciliation summary", reconciliation_response),
            ("reconciliation detail", reconciliation_detail),
        ):
            with self.subTest(api=name, check="status"):
                self.assertEqual(response.status_code, 200)
        with self.subTest(api="invoice", check="outstanding"):
            self.assertEqual(invoice_response.data["outstanding_amount"], Decimal("6000.00"))
        with self.subTest(api="customer", check="outstanding"):
            self.assertEqual(customer_response.data["outstanding_amount"], Decimal("6000.00"))
        with self.subTest(api="dashboard", check="global outstanding"):
            self.assertEqual(dashboard_response.data["total_outstanding"], "6000.00")
        with self.subTest(api="dashboard", check="customer outstanding"):
            self.assertEqual(dashboard_response.data["total_outstanding_customers_amount"], "6000.00")
        with self.subTest(api="report", check="pending"):
            self.assertEqual(report_response.data["financials"]["total_pending"], Decimal("6000.00"))
        with self.subTest(api="reconciliation summary", check="outstanding"):
            self.assertEqual(reconciliation_response.data["total_outstanding"], "6000.00")
        with self.subTest(api="reconciliation detail", check="outstanding"):
            self.assertEqual(reconciliation_detail.data["invoice_balance"]["outstanding"], Decimal("6000.00"))

        self.assertEqual(invoice_response.data["gross_received"], Decimal("4000.00"))
        self.assertEqual(customer_response.data["total_received"], Decimal("4000.00"))
        self.assertEqual(dashboard_response.data["total_received"], "4000.00")
        self.assertEqual(report_response.data["financials"]["total_received"], Decimal("4000.00"))
        self.assertEqual(reconciliation_response.data["total_received"], "4000.00")

    def test_refunded_applied_amount_reopens_invoice_balance(self):
        payment = self.create_payment(
            "REFUND-PART", "10000.00", applied="10000.00", invoice=self.invoice
        )
        run_reconciliation_for_merchant(self.merchant)
        refund = self.create_refund(payment, "2000.00")

        process_refund_in_dev(
            refund.id, self.merchant, method="BANK_TRANSFER", reference="REF-2000"
        )

        customer_data = CustomerDetailSerializer(self.customer).data
        invoice_response = self.client.get(f"/api/v1/invoices/{self.invoice.id}/")
        dashboard_response = self.client.get("/api/v1/dashboard/summary/")
        report_response = self.client.get("/api/v1/reports/summary/")
        reconciliation_response = self.client.get("/api/v1/reconciliation/summary/")
        with self.subTest(api="customer", check="outstanding"):
            self.assertEqual(customer_data["outstanding_amount"], Decimal("2000.00"))
        with self.subTest(api="invoice", check="status"):
            self.assertEqual(invoice_response.status_code, 200)
        with self.subTest(api="invoice", check="outstanding"):
            self.assertEqual(invoice_response.data["outstanding_amount"], Decimal("2000.00"))
        with self.subTest(api="dashboard", check="outstanding"):
            self.assertEqual(dashboard_response.data["total_outstanding"], "2000.00")
        with self.subTest(api="reports", check="outstanding"):
            self.assertEqual(report_response.data["financials"]["total_pending"], Decimal("2000.00"))
        with self.subTest(api="reconciliation", check="outstanding"):
            self.assertEqual(reconciliation_response.data["total_outstanding"], "2000.00")
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, InvoiceStatus.ISSUED)

    def test_refund_of_unapplied_overpayment_does_not_reduce_applied_balance(self):
        payment = self.create_payment(
            "REFUND-EXCESS", "12000.00", applied="10000.00", invoice=self.invoice
        )
        refund = self.create_refund(payment, "2000.00")

        process_refund_in_dev(
            refund.id, self.merchant, method="BANK_TRANSFER", reference="REF-EXCESS"
        )

        payment.refresh_from_db()
        customer_data = CustomerDetailSerializer(self.customer).data
        self.assertEqual(payment.unapplied_amount, Decimal("2000.00"))
        self.assertEqual(customer_data["total_applied"], Decimal("10000.00"))
        self.assertEqual(customer_data["outstanding_amount"], Decimal("0.00"))
        balance = calculate_invoice_balance(self.invoice)
        self.assertEqual(balance["successful_refunds"], Decimal("2000.00"))
        self.assertEqual(balance["net_applied"], Decimal("10000.00"))
        self.assertEqual(balance["outstanding"], Decimal("0.00"))

    def test_failed_and_cancelled_refunds_are_not_pending_or_refunded(self):
        self.create_payment(
            "REFUND-STATUS-BASE", "10000.00", applied="10000.00", invoice=self.invoice
        )
        run_reconciliation_for_merchant(self.merchant)

        for status_value in (RefundStatus.FAILED, RefundStatus.CANCELLED):
            with self.subTest(status=status_value):
                payment = self.create_payment(
                    f"REFUND-{status_value}", "500.00", invoice=self.invoice
                )
                self.create_refund(payment, "500.00", status=status_value)
                record = ReconciliationRecord.objects.create(
                    merchant=self.merchant,
                    payment=payment,
                    candidate_invoice=self.invoice,
                    match_type=MatchType.OVERPAYMENT,
                    status=ReconciliationStatus.AUTO_MATCHED,
                )
                summary = ReconciliationRecordSerializer(record).data["refund_summary"]
                self.assertEqual(summary["total_refunded"], "0.00")
                self.assertEqual(summary["total_pending"], "0.00")

    def test_canonical_refund_totals_include_only_pending_processing_and_refunded(self):
        for index, status_value in enumerate((
            RefundStatus.PENDING,
            RefundStatus.PROCESSING,
            RefundStatus.REFUNDED,
            RefundStatus.FAILED,
            RefundStatus.CANCELLED,
        )):
            payment = self.create_payment(
                f"REFUND-AGG-{index}", "100.00", applied="100.00", invoice=self.invoice
            )
            self.create_refund(payment, "100.00", status=status_value)

        balance = calculate_invoice_balance(self.invoice)
        self.assertEqual(balance["pending_refund_due"], Decimal("200.00"))
        self.assertEqual(balance["successful_refunds"], Decimal("100.00"))
        self.assertEqual(balance["refunded_from_applied"], Decimal("100.00"))
        record = ReconciliationRecord.objects.create(
            merchant=self.merchant,
            invoice=self.invoice,
            match_type=MatchType.PARTIAL_MATCH,
            status=ReconciliationStatus.PENDING_REVIEW,
        )
        summary = ReconciliationRecordSerializer(record).data["refund_summary"]
        self.assertEqual(summary["total_pending"], "200.00")
        self.assertEqual(summary["total_refunded"], "100.00")

    def test_database_rejects_invalid_payment_applications(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_payment("INVALID-UNLINKED-APPLICATION", "10.00", applied="1.00")

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_payment("INVALID-OVER-APPLICATION", "10.00", applied="11.00", invoice=self.invoice)

        with self.assertRaises(IntegrityError), transaction.atomic():
            PaymentTransaction.objects.create(
                merchant=self.merchant,
                customer=self.customer,
                invoice=self.invoice,
                amount=Decimal("10.00"),
                applied_amount=Decimal("1.00"),
                currency="INR",
                source=PaymentSource.OTHER,
                provider="constraint-test",
                transaction_reference="INVALID-PENDING-APPLICATION",
                status=PaymentTransactionStatus.PENDING,
            )

    def test_ingestion_idempotency_returns_same_transaction_and_rejects_conflicts(self):
        tx = self.ingest_linked_payment("IDEMPOTENT-1", "100.00")
        retry = self.ingest_linked_payment("IDEMPOTENT-1", "100.00")
        self.assertEqual(retry.pk, tx.pk)
        self.assertFalse(retry._is_new)

        with self.assertRaisesMessage(ValueError, "Idempotency key was already used"):
            self.ingest_linked_payment("IDEMPOTENT-1", "101.00")

    def test_ingestion_rejects_invoice_currency_mismatch(self):
        self.invoice.currency = "USD"
        self.invoice.save(update_fields=["currency"])
        with self.assertRaisesMessage(ValueError, "Payment currency must match the invoice currency"):
            self.ingest_linked_payment("CURRENCY-MISMATCH", "10.00")

    def test_draft_invoice_receipts_are_visible_as_unapplied_portfolio_funds(self):
        draft_user = User.objects.create_user(email="draft-balance@example.com", password="test")
        draft_merchant = Merchant.objects.create(
            owner=draft_user, business_name="Draft Balance Merchant", currency="INR"
        )
        draft_customer = Customer.objects.create(
            merchant=draft_merchant, name="Draft Balance Customer", email="draft-customer@example.com"
        )
        draft = Invoice.objects.create(
            merchant=draft_merchant,
            customer=draft_customer,
            invoice_number="BAL-DRAFT-1",
            total_amount=Decimal("100.00"),
            subtotal=Decimal("100.00"),
            status=InvoiceStatus.DRAFT,
        )
        PaymentTransaction.objects.create(
            merchant=draft_merchant,
            customer=draft_customer,
            invoice=draft,
            amount=Decimal("100.00"),
            applied_amount=Decimal("100.00"),
            currency="INR",
            source=PaymentSource.PAYMENT_GATEWAY,
            provider="draft-test",
            transaction_reference="DRAFT-RECEIPT",
            status=PaymentTransactionStatus.SUCCESS,
        )

        customer_totals = calculate_customer_financials(draft_customer)
        merchant_totals = calculate_merchant_financials(draft_merchant)

        self.assertEqual(customer_totals["total_invoiced"], Decimal("0.00"))
        self.assertEqual(customer_totals["total_applied"], Decimal("0.00"))
        self.assertEqual(customer_totals["unapplied_amount"], Decimal("100.00"))
        self.assertEqual(merchant_totals["applied_amount"], Decimal("0.00"))
        self.assertEqual(merchant_totals["unapplied_amount"], Decimal("100.00"))
        self.assertEqual(merchant_totals["outstanding"], Decimal("0.00"))

