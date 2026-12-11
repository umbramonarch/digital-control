import asyncio
import contextlib
import importlib
import json
from pathlib import Path
from typing import Any
from sse_starlette.sse import EventSourceResponse
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from lab.core.jobs import JobManager
from lab.core.registry import list_features
from lab.core.schema import load_project

_KNOWN_FEATURES = (
    "spec_sheet",
    "sizing",
    "transient",
    "loop_design",
    "component_selection",
    "mission_profile",
    "verification",
)


def create_app(root: Path, project_name: str) -> Starlette:
    project_dir = (root / "projects" / project_name).resolve()
    deck_dir = (root / "apps" / "deck").resolve()
    features_dir = (root / "lab" / "features").resolve()
    jobs = JobManager(root / ".cache" / project_name)

    for feat in _KNOWN_FEATURES:
        init_py = features_dir / feat / "__init__.py"
        if init_py.is_file() and init_py.stat().st_size > 0:
            importlib.import_module(f"lab.features.{feat}")

    async def deck_endpoint(request: Request) -> JSONResponse:
        bundle = load_project(project_dir)
        payload = {
            "project": bundle.name,
            "title": bundle.deck.title,
            "theme": bundle.deck.theme,
            "slides": [s.model_dump(mode="json") for s in bundle.deck.slides],
        }
        return JSONResponse(payload)

    async def job_status_endpoint(request: Request) -> JSONResponse:
        job_id = request.path_params["job_id"]
        job = jobs.get(job_id)
        if job is None:
            return JSONResponse({"error": "unknown job_id"}, status_code=404)
        return JSONResponse({
            "job_id": job.job_id,
            "feature": job.feature,
            "state": job.state,
            "progress": job.progress,
            "cached": job.cached,
            "wall_time_s": job.wall_time_s,
            "message": job.message,
            "error": job.error,
            "result": job.result,
        })

    async def job_events_endpoint(request: Request) -> EventSourceResponse:
        job_id = request.path_params["job_id"]

        async def event_gen():
            cursor = 0
            while True:
                job = jobs.get(job_id)
                if job is None:
                    yield {"event": "error", "data": json.dumps({"error": "unknown job_id"})}
                    return
                while cursor < len(job.events):
                    ev = dict(job.events[cursor])
                    if job.state == "Done" and cursor == len(job.events) - 1:
                        ev["result"] = job.result
                    yield {"event": "progress", "data": json.dumps(ev)}
                    cursor += 1
                if job.state in ("Done", "Failed", "Cancelled"):
                    return
                await asyncio.sleep(1.0 / 10)

        return EventSourceResponse(event_gen())

    async def job_log_endpoint(request: Request) -> JSONResponse:
        return JSONResponse({"jobs": jobs.log_entries()})

    async def feature_asset_endpoint(request: Request) -> Response:
        feat_id = request.path_params["feature"]
        asset = request.path_params["asset"]
        if asset not in ("view.js", "view.css"):
            return Response(status_code=404)
        target = features_dir / feat_id / asset
        if not target.is_file():
            return Response(status_code=404)
        media = "application/javascript" if asset.endswith(".js") else "text/css"
        return FileResponse(target, media_type=media)

    async def index_endpoint(request: Request) -> Response:
        return FileResponse(deck_dir / "index.html")

    async def favicon_endpoint(_request: Request) -> Response:
        return Response(status_code=204)

    @contextlib.asynccontextmanager
    async def lifespan(_app: Starlette):
        try:
            yield
        finally:
            jobs.shutdown()

    app = Starlette(
        lifespan=lifespan,
        routes=[
            Route("/", index_endpoint, methods=["GET"]),
            Route("/favicon.ico", favicon_endpoint, methods=["GET"]),
            Route("/api/deck", deck_endpoint, methods=["GET"]),
            Route("/api/jobs/log", job_log_endpoint, methods=["GET"]),
            Route("/api/jobs/{job_id}", job_status_endpoint, methods=["GET"]),
            Route("/api/jobs/{job_id}/events", job_events_endpoint, methods=["GET"]),
            Route("/features/{feature}/{asset}", feature_asset_endpoint, methods=["GET"]),
        ],
    )

    app.add_middleware(BaseHTTPMiddleware, dispatch=_no_store_dispatch)
    app.state.jobs = jobs
    app.state.project_dir = project_dir
    app.state.root = root

    for _, entry in list_features().items():
        if "routes" in entry:
            entry["routes"](app, project_dir)

    app.routes.append(Mount("/", StaticFiles(directory=str(deck_dir), html=True), name="deck"))
    return app


async def _no_store_dispatch(request: Any, call_next: Any) -> Any:
    response = await call_next(request)
    path = request.url.path
    if path == "/" or (not path.startswith("/vendor/") and path.endswith((".js", ".css", ".html"))):
        response.headers["Cache-Control"] = "no-store"
    return response
