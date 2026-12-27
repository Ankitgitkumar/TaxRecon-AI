import json
from pathlib import Path

import pdfplumber

from app.utils.gstin import is_valid_gstin

SAMPLE_DIR = Path(__file__).resolve().parents[2] / "data" / "sample"


def test_sample_counts() -> None:
    pdfs = sorted((SAMPLE_DIR / "invoices").glob("*.pdf"))
    gstr2b = json.loads((SAMPLE_DIR / "gstr2b.json").read_text(encoding="utf-8"))
    rows = sum(len(b["inv"]) for b in gstr2b["data"]["docdata"]["b2b"])
    answer_key = json.loads((SAMPLE_DIR / "answer_key.json").read_text(encoding="utf-8"))
    assert len(pdfs) == 11
    assert rows == 11
    assert len(answer_key) == 12


def test_pdfs_are_readable() -> None:
    for pdf_path in (SAMPLE_DIR / "invoices").glob("*.pdf"):
        with pdfplumber.open(pdf_path) as pdf:
            text = pdf.pages[0].extract_text()
        assert "TAX INVOICE" in text
        assert "Invoice Total: Rs" in text


def test_typo_gstin_is_invalid() -> None:
    truth = json.loads((SAMPLE_DIR / "ground_truth_books.json").read_text(encoding="utf-8"))
    by_no = {t["invoice_no"]: t for t in truth}
    assert by_no["KC/2026/051"]["supplier_gstin"] == "20AACCX5678E1ZQ"
    assert not is_valid_gstin("20AACCX5678E1ZQ")
    assert is_valid_gstin(by_no["KC/2026/045"]["supplier_gstin"])
