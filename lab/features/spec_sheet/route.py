from pathlib import Path
from typing import Any
from lab.features.spec_sheet.contract import SpecSheetRequest
from lab.features.spec_sheet.service import run_spec_sheet


def handle_cli(project_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    req = SpecSheetRequest.model_validate(params)
    return run_spec_sheet(project_dir, req).model_dump(mode="json")


def register_routes(app: Any, project_dir: Path) -> None:
    from starlette.requests import Request
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    async def endpoint(request: Request) -> JSONResponse:
        body = await request.json() if request.method == "POST" else {}
        req = SpecSheetRequest.model_validate(body)
        return JSONResponse(run_spec_sheet(project_dir, req).model_dump(mode="json"))

    app.routes.append(Route("/api/spec_sheet", endpoint, methods=["GET", "POST"]))
