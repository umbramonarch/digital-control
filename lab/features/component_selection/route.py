from pathlib import Path
from typing import Any
from lab.features.component_selection.contract import ComponentSelectionRequest
from lab.features.component_selection.service import run_component_selection


def handle_cli(project_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    req = ComponentSelectionRequest.model_validate(params)
    return run_component_selection(project_dir, req).model_dump(mode="json")


def register_routes(app: Any, project_dir: Path) -> None:
    from starlette.requests import Request
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    async def endpoint(request: Request) -> JSONResponse:
        body = await request.json() if request.method == "POST" else {}
        req = ComponentSelectionRequest.model_validate(body)
        return JSONResponse(run_component_selection(project_dir, req).model_dump(mode="json"))

    app.routes.append(Route("/api/component_selection", endpoint, methods=["GET", "POST"]))
