"""Admin routes: run the ingestion pipeline and reload the data the server keeps in memory.

    POST /ingest           start Mahi's pipeline (run_once) in the background
    GET  /ingest/status    is it running? how did the last run end?
    POST /admin/reload     re-read register, pages and index from disk (no restart needed)

Every route needs the header  X-Admin-Key: <GR_ADMIN_KEY from .env>.
If GR_ADMIN_KEY is empty the routes are switched off (503) instead of being open to everyone.

Typical flow after new GRs arrive:  POST /ingest  ->  wait for /ingest/status  ->  POST /admin/reload
(or  POST /ingest?reload=true  to reload automatically when the ingest finished OK).
"""
from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request

import config
from ingestion.pipeline import run_once

router = APIRouter()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_ingest_state() -> dict:
    """The status that GET /ingest/status shows. main.py puts one of these on app.state."""
    return {"running": False, "started": None, "finished": None, "error": None, "result": None}


def require_admin(x_admin_key: Optional[str] = Header(default=None)) -> None:
    """Dependency: lets a request through only if it carries the right secret header."""
    expected = config.ADMIN_KEY
    if not expected:
        raise HTTPException(status_code=503, detail="Admin routes are off: set GR_ADMIN_KEY in .env")
    # compare_digest takes the same time however many characters match, so the key cannot be guessed
    # one character at a time by measuring response times.
    if not x_admin_key or not secrets.compare_digest(x_admin_key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Missing or wrong X-Admin-Key header")


def _reload(app) -> dict:
    """Run app.state.load_state() once at a time. Raises HTTPException if it cannot."""
    lock = app.state.reload_lock
    if not lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A reload is already running")
    try:
        return app.state.load_state()
    except Exception as e:
        # load_state only swaps the data in after EVERYTHING loaded, so the old data still serves.
        raise HTTPException(status_code=500,
                            detail=f"Reload failed, the old data is still being served: {type(e).__name__}: {e}")
    finally:
        lock.release()


@router.post("/admin/reload", dependencies=[Depends(require_admin)])
def reload_state(request: Request):
    counts = _reload(request.app)
    return {"status": "ok", "time": _now(), **counts}


def _run_ingest(app, limit: Optional[int], retry_failed: bool, reload_after: bool) -> None:
    """Runs in a worker thread, after the HTTP response was already sent."""
    st = app.state.ingest
    try:
        result = run_once(limit=limit, retry_failed=retry_failed)
        st["result"] = json.loads(json.dumps(result, default=str))     # make sure it is plain JSON
        if reload_after and result.get("status") == "ok":
            try:
                _reload(app)
            except HTTPException as e:
                st["error"] = f"ingest finished, but the reload failed: {e.detail}"
    except Exception as e:                                              # a real crash, not a failed GR
        st["error"] = f"{type(e).__name__}: {e}"
    finally:
        st["running"] = False
        st["finished"] = _now()


@router.post("/ingest", status_code=202, dependencies=[Depends(require_admin)])
def start_ingest(request: Request, background: BackgroundTasks, limit: Optional[int] = None,
                 retry_failed: bool = False, reload: bool = False):
    app = request.app
    with app.state.ingest_lock:                 # check-and-set must be one step, or two requests could both start
        st = app.state.ingest
        if st["running"]:
            raise HTTPException(status_code=409, detail="An ingest is already running")
        st.update(running=True, started=_now(), finished=None, error=None, result=None)
    background.add_task(_run_ingest, app, limit, retry_failed, reload)
    return {"status": "started", "started": st["started"]}


@router.get("/ingest/status", dependencies=[Depends(require_admin)])
def ingest_status(request: Request):
    return dict(request.app.state.ingest)