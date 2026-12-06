from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pymupdf
import pdfplumber

from powersim.datasheets.loader import _sha256_file, validate_datasheet_dir


def _sanitize_part_id(part_id: str) -> str:
    cleaned = part_id.strip()
    if not cleaned or "/" in cleaned or "\\" in cleaned or ".." in cleaned:
        raise ValueError("part_id must be a single clean folder name")
    return cleaned


def _find_pcb_executable() -> str | None:
    found = shutil.which("pcb")
    if found:
        return found
    candidate = Path.home() / ".pcb" / "bin" / "pcb.exe"
    if candidate.is_file():
        return str(candidate)
    return None


def _run_pcb_scan(pdf_path: Path) -> str | None:
    exe = _find_pcb_executable()
    if not exe:
        return None
    try:
        proc = subprocess.run(
            [exe, "scan", str(pdf_path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode == 0 and proc.stdout and proc.stdout.strip():
        return proc.stdout
    return None


def _clean_cell(val: Any) -> str:
    if val is None:
        return ""
    return " ".join(str(val).split())


def _extract_pages_pymupdf(pdf_path: Path) -> tuple[int, list[dict[str, Any]]]:
    pages: list[dict[str, Any]] = []
    with pymupdf.open(str(pdf_path)) as doc:
        page_count = len(doc)
        if page_count <= 0:
            raise ValueError("PDF has zero pages: " + str(pdf_path))
        for idx, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            pages.append(
                {
                    "page": idx,
                    "text": text,
                    "char_count": len(text),
                }
            )
    return page_count, pages


def _extract_tables_pdfplumber(pdf_path: Path, max_tables: int = 200) -> list[dict[str, Any]]:
    extracted: list[dict[str, Any]] = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page_no, page in enumerate(pdf.pages, start=1):
            if len(extracted) >= max_tables:
                break
            raw_tables = page.extract_tables() or []
            for t_idx, tbl in enumerate(raw_tables, start=1):
                if len(extracted) >= max_tables:
                    break
                if not tbl or len(tbl) < 2:
                    continue
                first_row = tbl[0] or []
                if len(first_row) < 2:
                    continue
                columns = [
                    _clean_cell(col) or f"col_{c_idx + 1}"
                    for c_idx, col in enumerate(first_row)
                ]
                rows: list[list[str]] = []
                for row in tbl[1:]:
                    if not row:
                        continue
                    cleaned_row = [_clean_cell(cell) for cell in row]
                    if any(cleaned_row):
                        rows.append(cleaned_row)
                if not rows:
                    continue
                extracted.append(
                    {
                        "id": f"tbl_p{page_no}_{t_idx}",
                        "ti_table_number": None,
                        "title": f"Extracted Table {t_idx} (Page {page_no})",
                        "section": None,
                        "page": page_no,
                        "columns": columns,
                        "rows": rows,
                        "notes": "Auto-extracted locally via pdfplumber; refine before calculator sign-off.",
                    }
                )
    return extracted


def _page_preview_line(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped[:120]
    return "(blank or image-only page)"


def ingest_datasheet_pdf(
    pdf_path: Path,
    part_id: str,
    repo_root: Path,
    manufacturer: str = "Unknown",
    revision: str = "A",
    part_number: str | None = None,
    out_root: Path | None = None,
    prefer_pcb_scan: bool = True,
) -> dict[str, Any]:
    src_pdf = Path(pdf_path).resolve()
    if not src_pdf.is_file():
        raise FileNotFoundError("PDF not found: " + str(src_pdf))

    clean_part = _sanitize_part_id(part_id)
    clean_mfr = manufacturer.strip() or "Unknown"
    clean_rev = revision.strip() or "A"
    resolved_pn = (part_number or clean_part.upper()).strip()

    base_root = Path(out_root).resolve() if out_root is not None else (Path(repo_root).resolve() / "datasheets")
    target_dir = base_root / clean_part
    raw_dir = target_dir / "raw"
    sections_dir = target_dir / "sections"
    structured_dir = target_dir / "structured"
    raw_dir.mkdir(parents=True, exist_ok=True)
    sections_dir.mkdir(parents=True, exist_ok=True)
    structured_dir.mkdir(parents=True, exist_ok=True)

    dest_pdf = raw_dir / f"{clean_part}.pdf"
    if src_pdf != dest_pdf.resolve():
        shutil.copy2(src_pdf, dest_pdf)

    sha256 = _sha256_file(dest_pdf)
    page_count, pages = _extract_pages_pymupdf(dest_pdf)
    tables = _extract_tables_pdfplumber(dest_pdf)

    pcb_scan_text = _run_pcb_scan(dest_pdf) if prefer_pcb_scan else None
    pcb_scan_used = pcb_scan_text is not None
    if pcb_scan_text is not None:
        (sections_dir / "pcb_scan_extract.md").write_text(pcb_scan_text, encoding="utf-8")

    docling_available = importlib.util.find_spec("docling") is not None

    pages_lines = [json.dumps(row, ensure_ascii=False) for row in pages]
    (raw_dir / "pages.jsonl").write_text("\n".join(pages_lines) + "\n", encoding="utf-8")

    overview_end = min(5, page_count)
    overview_parts = [
        f"# {resolved_pn} Extracted Overview (Pages 1-{overview_end})",
        "",
    ]
    for row in pages[:overview_end]:
        overview_parts.append(f"## Page {row['page']}")
        overview_parts.append("")
        overview_parts.append(row["text"].strip() or "(no extractable text)")
        overview_parts.append("")
    (sections_dir / "01_extracted_overview.md").write_text(
        "\n".join(overview_parts), encoding="utf-8"
    )

    index_lines = [
        f"# {resolved_pn} Datasheet Index",
        "",
        f"- Part ID: `{clean_part}`",
        f"- Part Number: `{resolved_pn}`",
        f"- Manufacturer: `{clean_mfr}`",
        f"- Revision: `{clean_rev}`",
        f"- Page Count: `{page_count}`",
        f"- PDF SHA-256: `{sha256}`",
        f"- Tables Extracted: `{len(tables)}`",
        f"- pcb scan used: `{pcb_scan_used}`",
        f"- docling available: `{docling_available}`",
        "",
        "## Page Headings Preview",
        "",
    ]
    for row in pages[:15]:
        index_lines.append(f"- Page {row['page']}: {_page_preview_line(row['text'])}")
    (target_dir / "index.md").write_text("\n".join(index_lines) + "\n", encoding="utf-8")

    (structured_dir / "pins.json").write_text("[]\n", encoding="utf-8")
    (structured_dir / "electrical_specs.json").write_text("{}\n", encoding="utf-8")
    (structured_dir / "equations.json").write_text("[]\n", encoding="utf-8")
    (structured_dir / "tables.json").write_text(
        json.dumps(tables, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (structured_dir / "functional_modes.json").write_text("{}\n", encoding="utf-8")

    manifest_payload = {
        "schema_version": 1,
        "part_number": resolved_pn,
        "manufacturer": clean_mfr,
        "revision": clean_rev,
        "pdf_sha256": sha256,
        "page_count": page_count,
        "docling_available": docling_available,
        "pcb_scan_used": pcb_scan_used,
        "files": {
            "raw_pdf": f"raw/{clean_part}.pdf",
            "raw_pages": "raw/pages.jsonl",
            "index": "index.md",
            "pins": "structured/pins.json",
            "electrical_specs": "structured/electrical_specs.json",
            "equations": "structured/equations.json",
            "tables": "structured/tables.json",
            "functional_modes": "structured/functional_modes.json",
        },
        "section_map": [
            {
                "section_number": "1",
                "title": "Extracted Overview",
                "start_page": 1,
                "end_page": overview_end,
                "markdown_file": "sections/01_extracted_overview.md",
            }
        ],
    }
    (target_dir / "manifest.json").write_text(
        json.dumps(manifest_payload, indent=2) + "\n", encoding="utf-8"
    )

    issues = validate_datasheet_dir(target_dir, verify_sha256=True)
    return {
        "ok": len(issues) == 0,
        "part_id": clean_part,
        "part_number": resolved_pn,
        "manufacturer": clean_mfr,
        "revision": clean_rev,
        "datasheet_dir": str(target_dir),
        "pdf_sha256": sha256,
        "page_count": page_count,
        "tables_extracted": len(tables),
        "pcb_scan_used": pcb_scan_used,
        "docling_available": docling_available,
        "issues": issues,
    }
