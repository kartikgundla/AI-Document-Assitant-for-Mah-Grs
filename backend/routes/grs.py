"""GR list, details and the PDF itself for the viewer."""

import logging
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

import config   

router = APIRouter()


@router.get("/grs")
def list_grs(request: Request, query: str = "", department: str = "", year: str = "", language: str = ""):
    return request.app.state.grs.search(query=query, department=department, year=year, language=language)


@router.get("/grs/{gr_id}")
def get_gr(gr_id: str, request: Request):
    record = request.app.state.grs.get(gr_id)
    if record is None:
        raise HTTPException(status_code=404, detail="GR not found")
    return record


log = logging.getLogger(__name__)

def _fetch_from_hf(gr_id: str) -> Optional[Path]:
    """pdfs/<gr_id>.pdf from the HF dataset -> data/pdfs/ (kept for next time)."""
    try:
        from huggingface_hub import hf_hub_download
        return Path(hf_hub_download(repo_id=config.HF_DATASET, filename=f"pdfs/{gr_id}.pdf",
                                    repo_type="dataset", token=config.HF_TOKEN or None,
                                    local_dir=config.DATA_DIR))
    except Exception as e:
        log.warning("could not fetch %s from Hugging Face: %s: %s", gr_id, type(e).__name__, e)
        return None

@router.get("/grs/{gr_id}/pdf")
def get_pdf(gr_id: str, request: Request):
    store = request.app.state.grs
    path = store.pdf_path(gr_id)                  # None unless known id + local file exists
    if path is None and gr_id in store:           # known GR, not on this server yet -> HF
        _fetch_from_hf(gr_id)
        path = store.pdf_path(gr_id)              # same safety check again
    if path is None:
        raise HTTPException(status_code=404, detail="PDF not found")
    return FileResponse(path, media_type="application/pdf", filename=f"{gr_id}.pdf",
                        content_disposition_type="inline")