from __future__ import annotations

from pathlib import Path
from typing import Any

from fastmcp import FastMCP
from fastmcp.skills.provider import SkillsDirectoryProvider

from powersim import api


def _default_repo_root() -> Path:
    cwd = Path.cwd().resolve()
    if (cwd / "projects").is_dir() and (cwd / "catalog").is_dir():
        return cwd
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "projects").is_dir() and (parent / "catalog").is_dir():
            return parent
    return cwd


def create_server(repo_root: Path | None = None) -> FastMCP:
    root = Path(repo_root).resolve() if repo_root is not None else _default_repo_root()
    mcp = FastMCP(
        name="powersim-mcp",
        version="0.4.0",
        instructions="Headless power electronics & digital control server (SIMBA + C-SIL + Zener/KiCad + SEP-2640 Skills).",
    )

    skills_dir = root / ".agents" / "skills"
    if skills_dir.is_dir():
        mcp.add_provider(SkillsDirectoryProvider(roots=skills_dir, reload=True))

    @mcp.tool(description="List available power-electronics projects under projects/.")
    def psim_projects() -> dict[str, Any]:
        return {"projects": api.list_projects(root)}

    @mcp.tool(description="Run all repository mechanical checks, layer DAG, datasheet integrity, lockfiles, IR ERC, and hardware parity.")
    def psim_check(fix_lock: bool = False) -> dict[str, Any]:
        return api.check_repo(root, fix_lock=fix_lock)

    @mcp.tool(description="Compile a project suite/scenario to SIMBA IR and inspect netlist summary and ERC diagnostics.")
    def psim_inspect(
        project: str,
        suite: str = "smoke",
        scenario: str | None = None,
    ) -> dict[str, Any]:
        return api.inspect_project(project, root, suite_id=suite, scenario_id=scenario)

    @mcp.tool(description="List ingested and verified vendor datasheets under datasheets/.")
    def psim_datasheet_list() -> dict[str, Any]:
        return {"datasheets": api.list_datasheets(root)}

    @mcp.tool(description="Query an ingested datasheet package without loading raw PDF bytes (actions: info, validate, pins, specs, equations, search).")
    def psim_datasheet_query(
        part: str,
        action: str = "info",
        query: str | None = None,
        category: str | None = None,
        symbol: str | None = None,
        domain: str | None = None,
        io_type: str | None = None,
        section: str | None = None,
        equation_id: str | None = None,
        limit: int = 20,
        skip_sha256: bool = False,
    ) -> dict[str, Any]:
        return api.query_datasheet(
            part=part,
            action=action,
            repo_root=root,
            query=query,
            category=category,
            symbol=symbol,
            domain=domain,
            io_type=io_type,
            section=section,
            equation_id=equation_id,
            limit=limit,
            skip_sha256=skip_sha256,
        )

    @mcp.tool(description="Ingest a local vendor PDF datasheet offline into structured pages, tables, index, and SHA-256 manifest.")
    def psim_datasheet_ingest(
        pdf_path: str,
        part_id: str,
        manufacturer: str = "Unknown",
        revision: str = "A",
        part_number: str | None = None,
        out_root: str | None = None,
        prefer_pcb_scan: bool = True,
    ) -> dict[str, Any]:
        resolved_out = Path(out_root) if out_root else None
        return api.ingest_datasheet(
            pdf_path=Path(pdf_path),
            part_id=part_id,
            repo_root=root,
            manufacturer=manufacturer,
            revision=revision,
            part_number=part_number,
            out_root=resolved_out,
            prefer_pcb_scan=prefer_pcb_scan,
        )

    @mcp.tool(description="Run Stage 2 datasheet-backed analytical power stage and compensation sizing calculator.")
    def psim_calculate(
        project: str,
        plugin: str | None = None,
        out_path: str | None = None,
    ) -> dict[str, Any]:
        resolved_out = Path(out_path) if out_path else None
        return api.calculate_project(project, root, plugin_name=plugin, out_path=resolved_out)

    @mcp.tool(description="Run small-signal python-control Bode margins and Middlebrook input-filter criterion analysis.")
    def psim_control(
        project: str,
        out_path: str | None = None,
    ) -> dict[str, Any]:
        resolved_out = Path(out_path) if out_path else None
        return api.analyze_control(project, root, out_path=resolved_out)

    @mcp.tool(description="Compile portable C99 firmware with -Wall -Wextra -Werror and run host C-SIL verification including float32/float64 parity.")
    def psim_verify_sil(project: str) -> dict[str, Any]:
        return api.verify_sil(project, root)

    @mcp.tool(description="Run a SIMBA simulation suite (open_loop, smoke, nonideal_smoke, etc.) and evaluate checks.")
    def psim_run(
        project: str,
        suite: str,
        scenario: str | None = None,
        use_cache: bool = True,
        export_jsimba: bool = False,
    ) -> dict[str, Any]:
        return api.run_project_suite(
            project,
            suite,
            root,
            scenario_id=scenario,
            use_cache=use_cache,
            export_jsimba=export_jsimba,
        )

    @mcp.tool(description="Run SIMBA switching ACSweep vs analytical small-signal Bode overlay.")
    def psim_ac_sweep(
        project: str,
        mode: str = "both",
        use_cache: bool = True,
        out_path: str | None = None,
    ) -> dict[str, Any]:
        resolved_out = Path(out_path) if out_path else None
        return api.run_ac_sweep(project, root, mode=mode, use_cache=use_cache, out_path=resolved_out)

    @mcp.tool(description="Run Worst Case Analysis (EVA corners, Latin-Hypercube Monte Carlo, Tornado sensitivity).")
    def psim_wca(
        project: str,
        mode: str = "analytical",
        trials: int | None = None,
        seed: int | None = None,
        use_cache: bool = True,
        out_path: str | None = None,
    ) -> dict[str, Any]:
        resolved_out = Path(out_path) if out_path else None
        return api.run_wca(
            project,
            root,
            mode=mode,
            n_trials=trials,
            seed=seed,
            use_cache=use_cache,
            out_path=resolved_out,
        )

    @mcp.tool(description="Run Foster RC thermal transient Tj(t), derating audit, cold-ESR ripple check, and conducted-EMI FFT.")
    def psim_thermal(
        project: str,
        suite: str | None = None,
        out_path: str | None = None,
    ) -> dict[str, Any]:
        resolved_out = Path(out_path) if out_path else None
        return api.analyze_thermal(project, root, suite_id=suite, out_path=resolved_out)

    @mcp.tool(description="Run parametric grid or Optuna TPE optimization sweep on a project optimization suite.")
    def psim_optimize(
        project: str,
        suite: str,
        strategy: str | None = None,
        trials: int | None = None,
        seed: int | None = None,
        use_cache: bool = True,
    ) -> dict[str, Any]:
        return api.optimize_project_suite(
            project,
            suite,
            root,
            use_cache=use_cache,
            strategy=strategy,
            n_trials=trials,
            seed=seed,
        )

    @mcp.tool(description="Generate self-contained offline Stages 0-7 HTML design dossier (+ Markdown summary + optional Jupyter notebook).")
    def psim_report(
        project: str,
        out_dir: str | None = None,
        with_notebook: bool = False,
    ) -> dict[str, Any]:
        resolved_dir = Path(out_dir) if out_dir else None
        return api.generate_report(project, root, out_dir=resolved_dir, with_notebook=with_notebook)

    @mcp.tool(description="Report Stage 8-10 Zener, pcb CLI, and kicad-cli hardware toolchain status for a project.")
    def psim_hw_status(project: str) -> dict[str, Any]:
        return api.run_hardware_command(project, "status", root)

    @mcp.tool(description="Inspect KiCad netlist, schematic, and PCB metadata offline using built-in S-expression parser.")
    def psim_hw_inspect(project: str) -> dict[str, Any]:
        return api.run_hardware_command(project, "inspect", root)

    @mcp.tool(description="Audit Stage 8 bidirectional parity between locked Starlark/SIMBA BOM + connectivity and Zener netlist.")
    def psim_hw_parity(project: str) -> dict[str, Any]:
        return api.run_hardware_command(project, "parity", root)

    @mcp.tool(description="Run headless pcb apply/build on project hardware/board.zen to regenerate KiCad netlist.")
    def psim_hw_build(project: str) -> dict[str, Any]:
        return api.run_hardware_command(project, "build", root)

    @mcp.tool(description="Run headless kicad-cli Electrical Rules Check (ERC) on project schematic.")
    def psim_hw_erc(project: str, out_dir: str | None = None) -> dict[str, Any]:
        resolved_dir = Path(out_dir) if out_dir else None
        return api.run_hardware_command(project, "erc", root, out_dir=resolved_dir)

    @mcp.tool(description="Run headless kicad-cli Design Rules Check (DRC) on project PCB.")
    def psim_hw_drc(project: str, out_dir: str | None = None) -> dict[str, Any]:
        resolved_dir = Path(out_dir) if out_dir else None
        return api.run_hardware_command(project, "drc", root, out_dir=resolved_dir)

    @mcp.tool(description="Stage 9 physical PCB layout launch. HARD-GATED: requires explicit approve_stage9=True from human approval.")
    def psim_hw_layout(project: str, approve_stage9: bool = False) -> dict[str, Any]:
        return api.run_hardware_command(project, "layout", root, approve_stage9=approve_stage9)

    @mcp.tool(description="Stage 10 fabrication Gerbers/BOM/CPL export. HARD-GATED: requires explicit approve_stage10=True from human approval.")
    def psim_hw_export_fab(
        project: str,
        out_dir: str | None = None,
        approve_stage10: bool = False,
    ) -> dict[str, Any]:
        resolved_dir = Path(out_dir) if out_dir else None
        return api.run_hardware_command(
            project,
            "export-fab",
            root,
            out_dir=resolved_dir,
            approve_stage10=approve_stage10,
        )

    return mcp


def main() -> None:
    create_server().run()
