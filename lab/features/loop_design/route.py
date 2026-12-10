from pathlib import Path
from typing import Any
from lab.core.cache import code_fingerprint
from lab.features.loop_design.contract import LoopDesignRequest
from lab.features.loop_design.service import run_loop_design


def handle_cli(project_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    req = LoopDesignRequest.model_validate(params)
    return run_loop_design(project_dir, req).model_dump(mode="json")


def register_routes(app: Any, project_dir: Path) -> None:
    from starlette.requests import Request
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    root = Path(app.state.root)
    code_paths = [
        root / "lab" / "core" / "control",
        root / "lab" / "plugins" / "controller" / "digital_pi",
        root / "lab" / "plugins" / "topology" / "buck_nonsync",
        root / "lab" / "features" / "loop_design",
        project_dir / "spec.star",
        project_dir / "components.star",
    ]

    async def design_endpoint(request: Request) -> JSONResponse:
        body = await request.json() if request.method == "POST" else {}
        req = LoopDesignRequest.model_validate(body)
        return JSONResponse(run_loop_design(project_dir, req).model_dump(mode="json"))

    async def ac_sweep_endpoint(request: Request) -> JSONResponse:
        body = await request.json() if request.method == "POST" else {}
        client_key = str(body.pop("_client_key", "loop_design_ac"))
        req = LoopDesignRequest.model_validate(body)
        jobs = request.app.state.jobs
        job = jobs.submit(
            feature="loop_design_ac",
            client_key=client_key,
            module_name="lab.features.loop_design.service",
            func_name="run_ac_sweep_worker",
            project_dir=project_dir,
            params=req.model_dump(mode="json"),
            code_hash=code_fingerprint(code_paths),
        )
        return JSONResponse({
            "job_id": job.job_id,
            "state": job.state,
            "cached": job.cached,
            "result": job.result,
            "error": job.error,
        })

    app.routes.append(Route("/api/loop_design", design_endpoint, methods=["GET", "POST"]))
    app.routes.append(Route("/api/loop_design/ac_sweep", ac_sweep_endpoint, methods=["POST"]))
