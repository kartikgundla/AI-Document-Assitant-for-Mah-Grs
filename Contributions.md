# Team Guide

Read this before you write any code.

## 1. The project in one paragraph
Users ask questions about Maharashtra GRs in Marathi or English. The system answers using only the GR text, shows the GR number and page, highlights the passage on the PDF, and says "not found" when the answer is not there. Details are in `docs/architecture.md` and `docs/data-format.md`.

## 2. Setup (Windows, Git Bash)
1. Install Python 3.10+, Node.js (LTS), Git, and (Person 1 only) Tesseract with the Marathi language.
2. Clone the repo and create your branch (see section 5).
3. Backend:
   ```bash
   cd backend
   python -m venv venv
   source venv/Scripts/activate
   python -m pip install -r requirements.txt
   ```
   Activate the venv every time you open a new terminal. Your prompt should show `(venv)`.
4. Copy `.env.example` to `.env` and add your own Gemini key. Never commit `.env`.
5. Frontend:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
6. After installing a new Python package, run `python -m pip freeze > requirements.txt` and commit it.

## 3. Who owns what

| Person | Name | Work | Main folders |
|---|---|---|---|
| 1 | Onkar | Download, extraction, header parsing, OCR and accuracy tests, dataset register. Endpoints: GR list, search by department/year, PDF page serving | `backend/ingestion/` (download, extract, header_parser, ocr), `backend/routes/grs.py` |
| 2 | Maheshwari | Clean, normalise, chunk, embed, FAISS and BM25 index, summaries, evaluation questions and baselines, rebuild index with fine-tuned model | `backend/ingestion/` (clean, normalise, chunk, embed, build_index, summarise), `evaluation/` |
| 3 | Kartik | RAG, retrieval, cross-language search, Gemini, prompts, context selection, reranking, `/ask` endpoint | `backend/rag/`, `backend/routes/ask.py` |
| 4 | Shlok| Citations, page references, PDF viewer and highlighting, answer verification, confidence and "Not Found" threshold, embedding fine-tuning (Recall@5 report), React frontend, citation reports | `backend/verification/`, `frontend/` |

Rule: edit files in your own folders. If you need a change in someone else's file, ask them or open a pull request that they review.

Shared: OCR accuracy testing (1 + 2), retrieval and embedding testing (2 + 3), answer and citation testing (3 + 4), integration, documentation and the final demo (everyone).

## 4. Agreements everyone must follow
- **Data formats** are defined in `docs/data-format.md`. Do not change a field name without telling the team and updating that file in the same pull request.
- **Page numbers start at 1** and match the PDF viewer.
- **A chunk never crosses a page.** Every chunk keeps `gr_id` and `page`.
- **Function contracts between modules** (agree on day 1, then keep stable):
  - Person 4 provides `verify(answer, quote, gr_id, page)`, which says whether the quote is on the page.
  - Person 4 provides `highlight(gr_id, page, quote)`, which returns the highlight boxes.
  - Person 3's `/ask` calls both before it returns a response.
  - Model names, paths and thresholds live in `backend/config.py`, never hard-coded.
- **Gemini answers in JSON only**, and answers are cached to stay within the free tier.
- **No secrets, PDFs or index files in Git.** Check `git status` before every commit.

## 5. Git workflow
1. Branches: `feature/ingestion-extract` (P1), `feature/ingestion-index` (P2), `feature/rag` (P3), `feature/app` (P4). Make more small branches named `feature/<what>` if you like.
2. Get the latest `main` before you start work each day:
   ```bash
   git checkout main
   git pull
   git checkout your-branch
   git merge main
   ```
3. Commit small and often, with clear messages, for example `Add page-wise extraction`.
4. Push your branch and open a pull request into `main`.
5. At least one teammate reviews each pull request. Do not merge your own without a review.
6. Before committing, run `git add -n .` and check that nothing from `venv/`, `node_modules/`, `.env`, `data/pdfs/` or index files appears.
7. If a key is committed by mistake, create a new key right away. Deleting the file is not enough.

## 6. Definition of done (for any task)
- It runs on a fresh clone using the README steps.
- It follows `docs/data-format.md`.
- It has at least one test in `tests/`, or a short note on how you checked it.
- It handles empty, missing or bad input without crashing.
- The pull request is reviewed and merged.

## 7. One-month plan

| Week | Goal |
|---|---|
| 1 | Learn the new tools by building one GR end to end, even if rough: PDF to pages, index, question, answer with a page. Test Marathi OCR and the embedding model early. Person 1 has 5 to 10 extracted GRs ready for the team. |
| 2 | Download about 50 GRs, run the full ingestion, build the real index, start the real UI. |
| 3 | Verification, highlighting, summaries, `/ask` connected end to end. Write the 30+ test questions. |
| 4 | Evaluation counts, fixes, testing with people outside the team, documentation and demo. |

Rule: always keep a working version. Add features only on top of something that already runs. Fine-tuning and reranking are stretch tasks, so do them only after the basic flow works.

## 8. Weekly checkpoint
Once a week, everyone meets and runs one question from start to finish. Each person says what is done, what is blocked, and what they need from someone else. Fix blockers the same week.

## 9. If you are stuck
1. Check `docs/` and this file.
2. Ask in the team chat with the error message and what you tried.
3. If a task is taking more than two days longer than expected, tell the team so the work can be rebalanced.

## 10. Out of scope
Training an LLM from scratch, other departments (for now), legal advice, and user uploads (optional, only if time remains).
