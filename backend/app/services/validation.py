"""Invoice validation rules. Pure functions, no DB, no LLM."""

from decimal import Decimal

from app.schemas import ExtractedInvoice, Issue
from app.utils.gstin import is_valid_gstin, state_code_of

INVALID_GSTIN = "INVALID_GSTIN"
TAX_CALCULATION_ERROR = "TAX_CALCULATION_ERROR"
WRONG_TAX_TYPE = "WRONG_TAX_TYPE"

TOLERANCE = Decimal("1.00")  # ₹1 rounding tolerance
PAISA = Decimal("0.01")


def fmt_rate(rate: Decimal) -> str:
    """Decimal('18.00') → '18', Decimal('12.50') → '12.5'."""
    text = f"{rate:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def expected_tax(invoice: ExtractedInvoice) -> Decimal:
    return (invoice.taxable_value * invoice.rate / Decimal(100)).quantize(PAISA)


def check_gstin(invoice: ExtractedInvoice) -> Issue | None:
    if is_valid_gstin(invoice.supplier_gstin):
        return None
    return Issue(
        code=INVALID_GSTIN,
        message=f"Supplier GSTIN {invoice.supplier_gstin} fails the GSTIN checksum.",
    )


def check_tax_math(invoice: ExtractedInvoice) -> Issue | None:
    expected = expected_tax(invoice)
    charged = invoice.total_tax
    if abs(charged - expected) <= TOLERANCE:
        return None
    return Issue(
        code=TAX_CALCULATION_ERROR,
        message=(
            f"Tax charged Rs {charged:.2f} but taxable value Rs {invoice.taxable_value:.2f} "
            f"x {fmt_rate(invoice.rate)}% = Rs {expected:.2f}."
        ),
    )


def check_tax_type(invoice: ExtractedInvoice, buyer_state: str) -> Issue | None:
    """Intra-state supply → CGST + SGST (equal halves). Inter-state → IGST only."""
    supplier_state = state_code_of(invoice.supplier_gstin)
    if len(supplier_state) != 2:
        return None
    if supplier_state == buyer_state:
        # Allow a 1-paisa difference from splitting an odd paisa amount in half.
        if invoice.igst > 0 or abs(invoice.cgst - invoice.sgst) > PAISA:
            return Issue(
                code=WRONG_TAX_TYPE,
                message=(
                    f"Intra-state supply (state {supplier_state}) should carry equal CGST + SGST, "
                    f"but invoice shows CGST Rs {invoice.cgst:.2f}, SGST Rs {invoice.sgst:.2f}, "
                    f"IGST Rs {invoice.igst:.2f}."
                ),
            )
        return None
    if invoice.cgst > 0 or invoice.sgst > 0:
        return Issue(
            code=WRONG_TAX_TYPE,
            message=(
                f"Inter-state supply (state {supplier_state} to {buyer_state}) should carry IGST, "
                f"but invoice shows CGST Rs {invoice.cgst:.2f} + SGST Rs {invoice.sgst:.2f}."
            ),
        )
    return None


def validate_invoice(invoice: ExtractedInvoice, buyer_state: str) -> list[Issue]:
    checks = (check_gstin(invoice), check_tax_math(invoice), check_tax_type(invoice, buyer_state))
    return [issue for issue in checks if issue is not None]
