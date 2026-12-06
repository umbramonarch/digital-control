---
name: datasheet-reader
description: Token-efficient, 100% offline querying of vendor PDFs and ingested datasheet packages using powersim CLI, MCP tools, and local pcb scan.
---

# Offline Datasheet Reader

Never paste entire raw vendor PDFs or giant raw page dumps into chat context. Query structured local datasheet packages under `datasheets/<part>/` or ingest a local PDF first.

## Offline Query Commands (Prefer Lowest Token Cost First)
1. **List available datasheets**: `.\psim datasheet list --json` (or `psim_datasheet_list`)
2. **Inspect package summary & section map**: `.\psim datasheet info <part> --json`
3. **Query pinout by name, domain, or I/O type**: `.\psim datasheet pins <part> --query <term> --json`
4. **Query Electrical Characteristics**: `.\psim datasheet specs <part> --query <term> --symbol <sym> --json`
5. **Query design equations & worked examples**: `.\psim datasheet equations <part> --query <term> --json`
6. **Keyword search across sections, tables, modes, pins, specs**: `.\psim datasheet search <part> "<query>" --json`
7. **One-shot local PDF scan via Diode `pcb` CLI (when installed locally)**: `pcb scan <path/to/local.pdf>`

## When Only a Raw PDF Exists
Run `.\psim datasheet ingest <pdf_path> <part_id> --manufacturer "<Mfr>" --revision "<Rev>"` first (see `datasheet-ingest` skill) so PyMuPDF + `pdfplumber` index every page and extract structured tables locally, then query `structured/` and `raw/pages.jsonl` selectively by page number.
