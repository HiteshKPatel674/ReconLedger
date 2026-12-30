from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from scripts.data_migration.preflight_report import run_preflight


class SQLitePreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.db_path = self.root / "fixture.sqlite3"
        self.media_dir = self.root / "media"
        self.media_dir.mkdir()
        (self.media_dir / "bill-1.png").write_bytes(b"fake-image-bytes")

    def tearDown(self):
        self.temp_dir.cleanup()

    def _create_payments_table(self, rows):
        with closing(sqlite3.connect(self.db_path)) as db:
            db.execute(
                "CREATE TABLE payments_paymenttransaction "
                "(id TEXT PRIMARY KEY, amount TEXT, applied_amount TEXT, status TEXT, invoice_id TEXT, merchant_id TEXT)"
            )
            db.executemany(
                "INSERT INTO payments_paymenttransaction VALUES (?, ?, ?, ?, ?, ?)",
                rows,
            )
            db.commit()

    def test_clean_fixture_and_media_inventory_report_ready(self):
        self._create_payments_table([
            ("p1", "100.00", "100.00", "SUCCESS", "inv-1", "m1"),
            ("p2", "50.00", "0.00", "PENDING", None, "m1"),
        ])
        report = run_preflight(source=self.db_path, media_dir=self.media_dir)
        self.assertEqual(report["format_version"], 2)
        self.assertEqual(report["integrity_check"], "ok")
        self.assertEqual(report["foreign_key_violation_count"], 0)
        self.assertEqual(report["exception_count"], 0)
        self.assertTrue(report["ready_for_constraint_rollout"])
        self.assertEqual(report["media_inventory"]["file_count"], 1)
        self.assertEqual(report["media_inventory"]["total_bytes"], len(b"fake-image-bytes"))

    def test_detects_decimal_precision_and_payments_0007_violations(self):
        # Decimal boundary: 100.01 applied on 100.00 must be caught exactly
        self._create_payments_table([
            ("p1", "0.00", "0.00", "SUCCESS", None, "m1"),
            ("p2", "100.00", "100.01", "SUCCESS", "inv-1", "m1"),
            ("p3", "50.00", "20.00", "SUCCESS", None, "m1"),
            ("p4", "50.00", "10.00", "PENDING", "inv-1", "m1"),
        ])
        report = run_preflight(source=self.db_path)
        self.assertFalse(report["ready_for_constraint_rollout"])
        checks = report["payments_0007_preflight"]
        self.assertEqual(checks["non_positive_amount"], 1)
        self.assertEqual(checks["applied_out_of_bounds"], 1)
        self.assertEqual(checks["applied_without_invoice"], 1)
        self.assertEqual(checks["non_captured_with_applied"], 1)
        self.assertEqual(report["exception_count"], 4)

    def test_detects_overapplication_cross_merchant_refund_and_missing_bill_file(self):
        with closing(sqlite3.connect(self.db_path)) as db:
            db.execute("CREATE TABLE customers_customer (id TEXT PRIMARY KEY, merchant_id TEXT, name TEXT, email TEXT)")
            db.execute("INSERT INTO customers_customer VALUES ('c1', 'm2', 'Secret Name', 'secret@example.com')")
            db.execute(
                "CREATE TABLE invoices_invoice (id TEXT PRIMARY KEY, merchant_id TEXT, customer_id TEXT, "
                "subtotal TEXT, tax_amount TEXT, discount_amount TEXT, total_amount TEXT, status TEXT)"
            )
            db.execute("INSERT INTO invoices_invoice VALUES ('inv1', 'm1', 'c1', '0.00', '0.00', '0.00', '100.00', 'PAID')")
            db.execute(
                "CREATE TABLE payments_paymenttransaction "
                "(id TEXT PRIMARY KEY, amount TEXT, applied_amount TEXT, status TEXT, invoice_id TEXT, merchant_id TEXT)"
            )
            db.executemany(
                "INSERT INTO payments_paymenttransaction VALUES (?, ?, ?, ?, ?, ?)",
                [
                    ("p1", "120.00", "120.00", "SUCCESS", "inv1", "m1"),
                    ("p2", "50.00", "0.00", "SUCCESS", "inv1", "m2"),
                    ("p3", "60.00", "0.00", "SUCCESS", "inv1", "m1"),
                ],
            )
            db.execute(
                "CREATE TABLE payments_refund "
                "(id TEXT PRIMARY KEY, original_payment_id TEXT, amount TEXT, status TEXT, invoice_id TEXT, merchant_id TEXT)"
            )
            db.execute("INSERT INTO payments_refund VALUES ('r1', 'p3', '60.00', 'REFUNDED', 'inv1', 'm1')")
            db.execute(
                "CREATE TABLE reconciliation_reconciliationrecord "
                "(id TEXT PRIMARY KEY, merchant_id TEXT, invoice_id TEXT, payment_id TEXT)"
            )
            db.execute("INSERT INTO reconciliation_reconciliationrecord VALUES ('rec1', 'm2', 'inv1', 'p1')")
            db.execute("CREATE TABLE bills_handwrittenbill (id TEXT PRIMARY KEY, image TEXT)")
            db.executemany(
                "INSERT INTO bills_handwrittenbill VALUES (?, ?)",
                [("b1", "bill-1.png"), ("b2", "missing.png")],
            )
            db.commit()

        report = run_preflight(source=self.db_path, media_dir=self.media_dir)
        self.assertFalse(report["ready_for_constraint_rollout"])
        self.assertEqual(report["invoice_preflight"]["arithmetic_mismatch"], 1)
        self.assertEqual(report["invoice_preflight"]["aggregate_overapplied"], 1)
        self.assertEqual(report["cross_merchant_preflight"]["invoice_customer_mismatch"], 1)
        self.assertEqual(report["cross_merchant_preflight"]["payment_invoice_mismatch"], 1)
        self.assertEqual(report["cross_merchant_preflight"]["reconciliation_mismatch"], 1)
        self.assertEqual(report["payments_0007_preflight"]["full_refund_status_divergence"], 1)
        self.assertEqual(report["bill_image_preflight"]["verified_on_disk"], 1)
        self.assertEqual(report["bill_image_preflight"]["missing_on_disk_count"], 1)
        # Ensure zero PII leaks into serialized exceptions
        serialized = str(report["exceptions"])
        self.assertNotIn("Secret Name", serialized)
        self.assertNotIn("secret@example.com", serialized)


if __name__ == "__main__":
    unittest.main()
