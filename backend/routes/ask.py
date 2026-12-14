"""POST /ask : question in, cited answer out (docs/data-format.md section 4)."""

from fastapi import APIRouter, Request

from schemas import AskRequest

router = APIRouter()


@router.post("/ask")
def ask(body: AskRequest, request: Request):
    # A plain ``def`` endpoint: FastAPI runs it in a worker thread, so the slow model and
    # Gemini calls do not block other requests.
    return request.app.state.pipeline.ask(body.question, gr_id=body.gr_id, language=body.language)