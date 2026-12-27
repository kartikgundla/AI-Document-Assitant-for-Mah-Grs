# AI Document Assistant for Maharashtra GRs

Ask questions about Maharashtra Government Resolutions (GRs) in Marathi or English. Answers come from the GR text, with the GR number, page and passage. If the answer is not there, the app says so.

## How it works
Download PDFs → extract page by page (OCR if scanned) → clean and chunk → embed and index (FAISS + BM25) → retrieve → Gemini answers → verify citation → highlight on the PDF.

**Stack:** React + Vite, FastAPI, PyMuPDF, Tesseract, sentence-transformers, FAISS, BM25, Gemini API, pytest.

## Project structure
```
.
├── .github/
│   ├── workflows/            # daily-gr-check.yml, daily-ingest.yml
│   └── pull_request_template.md
├── backend/
│   ├── main.py               # FastAPI app
│   ├── config.py             # paths and environment settings
│   ├── schemas.py            # request/response formats
│   ├── gr_store.py           # GR register and metadata search
│   ├── sync_data.py          # download the latest built data
│   ├── requirements.txt
│   ├── ingestion/            # download, extract, OCR, clean, chunk, embed, index, summarise
│   │   ├── pipeline.py       # ingest pending PDFs
│   │   ├── build_all.py      # rebuild the full index
│   │   └── tools/            # OCR checks and experiments
│   ├── rag/                  # query, retrieve, rerank, prompts, answer, glossary, pipeline
│   ├── routes/               # ask, grs, search, summarize, admin
│   └── verification/         # cite, highlight, confidence
├── frontend/
│   ├── public/               # favicon, mock PDFs
│   ├── src/
│   │   ├── components/       # AnswerCard, ChatPanel, PdfViewer, Sidebar, SettingsModal, BrandMark
│   │   ├── pages/            # HomePage, WorkspacePage
│   │   ├── data/mockGrs.js
│   │   ├── api.js            # backend calls
│   │   └── App.jsx, main.jsx, i18n.js, CSS files
│   ├── package.json
│   └── vite.config.js        # proxies /api to port 8000
├── evaluation/               # questions.json, run_eval.py, results.csv
├── tests/                    # pytest tests
├── docs/                     # architecture, data format, team guide
├── monitor_new_grs.py        # checks the GR site, uploads new PDFs to Hugging Face
├── requirements.txt          # packages for the monitor script
├── gr_metadata.csv
├── download_manifest.csv
├── CONTRIBUTING.md
└── DESIGN.md
```
`data/` (PDFs, pages, index, summaries) is created locally at the repo root and is not committed.

## Requirements
- Python 3.10+
- Node.js (current LTS)
- Git
- Tesseract with the Marathi (`mar`) and English packs (needed to process scanned PDFs)

## Backend
From the repo root:
```bash
cd backend
python -m venv venv
```
Activate it:

| Shell | Command |
|---|---|
| Windows PowerShell | `.\venv\Scripts\Activate.ps1` |
| Windows Git Bash | `source venv/Scripts/activate` |
| Mac / Linux | `source venv/bin/activate` |

```bash
python -m pip install -r requirements.txt
```

Create a file named `.env` in the **repo root**:
```
GEMINI_API_KEY=your_key_here
# optional: turns on /ingest and /admin/reload
# GR_ADMIN_KEY=choose_a_secret
```

Get the data (first time, and whenever you want new GRs):
```bash
python sync_data.py
```
If `GR_ADMIN_KEY` is set, the script also asks a running server to reload, so start the server first in that case.

Start the server:
```bash
uvicorn main:app --reload --port 8000
```
- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/health

The first start takes longer because the embedding model is downloaded.

## Frontend
In a second terminal, from the repo root:
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. Keep the backend running.

## API
| Method | Route | Use |
|---|---|---|
| POST | `/ask` | Cited answer to a question |
| GET | `/grs` | List and filter GRs |
| GET | `/grs/{gr_id}` | GR details |
| GET | `/grs/{gr_id}/pdf` | GR PDF |
| GET | `/search` | Search inside GR text |
| POST | `/summarize` | Page-linked key points |
| POST | `/ingest` | Run ingestion (admin) |
| GET | `/ingest/status` | Ingestion status (admin) |
| POST | `/admin/reload` | Reload data (admin) |

## Building data yourself (optional)
`sync_data.py` is enough for normal use. To process PDFs placed in `data/pdfs/`, run from `backend/`:
```bash
python -m ingestion.pipeline run --limit 3
python -m ingestion.fill_metadata
python -m ingestion.summarise
```

## Tests
From the repo root, with the virtual environment active:
```bash
pytest
```

## Team
| Person | Area |
|---|---|
| Onkar | Data collection, page creation, OCR, GR list and search endpoints |
| Maheshwari | Ingestion pipeline, knowledge base, summaries, evaluation questions |
| Kartik | Question answering (retrieval, Gemini, `/ask`) |
| Shlok | Application, citations, highlighting, verification, frontend |

## Git workflow
Work on a feature branch and merge into `main` through a reviewed pull request. Never commit `.env`, API keys, PDFs or index files.

## Limitations
This is not legal advice. It shows what a GR says, not what you should do.
