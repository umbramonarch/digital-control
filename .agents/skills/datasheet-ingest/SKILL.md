---
name: datasheet-ingest
description: Ingest local vendor PDF datasheets offline via 2-layer PyMuPDF/pdfplumber + optional pcb scan into verified schema-compliant datasheets/<part>/ packages.
---

# Offline 2-Layer Datasheet Ingestion

Convert raw vendor PDFs into compact, structured, SHA-256-verified packages under `datasheets/<part>/` so downstream calculations and modeling never ingest megabytes of raw PDF noise.

## Ingestion Procedure
1. **Run Automated 2-Layer Extraction**:
   ```powershell
   .\psim datasheet ingest <path/to/vendor.pdf> <part_id> --manufacturer "<Vendor>" --revision "<Rev>" --part-number "<MPN>" --json
   ```
   - Layer 1 (`pymupdf` / `fitz`): Extracts every page into `raw/pages.jsonl` (strictly 1 line per page).
   - Layer 2 (`pdfplumber`): Extracts structured tables into `structured/tables.json`.
   - When Diode `pcb` CLI is available locally, also invokes `pcb scan` to capture markdown section notes into `sections/pcb_scan_extract.md`.
2. **Refine Structured Domain JSON (When Promoting to Calculator / Parity)**:
   - Populate `structured/pins.json` (`pin_number`, `name`, `io_type`, `description`, `domain`, `role`, `page`).
   - Populate `structured/electrical_specs.json` (keyed by category with `parameter`, `symbol`, `min`, `typ`, `max`, `unit`, `test_conditions`).
   - Populate `structured/equations.json` (TI/vendor design equations with `id`, `name`, `latex`, `python_expr`, `variables`).
   - Populate `structured/functional_modes.json` and `section_map` in `manifest.json`.
3. **Validate Integrity**:
   - `.\psim datasheet validate <part_id>` — verifies SHA-256 hash against `raw/<part_id>.pdf`, exact `pages.jsonl` line count, schema compliance, and path confinement.
   - `.\psim check` — confirms monorepo-wide datasheet integrity passes (`0` errors).
