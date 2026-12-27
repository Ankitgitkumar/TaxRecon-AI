from decimal import Decimal

import pytest

from app.schemas import ExtractedInvoice
from app.services.validation import (
    INVALID_GSTIN,
    TAX_CALCULATION_ERROR,
    WRONG_TAX_TYPE,
    check_gstin,
    check_tax_math,
    check_tax_type,
    validate_invoice,
)
from app.utils.gstin import make_gstin

INTRA_GSTIN = make_gstin("20", "ABCFS1234D")
INTER_GSTIN = make_gstin("24", "AADFP9012F")


def inv(**overrides) -> ExtractedInvoice:
    base = {
        "supplier_name": "Test", "supplier_gstin": INTRA_GSTIN, "invoice_no": "T-1",
        "invoice_date": "2026-11-01", "taxable_value": "1000", "cgst": "90", "sgst": "90",
        "igst": "0", "rate": "18", "total": "1180",
    }
    base.update(overrides)
    return ExtractedInvoice.model_validate(base)


# ---- GSTIN ----

def test_valid_gstin_passes() -> None:
    assert check_gstin(inv()) is None


def test_lowercase_valid_gstin_passes() -> None:
    assert check_gstin(inv(supplier_gstin=INTRA_GSTIN.lower())) is None


def test_typo_gstin_fails() -> None:
    issue = check_gstin(inv(supplier_gstin="20AACCX5678E1ZQ"))
    assert issue and issue.code == INVALID_GSTIN


# ---- tax math ----

def test_correct_math_passes() -> None:
    assert check_tax_math(inv()) is None


@pytest.mark.parametrize("total_tax,ok", [("181.00", True), ("179.00", True), ("181.01", False), ("178.99", False)])
def test_rounding_tolerance_exactly_one_rupee(total_tax: str, ok: bool) -> None:
    # Expected tax is 1000 x 18% = 180.00; a difference of exactly Rs 1.00 is tolerated.
    cgst = Decimal(total_tax) - Decimal("90")
    assert (check_tax_math(inv(cgst=str(cgst))) is None) is ok


def test_wrong_math_flags() -> None:
    issue = check_tax_math(inv(supplier_gstin=INTER_GSTIN, cgst="0", sgst="0", igst="2100",
                               taxable_value="12000", total="14100"))
    assert issue and issue.code == TAX_CALCULATION_ERROR
    assert "x 18% = Rs 2160.00" in issue.message


def test_zero_tax_zero_rate_passes() -> None:
    assert check_tax_math(inv(cgst="0", sgst="0", rate="0", total="1000")) is None


def test_zero_tax_with_rate_flags() -> None:
    assert check_tax_math(inv(cgst="0", sgst="0", total="1000")) is not None


# ---- tax type ----

def test_intra_state_cgst_sgst_ok() -> None:
    assert check_tax_type(inv(), "20") is None


def test_intra_state_igst_flags() -> None:
    issue = check_tax_type(inv(cgst="0", sgst="0", igst="180"), "20")
    assert issue and issue.code == WRONG_TAX_TYPE


def test_intra_state_unequal_halves_flags() -> None:
    assert check_tax_type(inv(cgst="100", sgst="80"), "20") is not None


def test_intra_state_one_paisa_split_ok() -> None:
    assert check_tax_type(inv(cgst="90.01", sgst="90.00"), "20") is None


def test_inter_state_igst_ok() -> None:
    assert check_tax_type(inv(supplier_gstin=INTER_GSTIN, cgst="0", sgst="0", igst="180"), "20") is None


def test_inter_state_cgst_sgst_flags() -> None:
    issue = check_tax_type(inv(supplier_gstin=INTER_GSTIN), "20")
    assert issue and issue.code == WRONG_TAX_TYPE


def test_zero_tax_has_no_tax_type_issue() -> None:
    assert check_tax_type(inv(supplier_gstin=INTER_GSTIN, cgst="0", sgst="0", rate="0"), "20") is None


def test_validate_invoice_collects_all() -> None:
    bad_char = "A" if INTER_GSTIN[-1] != "A" else "B"
    bad = inv(supplier_gstin=INTER_GSTIN[:-1] + bad_char, cgst="50", sgst="50")
    codes = [i.code for i in validate_invoice(bad, "20")]
    assert codes == [INVALID_GSTIN, TAX_CALCULATION_ERROR, WRONG_TAX_TYPE]


def test_clean_invoice_has_no_issues() -> None:
    assert validate_invoice(inv(), "20") == []


@pytest.mark.parametrize("rate,text", [("18.00", "18"), ("12.50", "12.5"), ("10.00", "10"), ("0.00", "0")])
def test_fmt_rate(rate: str, text: str) -> None:
    from app.services.validation import fmt_rate

    assert fmt_rate(Decimal(rate)) == text
