from pathlib import Path
from typing import Any
from lab.features.transient.contract import TransientRequest
from lab.features.transient.service import run_transient_feature


def handle_cli(project_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    req = TransientRequest.model_validate(params)
    return run_transient_feature(project_dir, req).model_dump(mode="json")


def register_routes(app: Any, project_dir: Path) -> None:
    from starlette.requests import Request
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    async def endpoint(request: Request) -> JSONResponse:
        body = await request.json() if request.method == "POST" else {}
        req = TransientRequest.model_validate(body)
        return JSONResponse(run_transient_feature(project_dir, req).model_dump(mode="json"))

    app.routes.append(Route("/api/transient", endpoint, methods=["GET", "POST"]))
