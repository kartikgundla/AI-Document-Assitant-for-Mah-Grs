"""Request/response shapes of the API (docs/data-format.md sections 4 and 6).

Responses of ``POST /ask`` are plain dicts built by ``rag.pipeline`` (so ``not_found`` keeps
``"answer": null`` exactly as documented); the models below validate requests and document
the shapes.
"""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field

MAX_QUESTION_CHARS = 1000


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    gr_id: Optional[str] = None
    language: Literal["auto", "mr", "en"] = "auto"


class Box(BaseModel):
    x0: float
    y0: float
    x1: float
    y1: float


class Citation(BaseModel):
    gr_id: str
    gr_number: Optional[str] = None
    page: int
    quote: str
    verified: bool
    highlight: List[Box] = []


class AskResponse(BaseModel):
    status: Literal["ok", "not_found", "error"]
    answer: Optional[str] = None
    language: Optional[str] = None
    citations: List[Citation] = []
    message: Optional[str] = None


class SummarizeRequest(BaseModel):
    gr_id: str = Field(min_length=1, max_length=40)


class SummaryPoint(BaseModel):
    text: str
    page: int


class SummarizeResponse(BaseModel):
    gr_id: str
    points: List[SummaryPoint]