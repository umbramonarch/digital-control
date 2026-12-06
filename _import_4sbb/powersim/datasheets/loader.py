from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator


class SectionMapEntry(BaseModel):
    model_config = ConfigDict(extra="allow", frozen=True)

    section_number: str
    title: str
    start_page: int
    end_page: int
    markdown_file: str

    @model_validator(mode="after")
    def _validate_section(self) -> SectionMapEntry:
        if self.start_page <= 0 or self.end_page < self.start_page:
            raise ValueError("section page range must satisfy 0 < start_page <= end_page")
        return self


class DatasheetManifest(BaseModel):
    model_config = ConfigDict(extra="allow", frozen=True)

    schema_version: int = 1
    part_number: str
    manufacturer: str
    ti_lit_number: str | None = None
    revision: str | None = None
    release_date: str | None = None
    source_url: str | None = None
    pdf_sha256: str
    page_count: int
    files: dict[str, str]
    section_map: tuple[SectionMapEntry, ...] = ()

    @model_validator(mode="after")
    def _validate_manifest(self) -> DatasheetManifest:
        if not self.part_number.strip() or not self.manufacturer.strip():
            raise ValueError("part_number and manufacturer must be non-empty")
        if self.page_count <= 0:
            raise ValueError("page_count must be positive")
        if not self.pdf_sha256.strip():
            raise ValueError("pdf_sha256 must be non-empty")
        return self


class PinEntry(BaseModel):
    model_config = ConfigDict(extra="allow", frozen=True)

    pin_number: int | str
    name: str
    io_type: str
    description: str
    domain: str | None = None
    role: str | None = None
    page: int | None = None


class ElectricalCharacteristicEntry(BaseModel):
    model_config = ConfigDict(extra="allow", frozen=True)

    section: str | None = None
    parameter: str
    symbol: str | None = None
    test_conditions: str | None = None
    min: float | int | str | None = None
    typ: float | int | str | None = None
    max: float | int | str | None = None
    unit: str | None = None
    page: int | list[int] | None = None
    notes: str | None = None


class EquationEntry(BaseModel):
    model_config = ConfigDict(extra="allow", frozen=True)

    id: str
    ti_equation_number: str | int | None = None
    name: str
    section: str | None = None
    page: int | list[int] | None = None
    latex: str
    python_expr: str | None = None
    lhs_symbol: str | None = None
    variables: dict[str, Any] = Field(default_factory=dict)
    conditions: str | list[str] | dict[str, Any] | None = None
    applicability: str | list[str] | dict[str, Any] | None = None
    worked_example: dict[str, Any] | str | None = None


class TableEntry(BaseModel):
    model_config = ConfigDict(extra="allow", frozen=True)

    id: str
    ti_table_number: str | int | None = None
    title: str
    section: str | None = None
    page: int | list[int] | None = None
    columns: list[str] = Field(default_factory=list)
    rows: list[Any] = Field(default_factory=list)
    notes: str | None = None


class DatasheetPackage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    part_id: str
    root: Path
    manifest: DatasheetManifest
    pins: tuple[PinEntry, ...] = ()
    electrical_specs: dict[str, tuple[ElectricalCharacteristicEntry, ...]] = Field(default_factory=dict)
    equations: tuple[EquationEntry, ...] = ()
    tables: tuple[TableEntry, ...] = ()
    functional_modes: dict[str, Any] = Field(default_factory=dict)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(65536)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _resolve_datasheet_dir(part: str | Path, repo_root: Path | None) -> tuple[str, Path]:
    if isinstance(part, Path) or "/" in part or "\\" in part:
        candidate = Path(part)
        if not candidate.is_absolute() and repo_root is not None:
            candidate = repo_root / candidate
        resolved = candidate.resolve()
        return resolved.name, resolved
    base_repo = (repo_root if repo_root is not None else Path.cwd()).resolve()
    resolved = (base_repo / "datasheets" / part).resolve()
    return part, resolved


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _resolve_manifest_file(root: Path, files: dict[str, str], key: str, default_rel: str) -> Path:
    rel = files.get(key, default_rel)
    return (root / rel).resolve()


def discover_datasheets(repo_root: Path) -> list[str]:
    ds_root = Path(repo_root).resolve() / "datasheets"
    if not ds_root.is_dir():
        return []
    found: list[str] = []
    for child in sorted(ds_root.iterdir()):
        if child.is_dir() and (child / "manifest.json").is_file():
            found.append(child.name)
    return found


def load_datasheet(part: str | Path, repo_root: Path | None = None) -> DatasheetPackage:
    part_id, root = _resolve_datasheet_dir(part, repo_root)
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError("datasheet manifest not found: " + str(manifest_path))
    manifest = DatasheetManifest.model_validate(_read_json(manifest_path))

    pins_path = _resolve_manifest_file(root, manifest.files, "pins", "structured/pins.json")
    pins: tuple[PinEntry, ...] = ()
    if pins_path.is_file():
        raw_pins = _read_json(pins_path)
        if not isinstance(raw_pins, list):
            raise ValueError("pins.json must be a JSON array")
        pins = tuple(PinEntry.model_validate(item) for item in raw_pins)

    specs_path = _resolve_manifest_file(root, manifest.files, "electrical_specs", "structured/electrical_specs.json")
    electrical_specs: dict[str, tuple[ElectricalCharacteristicEntry, ...]] = {}
    if specs_path.is_file():
        raw_specs = _read_json(specs_path)
        if not isinstance(raw_specs, dict):
            raise ValueError("electrical_specs.json must be a JSON object")
        for category, items in raw_specs.items():
            if not isinstance(items, list):
                raise ValueError("electrical_specs category " + str(category) + " must be a JSON array")
            electrical_specs[str(category)] = tuple(
                ElectricalCharacteristicEntry.model_validate(item) for item in items
            )

    eq_path = _resolve_manifest_file(root, manifest.files, "equations", "structured/equations.json")
    equations: tuple[EquationEntry, ...] = ()
    if eq_path.is_file():
        raw_eqs = _read_json(eq_path)
        if not isinstance(raw_eqs, list):
            raise ValueError("equations.json must be a JSON array")
        equations = tuple(EquationEntry.model_validate(item) for item in raw_eqs)

    tables_path = _resolve_manifest_file(root, manifest.files, "tables", "structured/tables.json")
    tables: tuple[TableEntry, ...] = ()
    if tables_path.is_file():
        raw_tables = _read_json(tables_path)
        if not isinstance(raw_tables, list):
            raise ValueError("tables.json must be a JSON array")
        tables = tuple(TableEntry.model_validate(item) for item in raw_tables)

    modes_path = _resolve_manifest_file(root, manifest.files, "functional_modes", "structured/functional_modes.json")
    functional_modes: dict[str, Any] = {}
    if modes_path.is_file():
        raw_modes = _read_json(modes_path)
        if not isinstance(raw_modes, dict):
            raise ValueError("functional_modes.json must be a JSON object")
        functional_modes = raw_modes

    return DatasheetPackage(
        part_id=part_id,
        root=root,
        manifest=manifest,
        pins=pins,
        electrical_specs=electrical_specs,
        equations=equations,
        tables=tables,
        functional_modes=functional_modes,
    )


def validate_datasheet_dir(
    datasheet_dir: Path,
    verify_sha256: bool = True,
) -> list[dict[str, Any]]:
    root = Path(datasheet_dir).resolve()
    issues: list[dict[str, Any]] = []
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        return [
            {
                "code": "DATASHEET_MISSING_MANIFEST",
                "file": str(manifest_path),
                "message": "missing manifest.json in datasheet directory",
            }
        ]
    try:
        pkg = load_datasheet(root)
    except (ValidationError, ValueError, OSError) as exc:
        return [
            {
                "code": "DATASHEET_SCHEMA_ERROR",
                "file": str(manifest_path),
                "message": str(exc),
            }
        ]

    for file_key, rel_path in pkg.manifest.files.items():
        resolved = (root / rel_path).resolve()
        if not resolved.is_relative_to(root):
            issues.append({
                "code": "DATASHEET_PATH_ESCAPE",
                "file": rel_path,
                "message": "manifest file entry " + file_key + " escapes datasheet directory",
            })
        elif not resolved.is_file():
            issues.append({
                "code": "DATASHEET_MISSING_FILE",
                "file": rel_path,
                "message": "manifest file entry " + file_key + " does not exist: " + rel_path,
            })

    for section in pkg.manifest.section_map:
        sec_path = (root / section.markdown_file).resolve()
        if not sec_path.is_relative_to(root) or not sec_path.is_file():
            issues.append({
                "code": "DATASHEET_MISSING_SECTION",
                "file": section.markdown_file,
                "message": "section markdown file missing: " + section.markdown_file,
            })

    raw_pdf_rel = pkg.manifest.files.get("raw_pdf")
    if verify_sha256 and raw_pdf_rel:
        pdf_path = (root / raw_pdf_rel).resolve()
        if pdf_path.is_file():
            actual_sha = _sha256_file(pdf_path)
            if actual_sha.lower() != pkg.manifest.pdf_sha256.lower():
                issues.append({
                    "code": "DATASHEET_SHA256_MISMATCH",
                    "file": raw_pdf_rel,
                    "message": "PDF sha256 mismatch: expected " + pkg.manifest.pdf_sha256 + " got " + actual_sha,
                })

    raw_pages_rel = pkg.manifest.files.get("raw_pages")
    if raw_pages_rel:
        pages_path = (root / raw_pages_rel).resolve()
        if pages_path.is_file():
            lines = [ln for ln in pages_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if len(lines) != pkg.manifest.page_count:
                issues.append({
                    "code": "DATASHEET_PAGE_COUNT_MISMATCH",
                    "file": raw_pages_rel,
                    "message": "raw pages.jsonl has " + str(len(lines)) + " lines, expected " + str(pkg.manifest.page_count),
                })

    seen_eq_ids: set[str] = set()
    for eq in pkg.equations:
        if eq.id in seen_eq_ids:
            issues.append({
                "code": "DATASHEET_DUPLICATE_EQUATION_ID",
                "file": pkg.manifest.files.get("equations", "structured/equations.json"),
                "message": "duplicate equation id: " + eq.id,
            })
        seen_eq_ids.add(eq.id)

    return issues
