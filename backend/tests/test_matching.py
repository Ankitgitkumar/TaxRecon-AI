import json
from decimal import Decimal

import pytest

from app.schemas import ExtractedInvoice, Gstr2bEntry
from app.services.gstr2b_parser import parse_gstr2b
from app.services.matching import (
    AMOUNT_MISMATCH,
    DATE_MISMATCH,
    MATCHED,
    MISSING_IN_2B,
    MISSING_IN_BOOKS,
    find_pairs,
    normalise_invoice_no,
    pick_status,
    reconcile,
)
from app.services.report import summarize
from app.utils.gstin import make_gstin
from tests.conftest import SAMPLE_DIR

GSTIN_A = make_gstin("24", "AADFP9012F")


def _sample_results() -> list:
    truth = json.loads((SAMPLE_DIR / "ground_truth_books.json").read_text(encoding="utf-8"))
    books = {t.pop("source_file"): ExtractedInvoice.model_validate(t) for t in truth}
    gstr2b = parse_gstr2b((SAMPLE_DIR / "gstr2b.json").read_bytes())
    return reconcile(books, dict(enumerate(gstr2b.entries)), "20")


def book(no: str, gstin: str = GSTIN_A, **kw) -> ExtractedInvoice:
    data = {"supplier_name": "P", "supplier_gstin": gstin, "invoice_no": no, "invoice_date": "2026-11-08",
            "taxable_value": "1000", "igst": "180", "rate": "18", "total": "1180"}
    data.update(kw)
    return ExtractedInvoice.model_validate(data)


def row(no: str, gstin: str = GSTIN_A, **kw) -> Gstr2bEntry:
    data = {"supplier_gstin": gstin, "invoice_no": no, "invoice_date": "2026-11-08",
            "invoice_value": "1180", "taxable_value": "1000", "igst": "180"}
    data.update(kw)
    return Gstr2bEntry.model_validate(data)


@pytest.mark.parametrize("raw,norm", [("INV/102", "INV102"), ("inv-102", "INV102"), ("KC/2026/045", "KC2026045")])
def test_normalise(raw: str, norm: str) -> None:
    assert normalise_invoice_no(raw) == norm


def test_answer_key_statuses() -> None:
    results = _sample_results()
    answer_key = json.loads((SAMPLE_DIR / "answer_key.json").read_text(encoding="utf-8"))
    got = {normalise_invoice_no(r.invoice_no): r.status for r in results}
    assert len(results) == 12
    for item in answer_key:
        assert got[normalise_invoice_no(item["invoice_no"])] == item["expected_status"], item["invoice_no"]


def test_report_totals_exact() -> None:
    summary = summarize(_sample_results())
    assert summary.itc_in_books == Decimal("16290.00")
    assert summary.itc_at_risk == Decimal("5040.00")
    assert summary.safe_to_claim == Decimal("11250.00")
    assert summary.unclaimed_itc == Decimal("720.00")
    by_supplier = {s["supplier_name"]: s["itc_at_risk"] for s in summary.at_risk_by_supplier}
    assert by_supplier == {
        "Patel Plastics": Decimal("2100.00"),
        "Bose Packaging": Decimal("1320.00"),
        "Kumar Components": Decimal("1080.00"),
        "Reddy Wires Ltd": Decimal("360.00"),
        "Singh Hardware": Decimal("180.00"),
    }
    assert [s["supplier_name"] for s in summary.at_risk_by_supplier][0] == "Patel Plastics"


def test_typo_gstin_gets_suggestion() -> None:
    results = _sample_results()
    kc = next(r for r in results if r.invoice_no == "KC/2026/051")
    assert kc.suggested_gstin == make_gstin("20", "AACCK5678E")
    assert kc.gstr2b_key is not None


def test_wrong_tax_type_not_double_counted_as_amount_mismatch() -> None:
    rw = next(r for r in _sample_results() if r.invoice_no == "RW-0951")
    assert [i.code for i in rw.issues] == ["WRONG_TAX_TYPE"]


def test_fuzzy_match_same_gstin() -> None:
    pairs = find_pairs({"b": book("PP-7781")}, {"t": row("PP-77810")})  # ratio 92
    assert len(pairs) == 1


def test_fuzzy_below_threshold_is_missing() -> None:
    results = reconcile({"b": book("BP-3301")}, {"t": row("BP-3315")}, "20")
    assert [r.status for r in results] == [MISSING_IN_2B, MISSING_IN_BOOKS]


def test_each_2b_row_used_once() -> None:
    results = reconcile({"b1": book("A-1001"), "b2": book("A1001")}, {"t": row("A/1001")}, "20")
    assert sorted(r.status for r in results) == [MATCHED, MISSING_IN_2B]


def test_amount_mismatch_risk_is_shortfall_only() -> None:
    [r] = reconcile({"b": book("X1")}, {"t": row("X1", taxable_value="900", igst="162")}, "20")
    assert r.status == AMOUNT_MISMATCH
    assert r.itc_at_risk == Decimal("18.00")


def test_2b_higher_than_books_has_zero_risk() -> None:
    [r] = reconcile({"b": book("X1")}, {"t": row("X1", taxable_value="1100", igst="198")}, "20")
    assert r.status == AMOUNT_MISMATCH
    assert r.itc_at_risk == Decimal("0.00")


def test_date_mismatch_no_risk() -> None:
    [r] = reconcile({"b": book("X1")}, {"t": row("X1", invoice_date="2026-11-09")}, "20")
    assert r.status == DATE_MISMATCH
    assert r.itc_at_risk == 0


def test_priority() -> None:
    assert pick_status(["DATE_MISMATCH", "AMOUNT_MISMATCH", "TAX_CALCULATION_ERROR"]) == "TAX_CALCULATION_ERROR"
    assert pick_status([]) == MATCHED


def test_empty_inputs() -> None:
    assert reconcile({}, {}, "20") == []
    assert summarize([]).itc_in_books == 0
