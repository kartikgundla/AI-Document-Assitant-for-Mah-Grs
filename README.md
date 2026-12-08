# AI-Powered-Document-Assitant
Asking questions and getting info Maharashtra GR's

# AI Document Assistant for Maharashtra GRs

Ask questions about Maharashtra Government Resolutions (GRs) in Marathi or English.
Every answer shows the GR number, page and the exact passage it came from, and says
"Information not found in the provided GRs" when the answer isn't there.

## Features
- Question answering from GR text only (RAG with Gemini)
- Page-level citations with the passage highlighted on the PDF
- Marathi OCR for scanned GRs
- Short page-linked summaries
- Evaluation against two baselines (no retrieval, retrieval without citations)

## How it works
Download PDFs -> extract page by page (OCR if scanned) -> clean and chunk ->
embed and index (FAISS + BM25) -> retrieve -> Gemini answers from retrieved text ->
verify citation -> show answer with page and highlight.

## Tech stack
React + Vite, Python + FastAPI, PyMuPDF, Tesseract (Marathi), sentence-transformers,
FAISS, BM25, Gemini API (free tier), pytest.

## Project structure
```
backend/    FastAPI app and pipeline code
frontend/   React app
data/       pdfs/ (not committed), pages.json, index files (not committed)
tests/
docs/
```

## Setup
1. Clone the repo.
2. Backend:
   - `cd backend`
   - `python -m venv venv` and activate it
   - `pip install -r requirements.txt`
3. Install Tesseract with the Marathi language pack (`mar`).
4. Copy `.env.example` to `.env` and add your Gemini API key.
5. Frontend: `cd frontend`, `npm install`, `npm run dev`.
6. Run the backend: `uvicorn main:app --reload`.

## Getting the data
PDFs are not stored in the repo. Run the download script (`backend/download.py`)
to fetch them into `data/pdfs/`, then run the ingestion pipeline to build the index.

## Team
| Person | Area |
|---|---|
| Onkar | Data collection, page creation, OCR |
| Maheshwari | Ingestion pipeline and knowledge base |
| Kartik | AI question answering |
| Shlok | Application development and verification |

## Git workflow
- One feature branch per person, merged into `main` by pull request.
- Never commit `.env`, API keys, PDFs or index files.

## Limitations
Not legal advice. Shows what the GR says and does not tell people what to do.
