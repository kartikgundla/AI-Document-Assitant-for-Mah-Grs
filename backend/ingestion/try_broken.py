import tempfile
from pathlib import Path

from ingestion.extract import ExtractionError, extract_pdf

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    out_dir = tmp / "out"
    bad = tmp / "bad.pdf"
    bad.write_text("this is not a pdf")      # a text file pretending to be a PDF

    try:
        extract_pdf(bad, out_dir=out_dir)
        print("PROBLEM: no error was raised")
    except ExtractionError as e:
        print("OK, clear error:", e)

    left = [p.name for p in out_dir.glob("*")] if out_dir.exists() else []
    print("files left behind:", left)