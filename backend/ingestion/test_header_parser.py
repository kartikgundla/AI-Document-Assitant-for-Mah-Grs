import json
import tempfile
import unittest
from pathlib import Path

from .extract import analyse
from .header_parser import parse_gr_header, upsert_gr_register


class HeaderParserTests(unittest.TestCase):
    def test_parses_header_and_normalizes_marathi_date(self):
        text = (
            "सहयोगी प्राध्यापक पदस्थापनेच्या बदलाबाबत\n"
            "महाराष्ट्र शासन\n"
            "शासन निर्णय क्रमांक :-GR/१/भाग-२\n"
            "दिनांक : ०१ जानेवारी, २०१८."
        )

        header = parse_gr_header("gr-1", [text])

        self.assertEqual(header["gr_number"], "GR/१/भाग-२")
        self.assertEqual(header["gr_date"], "2018-01-01")
        self.assertEqual(
            header["subject"],
            "सहयोगी प्राध्यापक पदस्थापनेच्या बदलाबाबत",
        )

    def test_invalid_or_missing_fields_are_not_guessed(self):
        header = parse_gr_header(
            "gr-2",
            ["शासन निर्णय क्रमांक :-GR/२\nदिनांक : ३२ जानेवारी, २०१८."],
        )

        self.assertEqual(header["gr_number"], "GR/२")
        self.assertIsNone(header["gr_date"])
        self.assertIsNone(header["subject"])

    def test_suspect_devanagari_text_is_flagged_for_ocr(self):
        text = " ".join(["\u093fशब्द"] * 3 + ["शब्द"] * 97)

        _, reasons = analyse(text)

        self.assertIn("malformed_devanagari", reasons)

    def test_register_upsert_preserves_existing_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gr_register.json"
            path.write_text(
                json.dumps([{"gr_id": "gr-1", "subject": "existing"}]),
                encoding="utf-8",
            )

            upsert_gr_register(path, [
                {"gr_id": "gr-1", "subject": None, "gr_date": "2018-01-01"},
            ])

            records = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(records, [{
                "gr_id": "gr-1",
                "subject": "existing",
                "gr_date": "2018-01-01",
            }])


if __name__ == "__main__":
    unittest.main()
