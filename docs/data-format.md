# Data Formats

All modules must follow these. Change them only after telling the whole team.

## 1. GR metadata (`data/gr_register.json`)
```json
{
  "gr_id": "202401011234567890",
  "gr_number": "...",
  "gr_date": "2024-01-01",
  "department": "...",
  "subject": "...",
  "language": "mr",
  "num_pages": 6,
  "pdf_path": "data/pdfs/202401011234567890.pdf",
  "source_url": "..."
}
```

## 2. Page record (`data/pages/pages.json`)
One record per page. Pages are numbered from **1**, matching the PDF viewer.
```json
{
  "gr_id": "202401011234567890",
  "page": 3,
  "text": "Extracted page text...",
  "source": "text",
  "language": "mr",
  "ocr_confidence": null
}
```
- `source` is `"text"` (PyMuPDF) or `"ocr"` (Tesseract).
- `ocr_confidence` is a number for OCR pages and `null` otherwise.
- `gr_id`, `page`, `text`, and `source` are required for every page record.

## 3. Chunk record
```json
{
  "chunk_id": "202401011234567890_p3_c1",
  "gr_id": "202401011234567890",
  "page": 3,
  "text": "Chunk text...",
  "char_start": 0,
  "char_end": 812
}
```
A chunk never crosses a page boundary, so every chunk has exactly one page.

## 4. `POST /ask`
Request:
```json
{ "question": "...", "gr_id": null, "language": "auto" }
```
- `gr_id` is optional and limits the search to one GR.

Response when found:
```json
{
  "status": "ok",
  "answer": "...",
  "language": "mr",
  "citations": [
    {
      "gr_id": "202401011234567890",
      "gr_number": "...",
      "page": 3,
      "quote": "Exact words from the page",
      "verified": true,
      "highlight": [
        { "x0": 72.0, "y0": 310.5, "x1": 410.2, "y1": 328.0 }
      ]
    }
  ]
}
```
Response when the answer is absent:
```json
{ "status": "not_found", "answer": null, "citations": [] }
```
Response on error:
```json
{ "status": "error", "message": "Readable explanation" }
```
- Highlight boxes are in PDF points, from PyMuPDF, with the origin at the top left.
- `verified` is `true` only if the quote was found on the cited page.

## 5. Gemini output (internal)
Gemini must return JSON only:
```json
{ "found": true, "answer": "...", "gr_id": "...", "page": 3, "quote": "..." }
```
or `{ "found": false }`. Anything else is treated as an error and retried once.

## 6. `POST /summarize`
```json
{
  "gr_id": "202401011234567890",
  "points": [
    { "text": "Key point", "page": 2 }
  ]
}
```

## 7. Evaluation question (`evaluation/questions.json`)
```json
{
  "id": "q001",
  "question": "...",
  "language": "mr",
  "answerable": true,
  "expected_answer": "...",
  "gr_id": "...",
  "page": 3
}
```
For unanswerable questions, set `"answerable": false` and leave the answer fields `null`.

## Naming rules
- File names: `snake_case`. IDs: the GR id from the source, as a string.
- Dates: `YYYY-MM-DD`. Encoding: UTF-8 everywhere.
- Never change a field name without a pull request that updates this file.