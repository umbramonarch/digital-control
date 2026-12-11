from pathlib import Path
from typing import Any
from lab.core.cache import code_fingerprint, make_cache_key, put_cached
from lab.features.verification.contract import VerificationRequest
from lab.features.verification.service import run_verification


def verification_code_paths(root: Path, project_dir: Path) -> list[Path]:
    return [
        root / "lab" / "core",
        root / "lab" / "plugins",
        root / "lab" / "features" / "verification",
        project_dir,
    ]


def handle_cli(project_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    req = VerificationRequest.model_validate(params)
    result = run_verification(project_dir, req).model_dump(mode="json")
    root = project_dir.resolve().parent.parent
    cache_params = {"parts": req.parts, "include_mission": req.include_mission, "force": False}
    c_key = make_cache_key(
        "verification",
        cache_params,
        code_fingerprint(verification_code_paths(root, project_dir)),
    )
    put_cached(root / ".cache" / project_dir.resolve().name, c_key, result)
    return result


def register_routes(app: Any, project_dir: Path) -> None:
    from starlette.requests import Request
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    root = Path(app.state.root)
    code_paths = verification_code_paths(root, project_dir)

    async def endpoint(request: Request) -> JSONResponse:
        body = await request.json() if request.method == "POST" else {}
        client_key = str(body.pop("_client_key", "verification"))
        req = VerificationRequest.model_validate(body)
        if request.method == "GET":
            return JSONResponse(run_verification(project_dir, req).model_dump(mode="json"))
        jobs = request.app.state.jobs
        cache_params = {"parts": req.parts, "include_mission": req.include_mission, "force": False}
        job = jobs.submit(
            feature="verification",
            client_key=client_key,
            module_name="lab.features.verification.service",
            func_name="run_verification_worker",
            project_dir=project_dir,
            params=cache_params,
            code_hash=code_fingerprint(code_paths),
            use_cache=not req.force,
        )
        return JSONResponse({
            "job_id": job.job_id,
            "state": job.state,
            "cached": job.cached,
            "result": job.result,
            "error": job.error,
        })

    app.routes.append(Route("/api/verification", endpoint, methods=["GET", "POST"]))
