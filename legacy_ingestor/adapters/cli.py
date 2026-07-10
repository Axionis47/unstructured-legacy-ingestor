import argparse
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import sqlite3
import sys

from ..application import LegacyIngestor
from .mainframe import CobolExport, Db2Sample
from .scan import ScanReader


def positive_integer(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Ingest and search legacy documents with source provenance")
    parser.add_argument("--database", type=Path, default=Path("data/legacy.sqlite3"))
    commands = parser.add_subparsers(dest="command", required=True)

    scan = commands.add_parser("scan", help="OCR a PDF or page image")
    scan.add_argument("source")
    scan.add_argument("input", type=Path)
    scan.add_argument("--language", default="eng")

    cobol = commands.add_parser("cobol", help="read a fixed-width COBOL export")
    cobol.add_argument("source")
    cobol.add_argument("input", type=Path)
    cobol.add_argument("--copybook", type=Path, required=True)
    cobol.add_argument("--encoding", default="cp037")
    cobol.add_argument("--key", required=True, help="unique copybook field for deduplication")

    db2 = commands.add_parser("db2", help="query a Db2 SAMPLE EMPLOYEE table")
    db2.add_argument("source")

    search = commands.add_parser("search", help="rank chunks by cosine similarity")
    search.add_argument("query")
    search.add_argument("--limit", type=positive_integer, default=5)

    issues = commands.add_parser("issues", help="list extraction issues instead of silently dropping them")
    issues.add_argument("source")
    return parser


@dataclass
class CommandLine:
    app: LegacyIngestor

    def run(self, args: argparse.Namespace) -> int:
        try:
            result = self.execute(args)
        except (ValueError, OSError, LookupError, sqlite3.Error) as error:
            print(f"legacy_ingestor: {error}", file=sys.stderr)
            return 2
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    def execute(self, args: argparse.Namespace) -> dict | list[dict]:
        match args.command:
            case "scan":
                reader = ScanReader(args.input, args.language)
            case "cobol":
                reader = CobolExport(args.input, args.copybook, args.encoding, args.key)
            case "db2":
                connection_string = os.environ.get("FDE_INGESTOR_DB2_DSN")
                if not connection_string:
                    raise ValueError("set FDE_INGESTOR_DB2_DSN to the Db2 connection string")
                reader = Db2Sample(connection_string)
            case "search":
                return [asdict(hit) for hit in self.app.search(args.query, args.limit)]
            case "issues":
                return [asdict(issue) for issue in self.app.issues(args.source)]
            case _:
                raise ValueError("unknown command")
        if not args.source.strip():
            raise ValueError("source ID must be nonempty")
        return asdict(self.app.ingest(args.source, reader))
