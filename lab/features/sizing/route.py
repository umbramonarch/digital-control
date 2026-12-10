from pathlib import Path
from typing import Any
from lab.features.sizing.contract import SizingRequest
from lab.features.sizing.service import run_sizing


def handle_cli(project_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    req = SizingRequest.model_validate(params)
    return run_sizing(project_dir, req).model_dump(mode="json")


def register_routes(app: Any, project_dir: Path) -> None:
    from starlette.requests import Request
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    async def endpoint(request: Request) -> JSONResponse:
        body = await request.json() if request.method == "POST" else {}
        req = SizingRequest.model_validate(body)
        return JSONResponse(run_sizing(project_dir, req).model_dump(mode="json"))

    app.routes.append(Route("/api/sizing", endpoint, methods=["GET", "POST"]))
