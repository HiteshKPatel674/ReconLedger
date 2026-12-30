"""Create a consistent, read-only SQLite snapshot and integrity manifest.

This tool never writes to the source database and never connects to PostgreSQL.
The output contains financial/customer data and must be stored in a protected
directory outside the source tree. It deliberately does not import data.
"""

from __future__ import annotations

import argparse
import base64
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from typing import Any


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source_file:
        for chunk in iter(lambda: source_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sqlite_uri(path: Path) -> str:
    return f"{path.as_uri()}?mode=ro"


def _quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _tag_value(value: Any) -> dict[str, Any]:
    if value is None:
        return {"type": "null", "value": None}
    if isinstance(value, bytes):
        return {"type": "bytes", "value_base64": base64.b64encode(value).decode("ascii")}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "real", "value_hex": value.hex()}
    if isinstance(value, str):
        return {"type": "text", "value": value}
    raise TypeError(f"Unsupported SQLite value type: {type(value).__name__}")


def _canonical_json(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _read_table_manifest(connection: sqlite3.Connection, table_name: str, schema_sql: str) -> dict[str, Any]:
    quoted_table = _quote_identifier(table_name)
    column_info = connection.execute(f"PRAGMA table_info({quoted_table})").fetchall()
    column_names = [row[1] for row in column_info]
    primary_key_columns = [
        row[1] for row in sorted((row for row in column_info if row[5]), key=lambda row: row[5])
    ]
    primary_key_indexes = [column_names.index(name) for name in primary_key_columns]

    foreign_keys = [
        {
            "table": row[2],
            "from": row[3],
            "to": row[4],
            "on_update": row[5],
            "on_delete": row[6],
        }
        for row in connection.execute(f"PRAGMA foreign_key_list({quoted_table})").fetchall()
    ]

    rows = []
    for row in connection.execute(f"SELECT * FROM {quoted_table}"):
        tagged_values = [_tag_value(value) for value in row]
        row_hash = hashlib.sha256(_canonical_json({"columns": column_names, "values": tagged_values})).hexdigest()
        source_key = [tagged_values[index] for index in primary_key_indexes] if primary_key_indexes else None
        rows.append({"source_primary_key": source_key, "row_sha256": row_hash})

    # A sorted digest is stable if SQLite returns rows in a different physical order.
    rows.sort(key=lambda item: (json.dumps(item["source_primary_key"], sort_keys=True), item["row_sha256"]))
    table_digest = hashlib.sha256("\n".join(item["row_sha256"] for item in rows).encode("ascii")).hexdigest()
    return {
        "name": table_name,
        "schema_sha256": hashlib.sha256((schema_sql or "").encode("utf-8")).hexdigest(),
        "columns": column_names,
        "primary_key_columns": primary_key_columns,
        "foreign_keys": foreign_keys,
        "row_count": len(rows),
        "table_rows_sha256": table_digest,
        "rows": rows,
    }


def _link_new_file(source: Path, destination: Path) -> None:
    """Atomically publish a file without replacing an existing destination."""
    # os.rename is atomic on a single filesystem. On Windows it also refuses
    # to replace an existing path, which preserves the no-overwrite guarantee.
    # The destination is in the same output directory as the temporary file.
    os.rename(source, destination)


def create_snapshot(
    *,
    source: Path,
    output_dir: Path,
    acknowledge_sensitive_output: bool = False,
) -> tuple[Path, Path]:
    source = source.expanduser().resolve(strict=True)
    output_dir = output_dir.expanduser().resolve(strict=True)

    if not source.is_file():
        raise ValueError("Source must be a SQLite database file.")
    if not output_dir.is_dir():
        raise ValueError("Output directory must already exist.")
    if not acknowledge_sensitive_output:
        raise ValueError(
            "Snapshot contains sensitive application data; pass the explicit "
            "acknowledgement flag after securing the output directory."
        )
    if output_dir == source.parent or source.parent in output_dir.parents:
        raise ValueError("Output directory must be outside the SQLite source tree.")

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base_name = f"{source.stem}-snapshot-{timestamp}"
    snapshot_path = output_dir / f"{base_name}.sqlite3"
    manifest_path = output_dir / f"{base_name}.manifest.json"
    if snapshot_path.exists() or manifest_path.exists():
        raise FileExistsError("Snapshot or manifest already exists; refusing to overwrite it.")

    source_sha256_before = _sha256_file(source)
    fd, temp_name = tempfile.mkstemp(prefix=f".{base_name}-", suffix=".partial", dir=output_dir)
    os.close(fd)
    temp_snapshot = Path(temp_name)
    snapshot_published = False
    manifest_published = False

    try:
        with closing(sqlite3.connect(_sqlite_uri(source), uri=True, timeout=30)) as source_db:
            source_db.execute("PRAGMA query_only = ON")
            source_db.execute("PRAGMA busy_timeout = 30000")
            data_version_before = source_db.execute("PRAGMA data_version").fetchone()[0]

            with closing(sqlite3.connect(temp_snapshot)) as destination_db:
                source_db.backup(destination_db, pages=256, sleep=0.1)
                destination_db.commit()

            data_version_after = source_db.execute("PRAGMA data_version").fetchone()[0]
            source_sha256_after = _sha256_file(source)
            if data_version_after != data_version_before or source_sha256_after != source_sha256_before:
                raise RuntimeError("SQLite source changed during snapshot; discard and retry while writers are paused.")

        with closing(sqlite3.connect(_sqlite_uri(temp_snapshot), uri=True, timeout=30)) as snapshot_db:
            snapshot_db.execute("PRAGMA query_only = ON")
            integrity = snapshot_db.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise RuntimeError(f"Snapshot integrity check failed: {integrity}")

            table_rows = snapshot_db.execute(
                "SELECT name, sql FROM sqlite_master "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            table_manifests = [
                _read_table_manifest(snapshot_db, name, schema_sql or "")
                for name, schema_sql in table_rows
            ]
            foreign_key_violations = snapshot_db.execute("PRAGMA foreign_key_check").fetchall()
        snapshot_sha256 = _sha256_file(temp_snapshot)
        manifest = {
            "format_version": 1,
            "snapshot_created_at": datetime.now(timezone.utc).isoformat(),
            "source": {
                "path": str(source),
                "sqlite_version": sqlite3.sqlite_version,
                "sha256": source_sha256_before,
                "data_version_before": data_version_before,
                "data_version_after": data_version_after,
            },
            "snapshot": {
                "filename": snapshot_path.name,
                "sha256": snapshot_sha256,
                "integrity_check": integrity,
            },
            "table_count": len(table_manifests),
            "total_row_count": sum(table["row_count"] for table in table_manifests),
            "foreign_key_violation_count": len(foreign_key_violations),
            "tables": table_manifests,
        }

        _link_new_file(temp_snapshot, snapshot_path)
        snapshot_published = True

        fd, temp_manifest_name = tempfile.mkstemp(prefix=f".{base_name}-", suffix=".manifest.partial", dir=output_dir)
        temp_manifest = Path(temp_manifest_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as manifest_file:
                json.dump(manifest, manifest_file, ensure_ascii=False, indent=2, sort_keys=True)
                manifest_file.write("\n")
                manifest_file.flush()
                os.fsync(manifest_file.fileno())
            _link_new_file(temp_manifest, manifest_path)
            manifest_published = True
        finally:
            if temp_manifest.exists():
                temp_manifest.unlink()

        return snapshot_path, manifest_path
    except Exception:
        if temp_snapshot.exists():
            temp_snapshot.unlink()
        if manifest_published and manifest_path.exists():
            manifest_path.unlink()
        if snapshot_published and snapshot_path.exists():
            snapshot_path.unlink()
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path, help="SQLite source database path")
    parser.add_argument("--output-dir", required=True, type=Path, help="Existing protected directory outside the source tree")
    parser.add_argument(
        "--acknowledge-sensitive-output",
        action="store_true",
        help="Confirm that the output directory is access-controlled for sensitive financial data.",
    )
    args = parser.parse_args(argv)

    try:
        snapshot, manifest = create_snapshot(
            source=args.source,
            output_dir=args.output_dir,
            acknowledge_sensitive_output=args.acknowledge_sensitive_output,
        )
    except Exception as exc:
        parser.error(str(exc))

    print(f"Snapshot created: {snapshot}")
    print(f"Integrity manifest created: {manifest}")
    print("No rows were imported or changed in the source database.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
