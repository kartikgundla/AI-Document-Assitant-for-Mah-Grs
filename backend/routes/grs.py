"""GR list, details and the PDF itself for the viewer."""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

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


@router.get("/grs/{gr_id}/pdf")
def get_pdf(gr_id: str, request: Request):
    path = request.app.state.grs.pdf_path(gr_id)  # None unless a known id with an existing file
    if path is None:
        raise HTTPException(status_code=404, detail="PDF not found")
    return FileResponse(path, media_type="application/pdf", filename=f"{gr_id}.pdf", content_disposition_type="inline")