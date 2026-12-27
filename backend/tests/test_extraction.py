import json
from pathlib import Path

import pytest

from app.schemas import ExtractedInvoice
from app.services.extraction import extract_invoice
from app.services.llm import LLMError, MockProvider, mock_extract_invoice
from tests.conftest import SAMPLE_DIR


def _ground_truth() -> list[dict]:
    return json.loads((SAMPLE_DIR / "ground_truth_books.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("truth", _ground_truth(), ids=lambda t: t["invoice_no"])
def test_mock_extraction_matches_ground_truth(truth: dict) -> None:
    outcome = extract_invoice(SAMPLE_DIR / "invoices" / truth["source_file"])
    assert outcome.ok, outcome.error
    expected = ExtractedInvoice.model_validate({k: v for k, v in truth.items() if k != "source_file"})
    assert outcome.invoice == expected


def test_broken_pdf_is_extraction_failed(tmp_path: Path) -> None:
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.4\nthis is not really a pdf")
    outcome = extract_invoice(broken)
    assert not outcome.ok
    assert outcome.error


def test_unlabelled_text_fails_after_retry() -> None:
    with pytest.raises(LLMError):
        MockProvider().complete_json("sys", "just some text", ExtractedInvoice)


def test_missing_tax_heads_default_to_zero() -> None:
    inv = ExtractedInvoice.model_validate({
        "supplier_name": "A", "supplier_gstin": "27aapfu0939f1zv", "invoice_no": "1",
        "invoice_date": "05-11-2026", "taxable_value": "Rs 1,000.00", "igst": "180",
        "rate": "18%", "total": "1180",
    })
    assert inv.cgst == inv.sgst == 0
    assert inv.supplier_gstin == "27AAPFU0939F1ZV"
    assert str(inv.taxable_value) == "1000.00"


def test_mock_regex_reads_intra_state_rate() -> None:
    text = "TAX INVOICE\nX Co\nGSTIN: 20AAA\nCGST @ 6%: Rs 10.00\nSGST @ 6%: Rs 10.00"
    data = mock_extract_invoice(text)
    assert data["supplier_name"] == "X Co"
    assert data["rate"] == "12"
