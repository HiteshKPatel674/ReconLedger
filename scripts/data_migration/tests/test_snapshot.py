import hashlib
import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from scripts.data_migration.snapshot_sqlite import create_snapshot


class SQLiteSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.source_dir = self.root / "source"
        self.output_dir = self.root / "protected-backups"
        self.source_dir.mkdir()
        self.output_dir.mkdir()
        self.source = self.source_dir / "development source.sqlite3"
        with closing(sqlite3.connect(self.source)) as db:
            db.execute(
                'CREATE TABLE "merchant records" '
                '(id TEXT PRIMARY KEY, amount TEXT NOT NULL, payload TEXT, attachment BLOB)'
            )
            db.execute(
                'INSERT INTO "merchant records" VALUES (?, ?, ?, ?) ',
                ("row-a", "123.40", '{"ok":true}', b"sample-bytes"),
            )
            db.execute("CREATE TABLE relation (left_id TEXT, right_id TEXT, PRIMARY KEY(left_id, right_id))")
            db.execute("INSERT INTO relation VALUES ('row-a', 'row-b')")
            db.commit()
        self.source_hash = hashlib.sha256(self.source.read_bytes()).hexdigest()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_snapshot_is_read_only_consistent_and_has_row_manifest(self):
        snapshot, manifest_path = create_snapshot(
            source=self.source,
            output_dir=self.output_dir,
            acknowledge_sensitive_output=True,
        )

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(), self.source_hash)
        self.assertEqual(manifest["source"]["sha256"], self.source_hash)
        self.assertEqual(manifest["snapshot"]["integrity_check"], "ok")
        self.assertEqual(manifest["table_count"], 2)
        self.assertEqual(manifest["total_row_count"], 2)
        table = next(item for item in manifest["tables"] if item["name"] == "merchant records")
        self.assertEqual(table["primary_key_columns"], ["id"])
        self.assertEqual(table["row_count"], 1)
        self.assertEqual(table["rows"][0]["source_primary_key"][0]["value"], "row-a")
        with closing(sqlite3.connect(f"{snapshot.as_uri()}?mode=ro", uri=True)) as db:
            self.assertEqual(db.execute('SELECT amount FROM "merchant records"').fetchone()[0], "123.40")

    def test_refuses_unacknowledged_sensitive_output(self):
        with self.assertRaisesRegex(ValueError, "sensitive application data"):
            create_snapshot(source=self.source, output_dir=self.output_dir)
        self.assertEqual(list(self.output_dir.iterdir()), [])

    def test_refuses_output_inside_source_tree(self):
        nested_output = self.source_dir / "backup"
        nested_output.mkdir()
        with self.assertRaisesRegex(ValueError, "outside the SQLite source tree"):
            create_snapshot(
                source=self.source,
                output_dir=nested_output,
                acknowledge_sensitive_output=True,
            )
        self.assertEqual(list(nested_output.iterdir()), [])

    def test_refuses_to_overwrite_existing_snapshot_or_manifest(self):
        first_snapshot, first_manifest = create_snapshot(
            source=self.source,
            output_dir=self.output_dir,
            acknowledge_sensitive_output=True,
        )
        with self.assertRaises(FileExistsError):
            create_snapshot(
                source=self.source,
                output_dir=self.output_dir,
                acknowledge_sensitive_output=True,
            )
        self.assertTrue(first_snapshot.exists())
        self.assertTrue(first_manifest.exists())


if __name__ == "__main__":
    unittest.main()
