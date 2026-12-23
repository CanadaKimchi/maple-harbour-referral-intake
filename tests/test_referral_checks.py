from io import BytesIO
from pathlib import Path
import re
import unittest

from pypdf import PdfWriter

from referral_checks import evaluate, read_pdf


PROJECT = Path(__file__).resolve().parents[1]
FIXTURES = PROJECT / "fixtures"
if not FIXTURES.is_dir():
    FIXTURES = PROJECT.parent / "referral-fixtures"
AVERY = "DEMO-MH-0107"
RILEY = "DEMO-MH-0108"


def load(name, document_id=1):
    return {"id": document_id, "name": name, "pages": read_pdf((FIXTURES / name).read_bytes())}


class ReferralChecksTests(unittest.TestCase):
    def test_complete_packet_cites_actual_source_text(self):
        packet = load("01-complete-referral.pdf")
        results = evaluate([packet], AVERY)
        self.assertEqual(len(results), 6)
        for row in results:
            self.assertEqual(row["state"], "present", row)
            for item in row["evidence"]:
                self.assertEqual(item["document_id"], 1)
                self.assertIn(item["quote"], packet["pages"][item["page"] - 1]["text"])

    def test_cover_claim_does_not_count_and_follow_up_supplies_evidence(self):
        packet = load("02-referral-missing-ecg.pdf")
        results = {row["key"]: row for row in evaluate([packet], AVERY)}
        self.assertEqual(results["ecg"]["state"], "missing")
        follow_up = load("04-ecg-follow-up.pdf", document_id=2)
        results = {row["key"]: row for row in evaluate([packet, follow_up], AVERY)}
        self.assertEqual(results["ecg"]["state"], "present")
        self.assertEqual(results["ecg"]["evidence"][0]["document_id"], 2)
        self.assertEqual(results["ecg"]["evidence"][0]["page"], 1)

    def test_scan_is_review_and_does_not_invalidate_other_evidence(self):
        packet = load("03-referral-unreadable-attachment.pdf")
        self.assertTrue(packet["pages"][-1]["unreadable"])
        results = {row["key"]: row for row in evaluate([packet], RILEY)}
        self.assertEqual(results["ecg"]["state"], "review")
        self.assertEqual(results["ecg"]["evidence"][0]["page"], 5)
        self.assertEqual(results["echocardiogram"]["state"], "present")

    def test_wrong_patient_follow_up_requires_review(self):
        results = {row["key"]: row for row in evaluate([load("04-ecg-follow-up.pdf")], RILEY)}
        self.assertEqual(results["ecg"]["state"], "review")
        self.assertIn("patient chart ID", results["ecg"]["detail"])

    def test_missing_lab_result_is_detected(self):
        packet = load("01-complete-referral.pdf")
        labs = packet["pages"][3]
        labs["text"], count = re.subn(
            r"^Ferritin[ \t\n]+110\b", "Ferritin Pending", labs["text"], flags=re.MULTILINE,
        )
        self.assertEqual(count, 1)
        results = {row["key"]: row for row in evaluate([packet], AVERY)}
        self.assertEqual(results["bloodwork"]["state"], "missing")
        self.assertIn("ferritin", results["bloodwork"]["detail"])

    def test_unacceptable_documents_are_rejected(self):
        with self.assertRaises(ValueError):
            read_pdf(b"not a PDF")
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        writer.encrypt("test-only")
        buffer = BytesIO()
        writer.write(buffer)
        with self.assertRaisesRegex(ValueError, "Password-protected"):
            read_pdf(buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
