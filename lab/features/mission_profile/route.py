from pathlib import Path
from typing import Any
from lab.core.cache import code_fingerprint, make_cache_key, put_cached
from lab.features.mission_profile.contract import MissionRequest
from lab.features.mission_profile.service import run_mission_profile


def mission_code_paths(root: Path, project_dir: Path) -> list[Path]:
    return [
        root / "lab" / "plugins" / "topology" / "buck_nonsync",
        root / "lab" / "plugins" / "controller" / "c_firmware",
        root / "lab" / "plugins" / "component",
        root / "lab" / "plugins" / "stimulus" / "load_sequence",
        root / "lab" / "features" / "mission_profile",
        project_dir / "spec.star",
        project_dir / "components.star",
        project_dir / "scenarios.star",
        project_dir / "firmware",
    ]


def handle_cli(project_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    req = MissionRequest.model_validate(params)
    result = run_mission_profile(project_dir, req).model_dump(mode="json")
    root = project_dir.resolve().parent.parent
    c_key = make_cache_key(
        "mission_profile",
        req.model_dump(mode="json"),
        code_fingerprint(mission_code_paths(root, project_dir)),
    )
    put_cached(root / ".cache", c_key, result)
    return result


def register_routes(app: Any, project_dir: Path) -> None:
    from starlette.requests import Request
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    root = Path(app.state.root)
    code_paths = mission_code_paths(root, project_dir)

    async def endpoint(request: Request) -> JSONResponse:
        body = await request.json() if request.method == "POST" else {}
        client_key = str(body.pop("_client_key", "mission_profile"))
        req = MissionRequest.model_validate(body)
        if request.method == "GET":
            return JSONResponse(run_mission_profile(project_dir, req).model_dump(mode="json"))
        jobs = request.app.state.jobs
        job = jobs.submit(
            feature="mission_profile",
            client_key=client_key,
            module_name="lab.features.mission_profile.service",
            func_name="run_mission_worker",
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

    app.routes.append(Route("/api/mission_profile", endpoint, methods=["GET", "POST"]))
