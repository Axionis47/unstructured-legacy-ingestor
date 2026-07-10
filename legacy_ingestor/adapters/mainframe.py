import codecs
from collections.abc import Iterator
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re

from ..domain import Document, ExtractionIssue, Location

RECORD = re.compile(r"01\s+[A-Z][A-Z0-9-]*\.", re.IGNORECASE)
FIELD = re.compile(r"05\s+([A-Z][A-Z0-9-]*)\s+PIC\s+([X9])\(([1-9][0-9]*)\)\.", re.IGNORECASE)


@dataclass(frozen=True)
class Field:
    name: str
    width: int
    numeric: bool


def read_copybook(path: Path) -> list[Field]:
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
    lines = [line for line in lines if line and not line.startswith(("*", "*>"))]
    if not lines or not RECORD.fullmatch(lines[0]):
        raise ValueError("copybook must start with a single level 01 record")
    fields = []
    for line in lines[1:]:
        match = FIELD.fullmatch(line)
        if match is None:
            raise ValueError("copybook supports level 05 PIC X(n) and unsigned PIC 9(n) display fields")
        name, picture, width = match.groups()
        fields.append(Field(name.upper(), int(width), picture == "9"))
    if not fields or len({field.name for field in fields}) != len(fields):
        raise ValueError("copybook needs at least one field and unique field names")
    return fields


def decode_record(record: bytes, fields: list[Field], encoding: str) -> dict[str, str]:
    values = {}
    offset = 0
    for field in fields:
        piece = record[offset:offset + field.width].decode(encoding)
        if len(piece) != field.width or not piece.isprintable():
            raise ValueError(f"invalid display data in {field.name}")
        if field.numeric and not (piece.isascii() and piece.isdigit()):
            raise ValueError(f"expected digits in {field.name}")
        values[field.name] = piece.strip()
        offset += field.width
    return values


@dataclass(frozen=True)
class CobolExport:
    path: Path
    copybook: Path
    encoding: str
    key: str

    def read(self) -> Iterator[Document | ExtractionIssue]:
        fields = read_copybook(self.copybook)
        key = self.key.upper()
        if key not in {field.name for field in fields}:
            raise ValueError("key field is missing from the copybook")
        if codecs.lookup(self.encoding).name not in {"cp037", "cp500", "cp1140", "ascii", "iso8859-1"}:
            raise ValueError("expected a supported single-byte display encoding")
        width = sum(field.width for field in fields)
        seen = {}
        with self.path.open("rb") as stream:
            while record := stream.read(width):
                location = Location("byte_offset", stream.tell() - len(record))
                if len(record) != width:
                    yield ExtractionIssue(location, "incomplete fixed-width record")
                    continue
                try:
                    values = decode_record(record, fields, self.encoding)
                    record_key = values[key]
                    if not record_key:
                        raise ValueError(f"empty {key}")
                except ValueError as error:
                    yield ExtractionIssue(location, str(error))
                    continue
                fingerprint = sha256(record).digest()
                previous = seen.get(record_key)
                if previous is not None:
                    if previous != fingerprint:
                        yield ExtractionIssue(location, f"conflicting record for {key}")
                    continue
                seen[record_key] = fingerprint
                text = " | ".join(f"{name.lower().replace('-', ' ')}: {value}" for name, value in values.items())
                yield Document(location, text)


@dataclass(frozen=True)
class Db2Sample:
    connection_string: str

    def read(self) -> Iterator[Document | ExtractionIssue]:
        try:
            import ibm_db
        except ImportError as error:
            raise ValueError("Db2 requires the optional ibm_db driver") from error

        connection = None
        try:
            connection = ibm_db.connect(self.connection_string, "", "")
            if not connection:
                raise ValueError("could not connect to Db2")
            query = (
                "SELECT EMPNO, FIRSTNME, LASTNAME, JOB, WORKDEPT "
                "FROM EMPLOYEE ORDER BY EMPNO"
            )
            statement = ibm_db.exec_immediate(connection, query)
            if not statement:
                raise ValueError("could not query the Db2 SAMPLE EMPLOYEE table")
            while row := ibm_db.fetch_assoc(statement):
                employee = str(row["EMPNO"]).strip()
                text = (
                    f"Employee {employee} | {row['FIRSTNME']} {row['LASTNAME']} "
                    f"| job {row['JOB']} | department {row['WORKDEPT']}"
                )
                yield Document(Location("row_key", employee), text)
        except Exception:
            # Driver errors may embed connection data.
            raise ValueError("could not read the Db2 SAMPLE EMPLOYEE table") from None
        finally:
            if connection:
                ibm_db.close(connection)
