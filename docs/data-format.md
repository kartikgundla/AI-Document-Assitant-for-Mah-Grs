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

Optional fields (additive; the ingestion code ignores them when absent):
```json
{
  "source_pdf": "data/pdfs/202401011234567890.pdf",
  "words": [
    { "text": "शासन", "x0": 72.0, "y0": 100.2, "x1": 110.5, "y1": 112.0 }
  ]
}
```
- `source_pdf`: file name or path of the PDF (`pdf_path` is also accepted). Copied to every chunk.
- `words`: word-level boxes **in reading order**, same units and origin as the highlight boxes
  (PDF points, origin top-left, see section 4). PyMuPDF `page.get_text("words")` tuples convert with
  `ingestion.bbox.words_from_pymupdf`. OCR (Tesseract) boxes are in pixels and must be converted to
  points (`pt = px * 72 / dpi`) before they are put here.
- `text` may be `null` or empty for a blank page; no chunk is produced for it.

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

Optional fields added to the chunk record (additive; existing consumers can ignore them):
```json
{
  "bbox": { "x0": 72.0, "y0": 100.2, "x1": 410.2, "y1": 160.0 },
  "bbox_xywh": { "page": 3, "x": 72.0, "y": 100.2, "width": 338.2, "height": 59.8 },
  "source_pdf": "data/pdfs/202401011234567890.pdf"
}
```
- `bbox`: **canonical** box. Union of the `words` boxes located inside the chunk, in PDF points with
  the origin at the top left (`x0,y0,x1,y1`, as in section 4). It is `null` when no valid word boxes
  were supplied. It is one rectangle around the whole chunk (coarse); exact quote highlighting is
  still `highlight()`'s job. Never invented. Unchanged; backend modules keep using this.
- `bbox_xywh`: **frontend** form of the same box, for jumping to the page and position:
  `{ "page", "x", "y", "width", "height" }`. `page` is one-based (same as the chunk's `page` and the
  PDF viewer). It is computed from `bbox` with `ingestion.bbox.to_xywh` (`x=x0`, `y=y0`,
  `width=x1-x0`, `height=y1-y0`), so the two always agree, and it is `null` exactly when `bbox` is
  `null`. Chunk records and search results made before this field existed have no `bbox_xywh`
  (search results return it as `null`); rebuild the index to get it.
- **Coordinate system (both boxes):** PDF points (1 pt = 1/72 inch), origin at the **top-left** of the
  page, x grows right, y grows **down**. These are the units of PyMuPDF and of pdf.js
  `page.getViewport({ scale: 1 })`. To draw on a rendered page, multiply by
  `renderedPageWidth / pageWidthInPoints` (take the page size from the viewer; chunk records do not
  store it). Do not use the PDF-native bottom-left origin.
- Which field to read: the frontend uses `bbox_xywh` (`{page,x,y,width,height}`); the keys tell the
  two formats apart (`x0/y0/x1/y1` vs `x/y/width/height`), so they cannot be confused.
- `source_pdf`: copied from the page record, else `null`.
- `chunk_id` is `{gr_id}_p{page}_c{n}`, `n` counting from 1 within the page. It depends only on
  gr_id, page and position, so it is the same on every run for the same input and chunk settings.
- `text`, `char_start` and `char_end` refer to the **prepared** page text: raw page text after
  `ingestion.normalise.prepare_text` (clean whitespace and control characters, then Unicode NFC).
  `char_end` is exclusive and `page_prepared[char_start:char_end] == text`. Apply the same
  `prepare_text` to a page (and to a quote) before matching one against the other.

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