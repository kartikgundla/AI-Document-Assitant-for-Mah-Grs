"""POST /summarize : page-linked key points (docs/data-format.md section 6)."""

import logging

from fastapi import APIRouter, HTTPException, Request

import config
from ingestion.summarise import get_or_create_summary
from schemas import SummarizeRequest

router = APIRouter()
log = logging.getLogger(__name__)


@router.post("/summarize")
def summarize(body: SummarizeRequest, request: Request):
    state = request.app.state
    if body.gr_id not in state.grs:
        return {"gr_id": body.gr_id, "points": []}
    try:
        return get_or_create_summary(body.gr_id, state.pages, state.llm, config.SUMMARIES_DIR)
    except Exception:
        log.exception("summary failed")
        raise HTTPException(status_code=503, detail="The summary service is unavailable right now.")