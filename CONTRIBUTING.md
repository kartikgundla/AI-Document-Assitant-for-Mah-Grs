# Contributing

How we work together on this project. Read it before you write any code.

## 1. The project in one paragraph
Users ask questions about Maharashtra GRs in Marathi or English. The system answers using only the GR text, shows the GR number and page, highlights the passage on the PDF, and says "not found" when the answer is not there. New GRs are collected and ingested automatically every day. Details are in `docs/architecture.md` and `docs/data-format.md`.

## 2. Setup (Windows)
1. Install Python 3.12 (the CI uses it), Node.js (LTS) and Git. Install Tesseract with the `mar` and `eng` language data only if you run OCR on your own machine. The CI installs it by itself.
2. Clone the repo and create a branch (see section 5).
3. Backend:
   ```bash
   cd backend
   python -m venv venv
   source venv/Scripts/activate        # Git Bash
   # .\venv\Scripts\Activate.ps1       # PowerShell
   python -m pip install -r requirements.txt
   ```
   Activate the venv every time you open a new terminal. Your prompt should show `(venv)`.
4. Create a file named `.env` in the repo root. Never commit it. The backend reads these settings:
   - `GEMINI_API_KEY`: your own Gemini key.
   - `GR_ADMIN_KEY`: a secret of your choice. Without it, `POST /admin/reload` and `POST /ingest` are switched off.
   - `HF_TOKEN`: only needed if the Hugging Face dataset is private.
5. Run the backend from `backend/`: `uvicorn main:app --reload --port 8000`
6. Frontend:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
7. After installing a new Python package, run `python -m pip freeze > requirements.txt` and commit it.

## 3. Where the data lives
`data/` is git-ignored. PDFs, indexes and extracted pages never go in this repo.

- **PDFs:** in the Hugging Face dataset `Onkar1809/maharashtra-gr-dataset`. The monitor workflow uploads new GRs there.
- **Ingest results** (pages, index, embedding cache, register, state, report, summaries): built every day by the **Daily GR Ingest** workflow and published as the release asset `ingest-data.tar.gz` under the tag `ingest-latest`.
- **On your machine or the server:** from `backend/`, run `python sync_data.py` to pull the latest results, then call `POST /admin/reload` so the running API picks them up.

## 4. Who owns what
Owner means: you are the first reviewer of changes in these files, and you answer questions about them.

| Area | Owner | Folders and files |
|---|---|---|
| Data collection: GR monitor, Hugging Face dataset | Onkar | `monitor_new_grs.py`, `.github/workflows/daily-gr-check.yml`, `download_manifest.csv` |
| Extraction and OCR, register, ingest and admin routes, daily ingest workflow,  verification, frontend | Shlok | `backend/ingestion/` (extract, ocr, register), `backend/routes/admin.py`, `backend/verification/`, `.github/workflows/daily-ingest.yml`, `frontend/` |
| Cleaning, chunking, embedding, index, pipeline runner, evaluation questions | Mahi | `backend/ingestion/` (clean, normalise, chunk, embed, build_index, build_all, pipeline, summarise), `evaluation/` (shared with Kartik) |
| RAG, `/ask`, GR list and search, metadata parsing, data sync | Kartik | `backend/rag/`, `backend/routes/ask.py`, `backend/routes/grs.py`, `backend/ingestion/header_parser.py`, `backend/sync_data.py` |

Rule: edit files in your own areas. If you need a change in someone else's file, ask them or open a pull request that they review.

Shared: testing across areas, integration, documentation and the final demo (everyone).

## 5. Agreements everyone must follow
- **Data formats** are defined in `docs/data-format.md`. Do not change a field name without telling the team and updating that file in the same pull request.
- **A GR's id is its 18-digit code.** It is the PDF file name, the name of its raw pages file, the prefix of every chunk id and the key in the register.
- **Page numbers start at 1** and match the PDF viewer.
- **A chunk never crosses a page.** Every chunk keeps `gr_id` and `page`.
- **Contracts between modules** (keep them stable, tell the team before changing):
  - `extract_pdf(pdf, out_dir, force)` in `ingestion/extract.py` returns `(path, note)`. It skips a PDF whose pages file already exists unless `force=True`, and raises `ExtractionError` on failure without leaving a file.
  - `run_once(limit, retry_failed, pdf_dir, data_dir, ...)` in `ingestion/pipeline.py` is the one function that runs ingestion. The command line (`python -m ingestion.pipeline run`) and `POST /ingest` both call it.
  - `build_all(raw_dir, index_dir, embedder)` in `ingestion/build_all.py` rebuilds the index and returns a summary dict.
  - `add_or_update(gr_id, meta)` in `ingestion/register.py` is the only way to write `gr_register.json`.
  - `POST /admin/reload`, `POST /ingest` and `GET /ingest/status` are protected by `GR_ADMIN_KEY`.
  - `/ask` runs verification and builds the highlight boxes before it returns an answer.
  - Model names, paths and thresholds live in `backend/config.py`, never hard-coded.
- **Gemini answers in JSON only**, and answers are cached to stay within the free tier.
- **No secrets, PDFs or index files in Git.** Check `git status` before every commit.

## 6. Git workflow
1. One branch per task, named `feature/<what>`.
2. Get the latest `main` before you start work each day:
   ```bash
   git checkout main
   git pull
   git checkout your-branch
   git merge main
   ```
3. Commit small and often. Message format: `area: what and why`, for example `chunk: do not split after the abbreviation दि.`
4. Push your branch and open a pull request into `main`. The description answers four questions: what changed, why, how you tested it (the command and what you saw), and what the reviewer should check.
5. At least one teammate reviews each pull request. Do not merge your own without a review.
6. Before committing, run `git add -n .` and check that nothing from `venv/`, `node_modules/`, `.env` or `data/` appears.
7. If a key is committed by mistake, create a new key right away. Deleting the file is not enough.
8. **Workflow files (`.github/workflows/`) run from `main` on a schedule, so a broken one fails every day.** Test a workflow change with "Run workflow" on your branch before merging it.

## 7. Definition of done (for any task)
- It runs on a fresh clone using the README steps.
- It follows docs/data-format.md.
- It has at least one test in tests/, or a short note on how you checked it.
- It handles empty, missing or bad input without crashing.
- The pull request is reviewed and merged.

## 8. One-month plan

| Week | Goal |
|---|---|
| 1 | Learn the new tools by building one GR end to end, even if rough: PDF to pages, index, question, answer with a page. Test Marathi OCR and the embedding model early. Person 1 has 5 to 10 extracted GRs ready for the team. |
| 2 | Download about 50 GRs, run the full ingestion, build the real index, start the real UI. |
| 3 | Verification, highlighting, summaries, `/ask` connected end to end. Write the 30+ test questions. |
| 4 | Evaluation counts, fixes, testing with people outside the team, documentation and demo. |

## 9. Weekly checkpoint
Once a week, everyone meets and runs one question from start to finish. Each person says what is done, what is blocked, and what they need from someone else. Fix blockers the same week.

## 10. If you are stuck
1. Check `docs/` and this file.
2. Ask in the team chat with the error message and what you tried.
3. If a task is taking more than two days longer than expected, tell the team so the work can be rebalanced.

## 11. Out of scope
Training an LLM from scratch, other departments (for now), legal advice, and user uploads (optional, only if time remains).