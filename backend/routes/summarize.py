"""POST /summarize : page-linked key points (docs/data-format.md section 6).

The points are made ahead of time by ``python -m ingestion.summarise`` (extractive: every
point is a real sentence from a real page) and read from ``data/summaries.json``.
"""

from fastapi import APIRouter, Request

from schemas import SummarizeRequest

router = APIRouter()


@router.post("/summarize")
def summarize(body: SummarizeRequest, request: Request):
    return request.app.state.summaries.get(body.gr_id, {"gr_id": body.gr_id, "points": []})