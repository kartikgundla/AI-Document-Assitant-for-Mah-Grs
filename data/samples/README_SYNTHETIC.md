# Synthetic test data — NOT real Government Resolutions

`synthetic_pages.json` is made-up data for developing and testing the ingestion
pipeline. **None of it is, or is derived from, a real Maharashtra GR.** All GR ids
(`SYNTH0001`–`SYNTH0003`), numbers, dates, amounts and file names are fictional, and
`synthetic/*.pdf` files do not exist.

Format: page records as in `docs/data-format.md` §2, plus the optional fields `words`,
`source_pdf` and `synthetic: true`.

| GR | Page | Content | Tests |
|---|---|---|---|
| SYNTH0001 | 1 | Marathi, with word boxes | bbox union, Marathi cleaning |
| SYNTH0001 | 2 | Marathi clauses, no boxes | missing coordinates |
| SYNTH0001 | 3 | `""` | empty page |
| SYNTH0002 | 1 | English, with word boxes (one deliberately reversed box on "Subject:") | invalid box handling |
| SYNTH0002 | 2 | Long English (~800 words), no boxes | multiple chunks, overlap |
| SYNTH0002 | 3 | `null` text | missing text |
| SYNTH0003 | 1 | Mixed Marathi–English, with word boxes | mixed language |
| SYNTH0003 | 2 | Mixed, no boxes | mixed, missing coordinates |
| SYNTH0003 | 3 | whitespace only | blank page |

Word boxes are a regular synthetic grid (PDF points, origin top-left). They are **not**
coordinates of any real PDF and say nothing about real highlighting accuracy.
