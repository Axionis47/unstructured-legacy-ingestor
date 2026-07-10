# Unstructured Legacy Ingestor

An operations or data migration team can load scanned documents and mainframe records into a searchable local index. Each match identifies its source and page, byte offset, or database row key so a reviewer can inspect the original material.

## Why it matters now

Records teams often need to search historical material before moving it into modern workflows. Missing text layers and application-specific record layouts make that material hard to discover. Acentra Health's document-processing deployment describes the manual searching and data entry it needed to replace. This demo shows how an OCR match or mainframe record can point a reviewer back to the underlying evidence. [Acentra Health case study](https://aws.amazon.com/blogs/publicsector/acentra-health-processes-35m-medicare-documents-50-faster-with-idp-on-aws/)

## Run locally

Use Python 3.10 or later. The scanned-document path needs Poppler, Tesseract, and the Tesseract English language data. On macOS with Homebrew, install them with `brew install poppler tesseract`. The included fixtures need no network service or Python packages.

```sh
python3 -m legacy_ingestor scan receipt fixtures/warehouse-receipt.pdf
python3 -m legacy_ingestor cobol shipments fixtures/shipments.ebcdic \
  --copybook fixtures/shipments.cpy --key SHIPMENT-ID
python3 -m legacy_ingestor search 'warehouse receipt' --limit 1
python3 -m legacy_ingestor search 'Muñoz wool' --limit 1
python3 -m legacy_ingestor issues shipments
python3 verify.py
```

The receipt yields one chunk from page 1 and one issue for its blank second page. The export yields two chunks and two issues. The `Muñoz wool` search returns the decoded `F00002` shipment at byte offset `140`. Review output points to malformed numeric data at offset `210` and a truncated record at offset `280`. The exported duplicate produces only one indexed shipment.

By default, data stays in `data/legacy.sqlite3`. Put `--database /path/to/index.sqlite3` before a subcommand to choose a different index. Reuse a source ID when refreshing the same source and choose a distinct ID for each separate document or export.

## Follow the code

1. [`__main__.py`](legacy_ingestor/__main__.py) assembles the application and its adapters. [`CommandLine.execute`](legacy_ingestor/adapters/cli.py) chooses a reader for the command.
2. [`ScanReader.read`](legacy_ingestor/adapters/scan.py) rasterizes each PDF page with Poppler and sends its pixels to Tesseract. [`CobolExport.read`](legacy_ingestor/adapters/mainframe.py) parses the copybook, decodes the fixed-width records, and attaches byte offsets.
3. [`LegacyIngestor.ingest`](legacy_ingestor/application.py) sends extracted text to [`chunk_document`](legacy_ingestor/domain.py), which normalizes spaces and emits overlapping, 120-word chunks with stable IDs.
4. [`SqliteVectorIndex.replace_source`](legacy_ingestor/adapters/index.py) writes chunks, normalized term vectors, and extraction issues in a single transaction. Search ranks stored vectors by cosine similarity. It matches words and does an exact scan of the local index.

A rerun replaces a source snapshot inside a transaction. A run-level failure rolls back that replacement. Known unreadable pages and malformed records are captured as review issues, while successfully extracted material remains searchable.

## Engineering decisions

Retain the source page or record offset on each indexed chunk. This lets a reviewer verify the result against its source. Replace one source in a transaction so a failed rerun preserves the previous index contents. The verifier exercises retrieval and rollback.

## Adjacent use cases

An insurer could search historical claim files. Reuse text extraction and source references. Add readers for the insurer's forms and record layouts.

## Sources and verification

The bundled image-only receipt and EBCDIC shipment export are synthetic. The CLI verifier exercises actual Tesseract OCR, Unicode decoding, deduplication, chunk overlap, provenance, reruns, and rollback on a missing source file. The COBOL adapter handles a single level 01 record with fixed-width level 05 `PIC X(n)` or unsigned `PIC 9(n)` display fields. Packed decimals and nested groups require a copybook adapter that supports those layouts.

The [March 14](https://www.govinfo.gov/content/pkg/FR-1936-03-14/pdf/FR-1936-03-14.pdf) and [April 17](https://www.govinfo.gov/content/pkg/FR-1936-04-17/pdf/FR-1936-04-17.pdf) 1936 Federal Register issues are public samples for checking historical OCR. Download them separately and pass the files to `scan`. The OCR adapter renders PDF pages to images, including pages that already have a searchable text layer. A local check on rasterized page 1 of each issue produced 17 chunks total and recovered the passages about the Cape Romain bird refuge and the National Bituminous Coal Commission within the first five search hits.

For a live [Db2 SAMPLE](https://www.ibm.com/docs/en/db2/12.1.x?topic=commands-db2sampl-create-sample-database) check, install IBM's [`ibm_db` Python driver](https://www.ibm.com/docs/en/db2-warehouse?topic=db-connecting-database-server), set `FDE_INGESTOR_DB2_DSN` outside the repository, and run `python3 -m legacy_ingestor db2 sample-employees`. The demo query reads the `EMPLOYEE` table with a read-only account. Live Db2 connectivity requires a server and was not verified locally.

## Project record

The local implementation was first verified on November 25, 2026. The initial commit uses July 10, 2026 as a retrospective portfolio date.
