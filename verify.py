import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from legacy_ingestor.domain import Document, Location, chunk_document

ROOT = Path(__file__).resolve().parent


class IngestorVerification(unittest.TestCase):
    def cli(self, database: Path, *args: str, status: int = 0):
        result = subprocess.run(
            [sys.executable, "-m", "legacy_ingestor", "--database", str(database), *args],
            capture_output=True, text=True, cwd=ROOT, timeout=20,
        )
        self.assertEqual(result.returncode, status, result.stderr)
        return json.loads(result.stdout) if status == 0 else result.stderr

    def test_chunk_overlap_and_stable_identity(self):
        text = " ".join(f"word{index}" for index in range(130))
        document = Document(Location("page", 2), text)
        chunks = chunk_document("receipt", document)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0].text.split()[-20:], chunks[1].text.split()[:20])
        self.assertEqual(chunks, chunk_document("receipt", document))

    def test_cli_ingestion_search_and_retries(self):
        with TemporaryDirectory(prefix="legacy-verify-") as path:
            database = Path(path) / "index.sqlite3"
            receipt = ("scan", "receipt", "fixtures/warehouse-receipt.pdf")
            shipments = (
                "cobol", "shipments", "fixtures/shipments.ebcdic",
                "--copybook", "fixtures/shipments.cpy", "--key", "SHIPMENT-ID",
            )
            self.assertEqual(self.cli(database, *receipt), {"chunks": 1, "issues": 1})
            self.assertEqual(self.cli(database, *shipments), {"chunks": 2, "issues": 2})
            self.assertEqual(self.cli(database, "issues", "receipt")[0]["location"]["value"], 2)

            scan_hit = self.cli(database, "search", "warehouse receipt", "--limit", "1")[0]["chunk"]
            self.assertEqual(scan_hit["source"], "receipt")
            self.assertEqual(scan_hit["location"], {"kind": "page", "value": 1})
            self.assertIn("received twelve cedar crates", scan_hit["text"].lower())

            matches = self.cli(database, "search", "Muñoz wool")
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0]["chunk"]["location"], {"kind": "byte_offset", "value": 140})
            self.assertIn("Muñoz Textiles", matches[0]["chunk"]["text"])
            issues = self.cli(database, "issues", "shipments")
            self.assertEqual([issue["location"]["value"] for issue in issues], [210, 280])

            self.assertEqual(self.cli(database, *receipt), {"chunks": 1, "issues": 1})
            self.assertEqual(self.cli(database, *shipments), {"chunks": 2, "issues": 2})
            self.assertEqual(self.cli(database, "search", "Muñoz wool"), matches)

            missing = (*shipments[:2], "fixtures/missing.ebcdic", *shipments[3:])
            self.cli(database, *missing, status=2)
            self.assertEqual(self.cli(database, "search", "Muñoz wool"), matches)
            self.assertEqual(self.cli(database, "issues", "shipments"), issues)


if __name__ == "__main__":
    unittest.main()
