from __future__ import annotations

import json
from typing import Any

from powersim.datasheets.loader import (
    DatasheetPackage,
    EquationEntry,
    PinEntry,
    TableEntry,
)


def _norm(value: Any) -> str:
    return str(value).strip().lower()


def datasheet_summary(ds: DatasheetPackage) -> dict[str, Any]:
    spec_count = sum(len(items) for items in ds.electrical_specs.values())
    return {
        "part_id": ds.part_id,
        "part_number": ds.manifest.part_number,
        "manufacturer": ds.manifest.manufacturer,
        "ti_lit_number": ds.manifest.ti_lit_number,
        "revision": ds.manifest.revision,
        "release_date": ds.manifest.release_date,
        "page_count": ds.manifest.page_count,
        "pdf_sha256": ds.manifest.pdf_sha256,
        "counts": {
            "pins": len(ds.pins),
            "electrical_specs": spec_count,
            "electrical_spec_categories": {k: len(v) for k, v in ds.electrical_specs.items()},
            "equations": len(ds.equations),
            "tables": len(ds.tables),
            "functional_mode_topics": len(ds.functional_modes),
            "sections": len(ds.manifest.section_map),
        },
        "sections": [sec.model_dump(mode="json") for sec in ds.manifest.section_map],
    }


def get_pin(ds: DatasheetPackage, name_or_number: str | int) -> PinEntry | None:
    target = _norm(name_or_number)
    for pin in ds.pins:
        if _norm(pin.name) == target or _norm(pin.pin_number) == target:
            return pin
    return None


def find_pins(
    ds: DatasheetPackage,
    query: str | None = None,
    domain: str | None = None,
    io_type: str | None = None,
) -> list[PinEntry]:
    q = _norm(query) if query else ""
    d_filter = _norm(domain) if domain else ""
    io_filter = _norm(io_type) if io_type else ""
    matches: list[PinEntry] = []
    for pin in ds.pins:
        if d_filter and _norm(pin.domain or "") != d_filter:
            continue
        if io_filter and _norm(pin.io_type) != io_filter:
            continue
        if q:
            haystack = " ".join([
                str(pin.pin_number),
                pin.name,
                pin.io_type,
                pin.description,
                pin.domain or "",
                pin.role or "",
            ]).lower()
            if q not in haystack:
                continue
        matches.append(pin)
    return matches


def get_equation(ds: DatasheetPackage, eq_id_or_number: str) -> EquationEntry | None:
    target = _norm(eq_id_or_number)
    for eq in ds.equations:
        if _norm(eq.id) == target:
            return eq
        if eq.ti_equation_number is not None and _norm(eq.ti_equation_number) == target:
            return eq
    return None


def find_equations(
    ds: DatasheetPackage,
    query: str | None = None,
    section: str | None = None,
) -> list[EquationEntry]:
    q = _norm(query) if query else ""
    s_filter = _norm(section) if section else ""
    matches: list[EquationEntry] = []
    for eq in ds.equations:
        if s_filter and s_filter not in _norm(eq.section or ""):
            continue
        if q:
            haystack = " ".join([
                eq.id,
                str(eq.ti_equation_number or ""),
                eq.name,
                eq.section or "",
                eq.latex,
                eq.python_expr or "",
                eq.lhs_symbol or "",
                json.dumps(eq.variables, default=str),
                str(eq.conditions or ""),
                str(eq.applicability or ""),
            ]).lower()
            if q not in haystack:
                continue
        matches.append(eq)
    return matches


def find_specs(
    ds: DatasheetPackage,
    query: str | None = None,
    category: str | None = None,
    symbol: str | None = None,
) -> list[dict[str, Any]]:
    q = _norm(query) if query else ""
    cat_filter = _norm(category) if category else ""
    sym_filter = _norm(symbol) if symbol else ""
    matches: list[dict[str, Any]] = []
    for cat_name, entries in ds.electrical_specs.items():
        if cat_filter and _norm(cat_name) != cat_filter:
            continue
        for entry in entries:
            if sym_filter and _norm(entry.symbol or "") != sym_filter:
                continue
            if q:
                haystack = " ".join([
                    cat_name,
                    entry.section or "",
                    entry.parameter,
                    entry.symbol or "",
                    entry.test_conditions or "",
                    str(entry.unit or ""),
                    entry.notes or "",
                ]).lower()
                if q not in haystack:
                    continue
            row = entry.model_dump(mode="json")
            row["category"] = cat_name
            matches.append(row)
    return matches


def get_table(ds: DatasheetPackage, table_id_or_number: str) -> TableEntry | None:
    target = _norm(table_id_or_number)
    for table in ds.tables:
        if _norm(table.id) == target:
            return table
        if table.ti_table_number is not None and _norm(table.ti_table_number) == target:
            return table
    return None


def get_section_text(ds: DatasheetPackage, section_query: str) -> str:
    q = _norm(section_query)
    for sec in ds.manifest.section_map:
        if q == _norm(sec.section_number) or q in _norm(sec.title) or q in _norm(sec.markdown_file):
            target = (ds.root / sec.markdown_file).resolve()
            if target.is_file():
                return target.read_text(encoding="utf-8")
    raise KeyError("section not found matching: " + section_query)


def search_datasheet(ds: DatasheetPackage, query: str, limit: int = 20) -> dict[str, Any]:
    q = _norm(query)
    if not q:
        return {"query": query, "pins": [], "specs": [], "equations": [], "tables": [], "functional_modes": [], "sections": []}
    pin_hits = [p.model_dump(mode="json") for p in find_pins(ds, query=query)][:limit]
    spec_hits = find_specs(ds, query=query)[:limit]
    eq_hits = [e.model_dump(mode="json") for e in find_equations(ds, query=query)][:limit]
    table_hits: list[dict[str, Any]] = []
    for table in ds.tables:
        blob = json.dumps(table.model_dump(mode="json"), default=str).lower()
        if q in blob:
            table_hits.append({
                "id": table.id,
                "ti_table_number": table.ti_table_number,
                "title": table.title,
                "section": table.section,
                "page": table.page,
                "row_count": len(table.rows),
            })
            if len(table_hits) >= limit:
                break
    mode_hits: list[dict[str, Any]] = []
    for topic, payload in ds.functional_modes.items():
        blob = (str(topic) + " " + json.dumps(payload, default=str)).lower()
        if q in blob:
            mode_hits.append({"topic": topic, "payload": payload})
            if len(mode_hits) >= limit:
                break
    section_hits: list[dict[str, Any]] = []
    for sec in ds.manifest.section_map:
        sec_path = (ds.root / sec.markdown_file).resolve()
        if not sec_path.is_file():
            continue
        lines = sec_path.read_text(encoding="utf-8").splitlines()
        for line_no, text_line in enumerate(lines, start=1):
            if q in text_line.lower():
                section_hits.append({
                    "section_number": sec.section_number,
                    "title": sec.title,
                    "file": sec.markdown_file,
                    "line": line_no,
                    "snippet": text_line.strip(),
                })
                if len(section_hits) >= limit:
                    break
        if len(section_hits) >= limit:
            break
    return {
        "query": query,
        "pins": pin_hits,
        "specs": spec_hits,
        "equations": eq_hits,
        "tables": table_hits,
        "functional_modes": mode_hits,
        "sections": section_hits,
    }
