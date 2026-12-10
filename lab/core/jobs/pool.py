import importlib
import time
import uuid
from concurrent.futures import Future, ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from lab.core.cache import get_cached, make_cache_key, put_cached

_MAX_WORKERS = 2


def _worker_exec(module_name: str, func_name: str, project_dir_str: str, params: dict[str, Any]) -> dict[str, Any]:
    mod = importlib.import_module(module_name)
    fn = getattr(mod, func_name)
    return fn(Path(project_dir_str), params)


@dataclass
class JobRecord:
    job_id: str
    feature: str
    client_key: str
    cache_key: str
    state: str = "Idle"
    progress: float = 0.0
    message: str = ""
    cached: bool = False
    wall_time_s: float = 0.0
    result: dict[str, Any] | None = None
    error: str | None = None
    events: list[dict[str, Any]] = field(default_factory=list)


class JobManager:
    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = cache_dir
        self._pool = ProcessPoolExecutor(max_workers=_MAX_WORKERS)
        self._jobs: dict[str, JobRecord] = {}
        self._active_by_client: dict[str, str] = {}
        self._futures: dict[str, Future[dict[str, Any]]] = {}
        self._log: list[dict[str, Any]] = []

    def submit(
        self,
        feature: str,
        client_key: str,
        module_name: str,
        func_name: str,
        project_dir: Path,
        params: dict[str, Any],
        code_hash: str,
        use_cache: bool = True,
    ) -> JobRecord:
        prev_id = self._active_by_client.get(client_key)
        if prev_id and prev_id in self._jobs:
            prev_job = self._jobs[prev_id]
            if prev_job.state in ("Queued", "Running"):
                fut = self._futures.get(prev_id)
                if fut is not None:
                    fut.cancel()
                prev_job.state = "Cancelled"
                prev_job.message = "superseded by newer request"
                self._push_event(prev_job)

        c_key = make_cache_key(feature, params, code_hash)
        job_id = uuid.uuid4().hex[:12]
        job = JobRecord(
            job_id=job_id,
            feature=feature,
            client_key=client_key,
            cache_key=c_key,
            state="Queued",
            progress=0.0,
            message="queued",
        )
        self._jobs[job_id] = job
        self._active_by_client[client_key] = job_id

        if use_cache:
            cached_payload = get_cached(self.cache_dir, c_key)
            if cached_payload is not None:
                job.state = "Done"
                job.progress = 1.0
                job.cached = True
                job.message = "cache hit"
                job.result = cached_payload
                self._push_event(job)
                self._record_log(job)
                return job

        job.state = "Running"
        job.progress = 0.0
        job.message = f"running SIMBA solver for {feature}"
        self._push_event(job)

        started = time.perf_counter()
        fut = self._pool.submit(_worker_exec, module_name, func_name, str(project_dir), params)
        self._futures[job_id] = fut

        def _on_done(done_fut: Future[dict[str, Any]]) -> None:
            if job.state == "Cancelled":
                self._record_log(job)
                return
            job.wall_time_s = time.perf_counter() - started
            try:
                res = done_fut.result()
                job.result = res
                job.state = "Done"
                job.progress = 1.0
                job.message = f"completed in {job.wall_time_s:.2f} s"
                put_cached(self.cache_dir, c_key, res)
            except Exception as exc:
                job.state = "Failed"
                job.error = str(exc)
                job.message = str(exc)
            self._push_event(job)
            self._record_log(job)

        fut.add_done_callback(_on_done)
        return job

    def get(self, job_id: str) -> JobRecord | None:
        return self._jobs.get(job_id)

    def log_entries(self) -> list[dict[str, Any]]:
        return list(self._log)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _push_event(self, job: JobRecord) -> None:
        job.events.append({
            "job_id": job.job_id,
            "feature": job.feature,
            "state": job.state,
            "progress": job.progress,
            "cached": job.cached,
            "wall_time_s": job.wall_time_s,
            "message": job.message,
            "error": job.error,
        })

    def _record_log(self, job: JobRecord) -> None:
        self._log.append({
            "job_id": job.job_id,
            "feature": job.feature,
            "client_key": job.client_key,
            "cache_key": job.cache_key,
            "state": job.state,
            "cached": job.cached,
            "wall_time_s": job.wall_time_s,
            "error": job.error,
        })
