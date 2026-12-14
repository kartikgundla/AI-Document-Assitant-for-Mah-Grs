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
gr-assistant/
├── README.md
├── .gitignore
├── .env.example
├── backend/
│   ├── main.py                  # FastAPI app
│   ├── config.py                # paths, env settings, model names
│   ├── requirements.txt
│   ├── schemas.py               # shared data formats
│   ├── ingestion/
│   │   ├── download.py          # download GR PDFs
│   │   ├── extract.py           # PyMuPDF, page records
│   │   ├── header_parser.py     # GR number, date, department
│   │   ├── ocr.py               # Tesseract (Marathi)
│   │   ├── clean.py
│   │   ├── normalise.py         # Marathi Unicode
│   │   ├── chunk.py
│   │   ├── embed.py
│   │   ├── build_index.py       # FAISS + BM25
│   │   └── summarise.py
│   ├── rag/
│   │   ├── retrieve.py
│   │   ├── rerank.py
│   │   ├── prompts.py
│   │   ├── answer.py            # Gemini call
│   │   └── pipeline.py          # question -> answer + quote
│   ├── verification/
│   │   ├── cite.py              # quote check, citations
│   │   ├── highlight.py         # PyMuPDF boxes
│   │   └── confidence.py        # "not found" threshold
│   └── routes/
│       ├── ask.py               # POST /ask
│       ├── grs.py               # GR list, search, PDF pages
│       └── summarize.py
├── frontend/
│   └── src/
│       ├── components/          # AnswerCard, PdfViewer
│       ├── pages/
│       └── api.js
├── data/
│   ├── samples/                 # 2-3 small GRs (committed)
│   ├── pdfs/                    # not committed
│   ├── pages/                   # not committed (pages.json)
│   └── index/                   # not committed (FAISS + BM25 files)
├── evaluation/
│   ├── questions.json
│   ├── run_eval.py              # runs the 3 systems
│   └── results/
├── tests/
│   ├── test_extract.py
│   ├── test_ocr.py
│   ├── test_retrieve.py
│   └── test_cite.py
└── docs/
    ├── architecture.md
    ├── data-format.md           # page record and /ask response format
    └── team-guide.md            # responsibilities, agreements, plan
```

## Setup
1. Install Python 3.10+, Node.js (LTS), Git and Tesseract (with the Marathi language, `mar`).
2. Clone the repo.
3. Backend (Windows Git Bash):
   ```bash
   cd backend
   python -m venv venv
   source venv/Scripts/activate
   python -m pip install -r requirements.txt
   ```
   On Mac or Linux, activate with `source venv/bin/activate`.
4. Copy `.env.example` to `.env` and add your Gemini API key.
5. Run the backend from `backend/`:
   ```bash
   uvicorn main:app --reload
   ```
   API docs open at `http://localhost:8000/docs`.
6. Frontend, in a second terminal:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   The app opens at `http://localhost:5173`.

## Ingestion pipeline: clean, chunk, embed, index (Person 2)
Run these from the repository root with the venv active.

```bash
python -m pip install -r backend/requirements.txt
python -m pytest                      # all tests; no PDFs, API keys or model download needed
RUN_MODEL_TESTS=1 python -m pytest -m requires_model   # optional: downloads multilingual-e5-base (~1 GB)
```

Build an index from the **synthetic** sample pages (offline, uses a lexical stand-in embedder, so it
checks the plumbing only and says nothing about real retrieval quality):
```bash
cd backend
python -m ingestion.run_pipeline --pages ../data/samples/synthetic_pages.json \
    --out ../data/index_synthetic --embedder hashing --query "Test Department sample"
```
With real page records, drop `--embedder hashing` (uses `intfloat/multilingual-e5-base`, downloaded on
first use) and use the default paths from `backend/config.py`:
```bash
cd backend
python -m ingestion.run_pipeline          # reads data/pages/pages.json, writes data/index/
```
From Python: `ingestion.run_pipeline.ingest_pages(pages, index_dir)`, then
`ingestion.build_index.load_index(index_dir).search("question", embedder, top_k=5)`.
Page and chunk formats are in `docs/data-format.md`; the synthetic data is described in
`data/samples/README_SYNTHETIC.md`.

## Getting the data
PDFs are not stored in the repo. Run the download script (`backend/ingestion/download.py`)
to fetch them into `data/pdfs/`, then run the ingestion pipeline to build the index.
A few small sample GRs are in `data/samples/` for quick testing.

## Team
| Person | Area |
|---|---|
| Onkar | Data collection, page creation, OCR, GR list and search endpoints |
| Maheshwari | Ingestion pipeline and knowledge base, summaries, evaluation questions |
| Kartik | AI question answering (retrieval, Gemini, `/ask`) |
| Shlok | Application, citations, highlighting, verification, frontend |

Full responsibilities, agreements and the plan are in [docs/team-guide.md](docs/team-guide.md).

## Git workflow
- One feature branch per person, merged into `main` by reviewed pull request.
- Never commit `.env`, API keys, PDFs or index files.

## Limitations
Not legal advice. Shows what the GR says and does not tell people what to do.
