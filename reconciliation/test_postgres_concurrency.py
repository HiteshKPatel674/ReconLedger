"""PostgreSQL-only lock-order regressions; SQLite deliberately skips these tests."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest import TestCase, skipUnless
from unittest.mock import MagicMock

from django.contrib.auth import get_user_model
from django.db import close_old_connections, connection, connections
from django.test import TransactionTestCase
from django.utils import timezone

from customers.models import Customer, Merchant
from invoices.models import Invoice, InvoiceStatus
from payments.models import PaymentRequest, PaymentTransaction, PaymentTransactionStatus
from payments.services import create_payment_request
from reconciliation.models import MatchType, ReconciliationRecord, ReconciliationStatus
from reconciliation.services import (
    confirm_match,
    reject_match,
    run_reconciliation_for_merchant,
)


EXPECTED_TEST_DATABASE = "test_myproject_db"
EXPECTED_DEVELOPMENT_DATABASE = "myproject_db"
EXPECTED_TEST_ROLE = "paytm_user"
EXPECTED_TEST_HOST = "127.0.0.1"
EXPECTED_TEST_PORT = "5432"


def validate_postgres_test_database_config(db_connection):
    """Fail closed unless Django routed this test connection to the approved DB."""
    if db_connection.vendor != "postgresql":
        raise RuntimeError("PostgreSQL concurrency tests require PostgreSQL.")

    config = db_connection.settings_dict
    if config.get("NAME") != EXPECTED_TEST_DATABASE:
        raise RuntimeError(
            "Refusing PostgreSQL concurrency tests: expected test database "
            f"{EXPECTED_TEST_DATABASE!r}, got {config.get('NAME')!r}."
        )
    if config.get("HOST") != EXPECTED_TEST_HOST:
        raise RuntimeError(
            f"Refusing PostgreSQL tests on unexpected host {config.get('HOST')!r}."
        )
    if str(config.get("PORT") or "5432") != EXPECTED_TEST_PORT:
        raise RuntimeError(
            f"Refusing PostgreSQL tests on unexpected port {config.get('PORT')!r}."
        )
    if config.get("USER") != EXPECTED_TEST_ROLE:
        raise RuntimeError(
            f"Refusing PostgreSQL tests with unexpected role {config.get('USER')!r}."
        )


def validate_postgres_test_database_identity(db_connection):
    """Verify the connected server identity after checking the configured target."""
    validate_postgres_test_database_config(db_connection)
    with db_connection.cursor() as cursor:
        cursor.execute(
            "SELECT current_database(), current_user, host(inet_server_addr()), inet_server_port()"
        )
        database_name, role_name, server_address, server_port = cursor.fetchone()

    expected = (
        EXPECTED_TEST_DATABASE,
        EXPECTED_TEST_ROLE,
        EXPECTED_TEST_HOST,
        int(EXPECTED_TEST_PORT),
    )
    actual = (database_name, role_name, server_address, server_port)
    if actual != expected:
        raise RuntimeError(
            "Refusing PostgreSQL concurrency tests: connected server identity "
            f"{actual!r} does not match the approved test target {expected!r}."
        )


@skipUnless(connection.vendor == "postgresql", "PostgreSQL row-lock behavior is required")
class PostgreSQLFinancialLockOrderTests(TransactionTestCase):
    reset_sequences = True

    @classmethod
    def setUpClass(cls):
        validate_postgres_test_database_identity(connection)
        super().setUpClass()

    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(email="pg-lock@example.com", password="test")
        self.merchant = Merchant.objects.create(owner=self.user, business_name="PG Lock Merchant")
        self.customer = Customer.objects.create(merchant=self.merchant, name="PG Lock Customer")
        self.invoice = Invoice.objects.create(
            merchant=self.merchant,
            customer=self.customer,
            invoice_number="PG-LOCK-1",
            total_amount=Decimal("1000.00"),
            status=InvoiceStatus.ISSUED,
            issue_date=timezone.localdate(),
        )
        self.payment = PaymentTransaction.objects.create(
            merchant=self.merchant,
            customer=self.customer,
            amount=Decimal("500.00"),
            currency="INR",
            source="OTHER",
            provider="pg-lock-test",
            transaction_reference="PG-LOCK-PAYMENT",
            status=PaymentTransactionStatus.SUCCESS,
            payment_timestamp=timezone.now(),
        )
        self.record = ReconciliationRecord.objects.create(
            merchant=self.merchant,
            payment=self.payment,
            candidate_invoice=self.invoice,
            match_type=MatchType.POSSIBLE_MATCH,
            status=ReconciliationStatus.PENDING_REVIEW,
            expected_amount=self.invoice.total_amount,
            received_amount=self.payment.amount,
        )

    def _race_reconciliation_with_manual_action(self, action):
        barrier = Barrier(2)
        merchant_id = self.merchant.pk
        record_id = self.record.pk
        user_id = self.user.pk
        invoice_id = self.invoice.pk

        def run_with_connection(fn):
            close_old_connections()
            try:
                with connections["default"].cursor() as cursor:
                    cursor.execute("SET lock_timeout = '5s'")
                    cursor.execute("SET statement_timeout = '15s'")
                barrier.wait(timeout=5)
                return fn()
            finally:
                close_old_connections()

        def background_reconciliation():
            def work():
                merchant = Merchant.objects.get(pk=merchant_id)
                return run_reconciliation_for_merchant(merchant)
            return run_with_connection(work)

        def manual_action():
            def work():
                merchant = Merchant.objects.get(pk=merchant_id)
                user = get_user_model().objects.get(pk=user_id)
                try:
                    if action == "confirm":
                        return confirm_match(record_id, merchant, user, str(invoice_id))
                    return reject_match(record_id, merchant, user)
                except ValueError as exc:
                    # A serialized state change may make the second action no
                    # longer applicable; it must not surface a lock failure.
                    return exc
            return run_with_connection(work)

        with ThreadPoolExecutor(max_workers=2) as pool:
            reconciliation_future = pool.submit(background_reconciliation)
            manual_future = pool.submit(manual_action)
            reconciliation_future.result(timeout=20)
            manual_future.result(timeout=20)

    def test_background_reconciliation_and_manual_confirmation_do_not_deadlock(self):
        self._race_reconciliation_with_manual_action("confirm")

    def test_background_reconciliation_and_manual_rejection_do_not_deadlock(self):
        self._race_reconciliation_with_manual_action("reject")

    def test_concurrent_payment_request_reservations_do_not_exceed_outstanding(self):
        barrier = Barrier(2)
        merchant_id = self.merchant.pk
        invoice_id = self.invoice.pk

        def create_request():
            close_old_connections()
            try:
                with connections["default"].cursor() as cursor:
                    cursor.execute("SET lock_timeout = '5s'")
                    cursor.execute("SET statement_timeout = '15s'")
                barrier.wait(timeout=5)
                merchant = Merchant.objects.get(pk=merchant_id)
                invoice = Invoice.objects.get(pk=invoice_id)
                try:
                    return create_payment_request(merchant, Decimal("600.00"), invoice=invoice)
                except ValueError:
                    return None
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: create_request(), range(2)))

        self.assertEqual(sum(result is not None for result in results), 1)
        self.assertLessEqual(
            sum((request.amount for request in PaymentRequest.objects.filter(invoice=self.invoice)), Decimal("0.00")),
            self.invoice.total_amount,
        )

    def test_concurrent_cash_confirmations_create_only_one_payment(self):
        from django.urls import reverse
        from rest_framework.test import APIClient

        payment_request = create_payment_request(
            self.merchant, Decimal("250.00"), customer=self.customer, invoice=self.invoice
        )
        url = reverse("payment_request_confirm_cash", kwargs={"pk": payment_request.pk})
        barrier = Barrier(2)
        user_id = self.user.pk

        def confirm_once():
            close_old_connections()
            try:
                with connections["default"].cursor() as cursor:
                    cursor.execute("SET lock_timeout = '5s'")
                    cursor.execute("SET statement_timeout = '15s'")
                user = get_user_model().objects.get(pk=user_id)
                client = APIClient()
                client.force_authenticate(user=user)
                barrier.wait(timeout=5)
                return client.post(url).status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = sorted(pool.map(lambda _: confirm_once(), range(2)))

        self.assertEqual(statuses, [201, 400])
        payment_request.refresh_from_db()
        self.assertEqual(payment_request.status, "COMPLETED")
        self.assertEqual(
            PaymentTransaction.objects.filter(
                merchant=self.merchant,
                metadata__payment_request_id=str(payment_request.pk),
            ).count(),
            1,
        )

    def test_concurrent_reconciliation_of_same_invoice_with_unapplied_linked_payment(self):
        """Reconciles an invoice with an unapplied linked payment (nullable refund JOIN) concurrently."""
        from payments.balances import calculate_invoice_balance
        from payments.models import PaymentSource

        # Create a directly-linked unapplied SUCCESS payment (triggers unapplied_linked loop)
        # and a second payment with a REFUND_PENDING obligation (must stay untouched).
        tx_unapplied = PaymentTransaction.objects.create(
            merchant=self.merchant,
            customer=self.customer,
            invoice=self.invoice,
            amount=Decimal("600.00"),
            applied_amount=Decimal("0.00"),
            currency="INR",
            source=PaymentSource.CASH,
            payment_method="CASH",
            provider="manual_cash",
            transaction_reference="PG-UNAPPLIED-LINKED-1",
            status=PaymentTransactionStatus.SUCCESS,
            payment_timestamp=timezone.now(),
        )
        tx_with_refund = PaymentTransaction.objects.create(
            merchant=self.merchant,
            customer=self.customer,
            invoice=self.invoice,
            amount=Decimal("200.00"),
            applied_amount=Decimal("0.00"),
            currency="INR",
            source=PaymentSource.CASH,
            payment_method="CASH",
            provider="manual_cash",
            transaction_reference="PG-WITH-REFUND-1",
            status=PaymentTransactionStatus.SUCCESS,
            payment_timestamp=timezone.now(),
        )
        from payments.models import Refund, RefundStatus
        Refund.objects.create(
            merchant=self.merchant,
            customer=self.customer,
            original_payment=tx_with_refund,
            invoice=self.invoice,
            amount=Decimal("200.00"),
            status=RefundStatus.PENDING,
            reason="Pre-existing refund obligation",
        )

        barrier = Barrier(2)
        merchant_id = self.merchant.pk

        def reconcile_once():
            close_old_connections()
            try:
                with connections["default"].cursor() as cursor:
                    cursor.execute("SET lock_timeout = '5s'")
                    cursor.execute("SET statement_timeout = '15s'")
                merchant = Merchant.objects.get(pk=merchant_id)
                barrier.wait(timeout=5)
                return run_reconciliation_for_merchant(merchant)
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(reconcile_once) for _ in range(2)]
            for future in futures:
                future.result(timeout=20)

        tx_unapplied.refresh_from_db()
        tx_with_refund.refresh_from_db()
        # Self.payment (500.00 unlinked) is not linked to invoice; tx_unapplied gets applied once.
        self.assertEqual(tx_unapplied.applied_amount, Decimal("600.00"))
        # Payment with pre-existing refund obligation must NOT be touched by unapplied_linked loop.
        self.assertEqual(tx_with_refund.applied_amount, Decimal("0.00"))
        self.assertEqual(calculate_invoice_balance(self.invoice)["net_applied"], Decimal("600.00"))
        self.assertEqual(calculate_invoice_balance(self.invoice)["outstanding"], Decimal("400.00"))

    def test_concurrent_payment_allocation_cannot_overapply_invoice(self):
        """Two workers concurrently applying ₹700 each to a ₹1000 invoice must cap total applied at ₹1000."""
        from payments.balances import apply_payment_to_invoice, calculate_invoice_balance
        from django.db import transaction

        tx1 = PaymentTransaction.objects.create(
            merchant=self.merchant, customer=self.customer, amount=Decimal("700.00"),
            currency="INR", source="OTHER", provider="pg-alloc",
            transaction_reference="PG-ALLOC-1", status=PaymentTransactionStatus.SUCCESS,
            payment_timestamp=timezone.now(),
        )
        tx2 = PaymentTransaction.objects.create(
            merchant=self.merchant, customer=self.customer, amount=Decimal("700.00"),
            currency="INR", source="OTHER", provider="pg-alloc",
            transaction_reference="PG-ALLOC-2", status=PaymentTransactionStatus.SUCCESS,
            payment_timestamp=timezone.now(),
        )
        barrier = Barrier(2)
        invoice_id = self.invoice.pk

        def allocate(tx_id):
            close_old_connections()
            try:
                with connections["default"].cursor() as cursor:
                    cursor.execute("SET lock_timeout = '5s'")
                    cursor.execute("SET statement_timeout = '15s'")
                barrier.wait(timeout=5)
                with transaction.atomic():
                    inv = Invoice.objects.get(pk=invoice_id)
                    tx = PaymentTransaction.objects.get(pk=tx_id)
                    return apply_payment_to_invoice(tx, inv).applied_amount
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            applied_values = sorted(pool.map(allocate, (tx1.pk, tx2.pk)))

        self.assertEqual(applied_values, [Decimal("300.00"), Decimal("700.00")])
        bal = calculate_invoice_balance(self.invoice)
        self.assertEqual(bal["applied_amount"], Decimal("1000.00"))
        self.assertEqual(bal["outstanding"], Decimal("0.00"))
        self.assertEqual(bal["overpayment"], Decimal("400.00"))

    def test_concurrent_voice_approval_replay_executes_once(self):
        """Two concurrent POSTs replaying the same signed voice approval token must execute once."""
        from django.urls import reverse
        from rest_framework.test import APIClient
        from voice.approvals import issue_voice_action_approval
        from voice.serializers import VoiceExecutionSerializer

        raw_actions = [
            {
                "intent": "RECORD_PAYMENT",
                "amount": "150.00",
                "customer_id": str(self.customer.pk),
                "invoice_id": str(self.invoice.pk),
            }
        ]
        serializer = VoiceExecutionSerializer(data={"actions": raw_actions})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        token = issue_voice_action_approval(
            user=self.user,
            merchant=self.merchant,
            actions=serializer.validated_data["actions"],
        )
        payload = {"actions": [{**raw_actions[0], "approval_token": token}]}
        url = reverse("voice_execute")
        barrier = Barrier(2)
        user_id = self.user.pk

        def execute_once():
            close_old_connections()
            try:
                with connections["default"].cursor() as cursor:
                    cursor.execute("SET lock_timeout = '5s'")
                    cursor.execute("SET statement_timeout = '15s'")
                user = get_user_model().objects.get(pk=user_id)
                client = APIClient()
                client.force_authenticate(user=user)
                barrier.wait(timeout=5)
                return client.post(url, payload, format="json").status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = sorted(pool.map(lambda _: execute_once(), range(2)))

        self.assertEqual(statuses, [200, 409])
        self.assertEqual(
            PaymentTransaction.objects.filter(
                merchant=self.merchant,
                provider="VOICE_ASSISTANT",
                invoice=self.invoice,
            ).count(),
            1,
        )


class PostgreSQLTestDatabaseGuardTests(TestCase):
    """The identity guard is testable without connecting to PostgreSQL."""

    def valid_config(self):
        return MagicMock(
            vendor="postgresql",
            settings_dict={
                "NAME": EXPECTED_TEST_DATABASE,
                "HOST": EXPECTED_TEST_HOST,
                "PORT": EXPECTED_TEST_PORT,
                "USER": EXPECTED_TEST_ROLE,
            },
        )

    def test_guard_accepts_only_expected_test_database_configuration(self):
        validate_postgres_test_database_config(self.valid_config())

    def test_guard_rejects_development_database(self):
        db_connection = self.valid_config()
        db_connection.settings_dict["NAME"] = EXPECTED_DEVELOPMENT_DATABASE
        with self.assertRaisesRegex(RuntimeError, "Refusing PostgreSQL concurrency tests"):
            validate_postgres_test_database_config(db_connection)

    def test_guard_rejects_sqlite(self):
        db_connection = self.valid_config()
        db_connection.vendor = "sqlite"
        with self.assertRaisesRegex(RuntimeError, "require PostgreSQL"):
            validate_postgres_test_database_config(db_connection)
