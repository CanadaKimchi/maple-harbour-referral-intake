"""Deterministic extraction for the synthetic referral demo."""

from datetime import date
from io import BytesIO
import re

from pypdf import PdfReader
from pypdf.errors import PyPdfError


MAX_PDF_BYTES = 10 * 1024 * 1024
MAX_PDF_PAGES = 30
DATE = r"\b\d{4}-\d{2}-\d{2}\b"
CHART = re.compile(r"^DEMO CHART ID[ \t]*\n[ \t]*([\w-]+)", re.IGNORECASE | re.MULTILINE)

REQUIREMENTS = (
    ("referral", "Outpatient referral", "Outpatient referral"),
    ("examination", "Examination report", "Clinical examination report"),
    ("medications", "Current medication list", "Clinical examination report"),
    ("echocardiogram", "Echocardiogram report", "Echocardiogram report"),
    ("bloodwork", "Bloodwork results", "Laboratory results"),
    ("ecg", "12-lead ECG report", "12-lead ECG report"),
)

LAB_GROUPS = {
    "electrolytes": r"(?:sodium|potassium|electrolytes)(?: \(electrolytes\))?",
    "creatinine": r"creatinine",
    "liver function tests": r"(?:alt|alp|ast|total bilirubin|liver function tests)(?: \(liver tests\))?",
    "ferritin": r"ferritin",
    "CBC": r"(?:hemoglobin|wbc|platelets|cbc)(?: \(cbc\))?",
    "TSH": r"tsh",
    "NT-proBNP": r"nt[ -]?probnp",
}


def read_pdf(data: bytes) -> list[dict]:
    if not data.startswith(b"%PDF-") or len(data) > MAX_PDF_BYTES:
        raise ValueError("Choose a PDF file of 10 MB or less.")

    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("Password-protected PDFs are not supported.")
        if not 1 <= len(reader.pages) <= MAX_PDF_PAGES:
            raise ValueError("Choose a PDF with 1 to 30 pages.")

        pages = []
        for number, page in enumerate(reader.pages, 1):
            content = (page.extract_text() or "").strip()
            is_scan = "image from the inbound fax packet" in content.casefold()
            unreadable = len(content.split()) < 12 or is_scan
            pages.append({"number": number, "text": content, "unreadable": unreadable})
        return pages
    except (PyPdfError, OSError, KeyError, IndexError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("This PDF could not be read.") from exc


def _field(text: str, label: str) -> str:
    match = re.search(rf"^{re.escape(label)}[ \t]*\n([^\n]+)", text, re.IGNORECASE | re.MULTILINE)
    return match.group(1).strip() if match else ""


def _valid_date(text: str) -> str:
    for match in re.findall(DATE, text):
        try:
            date.fromisoformat(match)
        except ValueError:
            continue
        return match
    return ""


def _evidence(document_id, page, quote):
    return {"document_id": document_id, "page": page["number"], "quote": quote}


def _matches_title(text: str, heading: str) -> str:
    # The sender's attachment list is a claim, not evidence from a report.
    header, _, _ = text.partition("\nPATIENT\n")
    return next((line for line in header.splitlines() if line.casefold() == heading.casefold()), "")


def _check_page(key: str, text: str) -> tuple[str, str]:
    """Return a source quote and any reason that it still needs review."""
    if key == "referral":
        fields = ("PATIENT", "DATE OF BIRTH", "PATIENT PHONE", "REFERRING PHYSICIAN", "CLINIC PHONE", "REASON FOR REFERRAL")
        missing = [label.lower() for label in fields if not _field(text, label)]
        if not _valid_date(_field(text, "SIGNED")):
            missing.append("referral date")
        return "", f"Check referral details for {', '.join(missing)}." if missing else ""

    if key == "medications":
        heading = "CURRENT MEDICATION LIST"
        schedule = _field(text, "RECORDED SCHEDULE") or re.search(
            r"^MEDICATION[ \t]+STRENGTH[ \t]+RECORDED SCHEDULE[ \t]*\n[ \t]*\S",
            text, re.IGNORECASE | re.MULTILINE,
        )
        if not _field(text, heading) or not schedule:
            return "", "Check the current medication list."
        return heading, ""

    if key == "examination" and not _field(text, "EXAMINATION"):
        return "", "Check that the examination findings are included."
    if key in {"ecg", "echocardiogram"} and not _field(text, "REPORT SUMMARY"):
        return "", "Check that this page includes the test report."

    header, _, _ = text.partition("\nPATIENT\n")
    source_date = _valid_date(header)
    if not source_date:
        return "", "Check the source date on this report."
    return "", ""


def evaluate(documents: list[dict], expected_chart_id: str) -> list[dict]:
    expected_chart_id = expected_chart_id.strip().casefold()
    checklist = []
    for key, label, heading in REQUIREMENTS:
        present, review = [], []
        labs_found = set()
        dated_report = ""
        for document in documents:
            for page in document["pages"]:
                text = page["text"]
                title = _matches_title(text, heading)
                if page["unreadable"]:
                    if title or "cardiac test attachment" not in text.casefold() or key in {"ecg", "echocardiogram"}:
                        snippet = title or (text.splitlines()[0] if text else "")
                        review.append(("This page needs manual review.", _evidence(document["id"], page, snippet)))
                    continue
                if not title:
                    continue
                if {value.casefold() for value in CHART.findall(text)} != {expected_chart_id}:
                    review.append(("Check the patient chart ID on this page.", _evidence(document["id"], page, title)))
                    continue
                quote, issue = _check_page(key, text)
                if issue:
                    review.append((issue, _evidence(document["id"], page, title)))
                    continue
                header, _, _ = text.partition("\nPATIENT\n")
                dated_report = _valid_date(header) or dated_report
                if key == "bloodwork":
                    for group, pattern in LAB_GROUPS.items():
                        result = re.search(
                            rf"^{pattern}(?:[ \t]*\n[ \t]*|[ \t]+)\d[^\n]*", text,
                            re.IGNORECASE | re.MULTILINE,
                        )
                        if result:
                            labs_found.add(group)
                            present.append(_evidence(document["id"], page, result.group()))
                    if not labs_found:
                        review.append(("Check the laboratory report for readable results.", _evidence(document["id"], page, title)))
                else:
                    present.append(_evidence(document["id"], page, quote or title))

        if key == "bloodwork" and present and labs_found != set(LAB_GROUPS):
            missing = ', '.join(group for group in LAB_GROUPS if group not in labs_found)
            state, detail = ("review" if review else "missing"), f"Check for results for {missing}."
            evidence = present + [item for _, item in review]
        elif present:
            state, detail, evidence = "present", "Found in the supplied documents.", present
            if dated_report:
                detail = f"Document date {dated_report}. Staff confirm recency."
        elif review:
            state, detail, evidence = "review", review[0][0], [item for _, item in review]
        else:
            state, detail, evidence = "missing", "No matching document found in the packet.", []
        checklist.append({"key": key, "label": label, "state": state, "detail": detail, "evidence": evidence})
    return checklist
