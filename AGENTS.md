# Unstructured Legacy Ingestor

Build a pipeline that converts scanned PDFs and mainframe records into searchable chunks with source provenance.

- Support OCR for page images and provide a connector interface for mainframe queries or batch exports. Keep copybook layout and source encoding explicit when parsing fixed-width records.
- Preserve source IDs, document pages or record offsets, and extraction errors. Use stable chunk IDs and idempotent upserts to make reruns safe.
- Use representative scanned and COBOL fixtures to verify text extraction, encoding, record parsing, deduplication, and retrieval. Surface unreadable records for review.

## Required architecture

Use hexagonal architecture (ports and adapters). Keep policy in the domain and coordinate use cases in the application. Keep external I/O in adapters. Dependencies point toward the domain.

Keep normalization, chunking, and provenance rules in the core. The ingestion use case coordinates source readers, OCR, embedding, and vector indexing through ports. Put batch parsing and connector-specific translation at the source boundary.

## Test data

Use pages from the March 14 and April 17, 1936 Federal Register for historical layout and OCR checks. Rasterize selected pages to exercise the image-only path and manually transcribe short passages for comparison. Use IBM's SAMPLE database for connector checks and a hand-authored COBOL copybook with seeded EBCDIC records, duplicates, and malformed rows for export parsing. [March issue](https://www.govinfo.gov/content/pkg/FR-1936-03-14/pdf/FR-1936-03-14.pdf), [April issue](https://www.govinfo.gov/content/pkg/FR-1936-04-17/pdf/FR-1936-04-17.pdf), [IBM Db2 SAMPLE database](https://www.ibm.com/docs/en/db2/12.1.0?topic=commands-db2sampl-create-sample-database)

## Repository demos

Use synthetic fixtures. Keep credentials and customer data out of version control. Record which checks ran and which integrations require a live environment.
