"""Read-only SQLite migration preflight and media SHA-256 inventory tool.

Never writes to the source SQLite database, never connects to PostgreSQL, and
emits aggregate counts plus redacted record IDs and violation codes only (no
customer names, emails, phones, credentials, or raw payloads).
"""

from __future__ import annotations

import argparse
from contextlib import closing
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any


ZERO = Decimal("0.00")


def _to_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _sqlite_ro_uri(path: Path) -> str:
    return f"{path.as_uri()}?mode=ro"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inventory_media(media_dir: Path) -> dict[str, Any]:
    """Compute a read-only SHA-256 inventory of files under media_dir."""
    media_dir = media_dir.expanduser().resolve(strict=True)
    if not media_dir.is_dir():
        raise ValueError("media_dir must be an existing directory.")
    entries = []
    total_bytes = 0
    for item in sorted(p for p in media_dir.rglob("*") if p.is_file()):
        size = item.stat().st_size
        total_bytes += size
        entries.append(
            {
                "relative_path": item.relative_to(media_dir).as_posix(),
                "size_bytes": size,
                "sha256": _sha256_file(item),
            }
        )
    return {
        "file_count": len(entries),
        "total_bytes": total_bytes,
        "files": entries,
    }


def _table_columns(db: sqlite3.Connection, table_name: str) -> set[str]:
    quoted = table_name.replace('"', '""')
    return {row[1] for row in db.execute(f'PRAGMA table_info("{quoted}")').fetchall()}


def run_preflight(*, source: Path, media_dir: Path | None = None) -> dict[str, Any]:
    """Inspect a SQLite database read-only and report migration readiness metrics."""
    source = source.expanduser().resolve(strict=True)
    if not source.is_file():
        raise ValueError("Source must be an existing SQLite file.")

    exceptions: list[dict[str, Any]] = []
    payment_checks: dict[str, int] | None = None
    invoice_checks: dict[str, int] | None = None
    cross_merchant_checks: dict[str, int] = {
        "invoice_customer_mismatch": 0,
        "payment_invoice_mismatch": 0,
        "reconciliation_mismatch": 0,
        "refund_payment_mismatch": 0,
        "refund_invoice_mismatch": 0,
    }
    bill_image_checks: dict[str, Any] | None = None

    with closing(sqlite3.connect(_sqlite_ro_uri(source), uri=True, timeout=30)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only = ON")
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        fk_violations = db.execute("PRAGMA foreign_key_check").fetchall()
        tables = [
            row[0]
            for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        table_set = set(tables)
        table_counts = {
            name: db.execute(f'SELECT COUNT(*) FROM "{name.replace(chr(34), chr(34)*2)}"').fetchone()[0]
            for name in tables
        }

        invoices_by_id: dict[str, dict[str, Any]] = {}
        if "invoices_invoice" in table_set:
            inv_cols = _table_columns(db, "invoices_invoice")
            has_math_cols = {"subtotal", "tax_amount", "discount_amount", "total_amount"} <= inv_cols
            has_merchant_col = "merchant_id" in inv_cols
            has_customer_col = "customer_id" in inv_cols
            customers_merchant: dict[str, Any] = {}
            if has_customer_col and "customers_customer" in table_set:
                cust_cols = _table_columns(db, "customers_customer")
                if "merchant_id" in cust_cols:
                    for c_row in db.execute("SELECT id, merchant_id FROM customers_customer"):
                        customers_merchant[c_row["id"]] = c_row["merchant_id"]

            invoice_checks = {
                "arithmetic_mismatch": 0,
                "negative_component": 0,
                "aggregate_overapplied": 0,
            }
            select_cols = ["id", "total_amount"]
            for opt in ("subtotal", "tax_amount", "discount_amount", "merchant_id", "customer_id", "status"):
                if opt in inv_cols:
                    select_cols.append(opt)
            for inv in db.execute(f'SELECT {", ".join(select_cols)} FROM invoices_invoice'):
                total = _to_decimal(inv["total_amount"])
                invoices_by_id[inv["id"]] = {
                    "total_amount": total,
                    "merchant_id": inv["merchant_id"] if has_merchant_col else None,
                    "customer_id": inv["customer_id"] if has_customer_col else None,
                    "applied_sum": ZERO,
                }
                if total is None or total < ZERO:
                    invoice_checks["negative_component"] += 1
                    exceptions.append({
                        "entity": "invoice",
                        "id": str(inv["id"]),
                        "codes": ["invoice_negative_or_invalid_total"],
                    })
                if has_math_cols:
                    sub = _to_decimal(inv["subtotal"])
                    tax = _to_decimal(inv["tax_amount"])
                    disc = _to_decimal(inv["discount_amount"])
                    if None in (sub, tax, disc, total) or sub < ZERO or tax < ZERO or disc < ZERO:
                        invoice_checks["negative_component"] += 1
                        exceptions.append({
                            "entity": "invoice",
                            "id": str(inv["id"]),
                            "codes": ["invoice_invalid_component"],
                        })
                    elif sub + tax - disc != total:
                        invoice_checks["arithmetic_mismatch"] += 1
                        exceptions.append({
                            "entity": "invoice",
                            "id": str(inv["id"]),
                            "codes": ["invoice_arithmetic_mismatch"],
                            "stored_total": str(total),
                            "computed_total": str(sub + tax - disc),
                        })
                if has_merchant_col and has_customer_col and inv["customer_id"] in customers_merchant:
                    if customers_merchant[inv["customer_id"]] != inv["merchant_id"]:
                        cross_merchant_checks["invoice_customer_mismatch"] += 1
                        exceptions.append({
                            "entity": "invoice",
                            "id": str(inv["id"]),
                            "codes": ["cross_merchant_invoice_customer"],
                        })

        payments_by_id: dict[str, dict[str, Any]] = {}
        if "payments_paymenttransaction" in table_set:
            pay_cols = _table_columns(db, "payments_paymenttransaction")
            has_pay_merchant = "merchant_id" in pay_cols
            payment_checks = {
                "non_positive_amount": 0,
                "applied_out_of_bounds": 0,
                "applied_without_invoice": 0,
                "non_captured_with_applied": 0,
                "full_refund_status_divergence": 0,
            }
            p_select = ["id", "amount", "applied_amount", "status", "invoice_id"]
            if has_pay_merchant:
                p_select.append("merchant_id")
            for p_row in db.execute(f'SELECT {", ".join(p_select)} FROM payments_paymenttransaction'):
                amount = _to_decimal(p_row["amount"])
                applied = _to_decimal(p_row["applied_amount"])
                codes: list[str] = []
                if amount is None or amount <= ZERO:
                    payment_checks["non_positive_amount"] += 1
                    codes.append("non_positive_amount")
                if applied is None or amount is None or applied < ZERO or applied > amount:
                    payment_checks["applied_out_of_bounds"] += 1
                    codes.append("applied_out_of_bounds")
                if applied is not None and applied > ZERO and p_row["invoice_id"] is None:
                    payment_checks["applied_without_invoice"] += 1
                    codes.append("applied_requires_invoice")
                if applied is not None and applied > ZERO and p_row["status"] not in ("SUCCESS", "REFUNDED"):
                    payment_checks["non_captured_with_applied"] += 1
                    codes.append("non_success_unapplied")

                p_merchant = p_row["merchant_id"] if has_pay_merchant else None
                payments_by_id[p_row["id"]] = {
                    "amount": amount,
                    "applied_amount": applied,
                    "status": p_row["status"],
                    "invoice_id": p_row["invoice_id"],
                    "merchant_id": p_merchant,
                }
                if p_row["invoice_id"] in invoices_by_id:
                    inv_meta = invoices_by_id[p_row["invoice_id"]]
                    if has_pay_merchant and inv_meta["merchant_id"] is not None and p_merchant != inv_meta["merchant_id"]:
                        cross_merchant_checks["payment_invoice_mismatch"] += 1
                        codes.append("cross_merchant_payment_invoice")
                    if p_row["status"] in ("SUCCESS", "REFUNDED") and applied is not None and applied > ZERO:
                        inv_meta["applied_sum"] += applied
                if codes:
                    exceptions.append({
                        "entity": "payment",
                        "id": str(p_row["id"]),
                        "status": p_row["status"],
                        "amount": str(amount) if amount is not None else None,
                        "applied_amount": str(applied) if applied is not None else None,
                        "codes": codes,
                    })

            if invoice_checks is not None:
                for inv_id, inv_meta in invoices_by_id.items():
                    if inv_meta["total_amount"] is not None and inv_meta["applied_sum"] > inv_meta["total_amount"]:
                        invoice_checks["aggregate_overapplied"] += 1
                        exceptions.append({
                            "entity": "invoice",
                            "id": str(inv_id),
                            "codes": ["invoice_aggregate_overapplied"],
                            "invoice_total": str(inv_meta["total_amount"]),
                            "linked_applied_sum": str(inv_meta["applied_sum"]),
                            "excess": str(inv_meta["applied_sum"] - inv_meta["total_amount"]),
                        })

        if "payments_refund" in table_set and payment_checks is not None:
            ref_cols = _table_columns(db, "payments_refund")
            r_select = [c for c in ("id", "original_payment_id", "amount", "status", "invoice_id", "merchant_id") if c in ref_cols]
            for r_row in db.execute(f'SELECT {", ".join(r_select)} FROM payments_refund'):
                r_codes: list[str] = []
                p_meta = payments_by_id.get(r_row["original_payment_id"])
                r_amount = _to_decimal(r_row["amount"])
                if p_meta:
                    if "merchant_id" in ref_cols and p_meta["merchant_id"] is not None and r_row["merchant_id"] != p_meta["merchant_id"]:
                        cross_merchant_checks["refund_payment_mismatch"] += 1
                        r_codes.append("cross_merchant_refund_payment")
                    if "invoice_id" in ref_cols and r_row["invoice_id"] != p_meta["invoice_id"]:
                        cross_merchant_checks["refund_invoice_mismatch"] += 1
                        r_codes.append("refund_invoice_mismatch")
                    if (
                        r_row["status"] == "REFUNDED"
                        and p_meta["status"] != "REFUNDED"
                        and r_amount is not None
                        and p_meta["amount"] is not None
                        and r_amount >= p_meta["amount"]
                    ):
                        payment_checks["full_refund_status_divergence"] += 1
                        r_codes.append("full_refund_payment_status_divergence")
                if r_codes:
                    exceptions.append({
                        "entity": "refund",
                        "id": str(r_row["id"]),
                        "payment_id": str(r_row["original_payment_id"]),
                        "codes": r_codes,
                    })

        if "reconciliation_reconciliationrecord" in table_set:
            rec_cols = _table_columns(db, "reconciliation_reconciliationrecord")
            if {"id", "merchant_id", "invoice_id", "payment_id"} <= rec_cols:
                for rec_row in db.execute(
                    "SELECT id, merchant_id, invoice_id, payment_id FROM reconciliation_reconciliationrecord"
                ):
                    bad_rec = False
                    if rec_row["invoice_id"] in invoices_by_id:
                        inv_m = invoices_by_id[rec_row["invoice_id"]]["merchant_id"]
                        if inv_m is not None and rec_row["merchant_id"] != inv_m:
                            bad_rec = True
                    if rec_row["payment_id"] in payments_by_id:
                        pay_m = payments_by_id[rec_row["payment_id"]]["merchant_id"]
                        if pay_m is not None and rec_row["merchant_id"] != pay_m:
                            bad_rec = True
                    if bad_rec:
                        cross_merchant_checks["reconciliation_mismatch"] += 1
                        exceptions.append({
                            "entity": "reconciliation_record",
                            "id": str(rec_row["id"]),
                            "codes": ["cross_merchant_reconciliation_record"],
                        })

        if "bills_handwrittenbill" in table_set:
            bill_cols = _table_columns(db, "bills_handwrittenbill")
            if {"id", "image"} <= bill_cols:
                bill_rows = db.execute("SELECT id, image FROM bills_handwrittenbill").fetchall()
                missing_files: list[str] = []
                verified_files = 0
                resolved_media = media_dir.expanduser().resolve() if media_dir is not None else None
                for b_row in bill_rows:
                    img = b_row["image"] or ""
                    if not img:
                        continue
                    if resolved_media is not None:
                        candidate = (resolved_media / img).resolve()
                        if resolved_media in candidate.parents and candidate.is_file():
                            verified_files += 1
                        else:
                            missing_files.append(str(b_row["id"]))
                            exceptions.append({
                                "entity": "bill",
                                "id": str(b_row["id"]),
                                "codes": ["missing_bill_image_file"],
                            })
                bill_image_checks = {
                    "bill_count": len(bill_rows),
                    "verified_on_disk": verified_files if resolved_media is not None else None,
                    "missing_on_disk_count": len(missing_files) if resolved_media is not None else None,
                }

    payment_ok = payment_checks is None or all(v == 0 for v in payment_checks.values())
    invoice_ok = invoice_checks is None or all(v == 0 for v in invoice_checks.values())
    cross_ok = all(v == 0 for v in cross_merchant_checks.values())
    bills_ok = bill_image_checks is None or (bill_image_checks["missing_on_disk_count"] in (None, 0))

    report: dict[str, Any] = {
        "format_version": 2,
        "integrity_check": integrity,
        "foreign_key_violation_count": len(fk_violations),
        "table_count": len(tables),
        "total_row_count": sum(table_counts.values()),
        "table_counts": table_counts,
        "payments_0007_preflight": payment_checks,
        "invoice_preflight": invoice_checks,
        "cross_merchant_preflight": cross_merchant_checks,
        "bill_image_preflight": bill_image_checks,
        "exception_count": len(exceptions),
        "exceptions": exceptions,
        "ready_for_constraint_rollout": (
            integrity == "ok"
            and len(fk_violations) == 0
            and payment_ok
            and invoice_ok
            and cross_ok
            and bills_ok
        ),
    }
    if media_dir is not None:
        report["media_inventory"] = inventory_media(media_dir)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path, help="Path to SQLite database snapshot")
    parser.add_argument("--media-dir", type=Path, default=None, help="Optional media directory to inventory")
    parser.add_argument("--output-json", type=Path, default=None, help="Optional output path for redacted JSON report")
    args = parser.parse_args(argv)
    report = run_preflight(source=args.source, media_dir=args.media_dir)
    serialized = json.dumps(report, indent=2, sort_keys=True)
    if args.output_json is not None:
        args.output_json.write_text(serialized + "\n", encoding="utf-8")
    print(serialized)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
