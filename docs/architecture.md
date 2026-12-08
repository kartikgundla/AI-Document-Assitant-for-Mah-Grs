# Architecture

## Goal
Answer questions about Maharashtra GRs (Marathi and English) with a verifiable
page and passage, and say "not found" when the GR doesn't contain the answer.

## Two pipelines
The system has an **ingestion pipeline** (runs once, offline) and a
**query pipeline** (runs on every question). They meet at the saved index.

### 1. Ingestion pipeline (PDFs to searchable index)
```mermaid
flowchart LR
  A[Download PDFs] --> B[Extract page text]
  B --> C{Page readable?}
  C -- yes --> E[Page records]
  C -- no --> D[Tesseract OCR]
  D --> E
  E --> F[Clean + normalise]
  F --> G[Chunk]
  G --> H[Embed]
  H --> I[FAISS + BM25 index]
```

| Step | Module | Owner |
|---|---|---|
| Download, extract, header parsing, OCR | `backend/ingestion/` | Person 1 |
| Clean, normalise, chunk, embed, index, summaries | `backend/ingestion/` | Person 2 |

### 2. Query pipeline (question to cited answer)
```mermaid
flowchart LR
  Q[User question] --> R[Retrieve + rerank]
  R --> P[Prompt Gemini with chunks]
  P --> A[Answer + page + quote]
  A --> V[Verify quote on page]
  V --> H[Highlight boxes]
  H --> U[Frontend shows answer]
```

| Step | Module | Owner |
|---|---|---|
| Retrieve, rerank, prompt, answer | `backend/rag/` | Person 3 |
| Cite, verify, highlight, confidence | `backend/verification/` | Person 4 |
| API and frontend | `backend/routes/`, `frontend/` | Person 4 |

## Components
- **PDF store:** original PDFs in `data/pdfs/`, served by the backend for the viewer.
- **Page store:** `data/pages/pages.json` (one record per page).
- **Index:** FAISS vectors and BM25 index in `data/index/`.
- **LLM:** Gemini API (free tier), used only to write answers and summaries.
- **Embeddings:** a multilingual sentence-transformers model, run locally.

## Key rules
1. The LLM answers **only** from retrieved text.
2. Every chunk keeps its `gr_id` and `page`.
3. A citation is valid only if the quote appears on the cited page.
4. If evidence is weak, return "not found".
5. Gemini answers are cached, to stay within the free tier.

## Decisions (fill in as we decide)
| Decision | Choice | Date |
|---|---|---|
| Department | TBD | |
| Embedding model | TBD | |
| Chunk size | TBD | |
| Search | FAISS + BM25 | |

## Out of scope
Training an LLM, other departments, legal advice.