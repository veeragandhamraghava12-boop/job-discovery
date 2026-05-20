"""
FastAPI service — REST endpoints, WebSocket, and internal notify route.
"""
import csv
import io
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

from db.database import (
    init_db,
    get_jobs,
    get_stats,
    dismiss_job,
    get_latest_run,
    toggle_source,
)
from agent.health_monitor import get_source_health

INTERNAL_SECRET = os.getenv("INTERNAL_SECRET", "job-discovery-internal-2024")


# ── WebSocket connection manager ────────────────────────────────────────────

class ConnectionManager:
    def __init__(self) -> None:
        self._connections: list[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.append(ws)

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self._connections:
            self._connections.remove(ws)

    async def broadcast(self, data: dict) -> None:
        dead: list[WebSocket] = []
        for ws in self._connections:
            try:
                await ws.send_json(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


manager = ConnectionManager()


# ── App lifespan ─────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Job Discovery API", version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/jobs")
async def list_jobs(
    track: Optional[str] = None,
    source: Optional[str] = None,
    remote: Optional[bool] = None,
    search: Optional[str] = None,
    minutes: Optional[int] = None,
    min_score: float = 0.0,
    min_rate: Optional[int] = None,
    age: Optional[str] = None,
    sort: str = "newest",
    limit: int = 20,
    offset: int = 0,
):
    if limit > 200:
        limit = 200
    return get_jobs(
        track=track,
        source=source,
        remote=remote,
        search=search,
        minutes=minutes,
        min_score=min_score,
        min_rate=min_rate,
        age=age,
        sort=sort,
        limit=limit,
        offset=offset,
    )


@app.get("/jobs/export")
async def export_jobs(
    track: Optional[str] = None,
    source: Optional[str] = None,
    remote: Optional[bool] = None,
    search: Optional[str] = None,
    minutes: Optional[int] = None,
    min_score: float = 0.0,
    min_rate: Optional[int] = None,
    age: Optional[str] = None,
    sort: str = "newest",
):
    """Export filtered jobs as CSV."""
    jobs = get_jobs(
        track=track,
        source=source,
        remote=remote,
        search=search,
        minutes=minutes,
        min_score=min_score,
        min_rate=min_rate,
        age=age,
        sort=sort,
        limit=1000,
        offset=0,
    )

    output = io.StringIO()
    fields = [
        "job_title", "company", "agency", "source", "location",
        "employment_type", "track", "relevance_score", "age_tier",
        "date_posted", "discovered_at", "rate_raw", "rate_min", "rate_max",
        "job_url",
    ]
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(jobs)

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=jobs.csv"},
    )


@app.get("/jobs/stats")
async def jobs_stats():
    return get_stats()


@app.post("/jobs/{job_id}/dismiss")
async def dismiss(job_id: str):
    if not dismiss_job(job_id):
        raise HTTPException(status_code=404, detail="Job not found")
    return {"ok": True}


@app.get("/runs/latest")
async def latest_run():
    run = get_latest_run()
    if not run:
        raise HTTPException(status_code=404, detail="No runs yet")
    return run


@app.get("/sources")
async def list_sources():
    return get_source_health()


@app.patch("/sources/{name}/toggle")
async def toggle_source_endpoint(name: str, request: Request):
    body = await request.json()
    enabled: bool = body.get("enabled", True)
    if not toggle_source(name, enabled):
        raise HTTPException(status_code=404, detail="Source not found")
    return {"ok": True, "name": name, "enabled": enabled}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(ws)


@app.post("/internal/notify")
async def internal_notify(request: Request):
    secret = request.headers.get("X-Internal-Secret", "")
    if secret != INTERNAL_SECRET:
        raise HTTPException(status_code=403, detail="Forbidden")
    payload = await request.json()
    jobs_new: int = payload.get("jobs_new", 0)
    jobs: list = payload.get("jobs", [])
    await manager.broadcast(
        {
            "type": "new_jobs",
            "count": jobs_new,
            "jobs": jobs,
        }
    )
    return {"ok": True, "broadcast_to": len(manager._connections)}
