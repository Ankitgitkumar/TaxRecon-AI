"""Match books invoices with GSTR-2B rows, assign statuses and ITC at risk.

Pure functions (pandas + RapidFuzz), no DB, no LLM.
"""

import re
from collections.abc import Hashable, Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

import pandas as pd
from rapidfuzz import fuzz

from app.schemas import ExtractedInvoice, Gstr2bEntry, Issue
from app.services.validation import (
    INVALID_GSTIN,
    TAX_CALCULATION_ERROR,
    TOLERANCE,
    WRONG_TAX_TYPE,
    validate_invoice,
)
from app.utils.gstin import is_valid_gstin

MATCHED = "MATCHED"
AMOUNT_MISMATCH = "AMOUNT_MISMATCH"
DATE_MISMATCH = "DATE_MISMATCH"
MISSING_IN_2B = "MISSING_IN_2B"
MISSING_IN_BOOKS = "MISSING_IN_BOOKS"
EXTRACTION_FAILED = "EXTRACTION_FAILED"

# Highest priority first; used when a matched invoice has several issues.
STATUS_PRIORITY = [INVALID_GSTIN, TAX_CALCULATION_ERROR, WRONG_TAX_TYPE, AMOUNT_MISMATCH, DATE_MISMATCH]
FULL_TAX_AT_RISK = {MISSING_IN_2B, INVALID_GSTIN, TAX_CALCULATION_ERROR, WRONG_TAX_TYPE}
ALL_STATUSES = [MATCHED, *STATUS_PRIORITY, MISSING_IN_2B, MISSING_IN_BOOKS, EXTRACTION_FAILED]

FUZZY_INVOICE_THRESHOLD = 90
FUZZY_GSTIN_THRESHOLD = 85
ZERO = Decimal("0.00")


@dataclass
class ReconResult:
    status: str
    book_key: Hashable | None = None
    gstr2b_key: Hashable | None = None
    issues: list[Issue] = field(default_factory=list)
    supplier_gstin: str | None = None
    supplier_name: str | None = None
    invoice_no: str | None = None
    invoice_date: date | None = None
    taxable_value: Decimal | None = None
    books_tax: Decimal | None = None
    gstr2b_tax: Decimal | None = None
    itc_at_risk: Decimal = ZERO
    unclaimed_itc: Decimal = ZERO
    suggested_gstin: str | None = None


@dataclass(frozen=True)
class Pair:
    book_key: Hashable
    gstr2b_key: Hashable
    suggested_gstin: str | None = None


def normalise_invoice_no(invoice_no: str) -> str:
    """Uppercase and drop every non-alphanumeric character: 'inv/102' → 'INV102'."""
    return re.sub(r"[^A-Z0-9]", "", (invoice_no or "").upper())


def _frame(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["key", "gstin", "norm"])


def _greedy_assign(candidates: list[tuple[float, Hashable, Hashable, str | None]],
                   used_books: set, used_2b: set) -> list[Pair]:
    """Best score first; each books invoice and each 2B row is used at most once."""
    pairs = []
    for _, bk, tk, suggestion in sorted(candidates, key=lambda c: c[0], reverse=True):
        if bk in used_books or tk in used_2b:
            continue
        used_books.add(bk)
        used_2b.add(tk)
        pairs.append(Pair(bk, tk, suggestion))
    return pairs


def find_pairs(books: Mapping[Hashable, ExtractedInvoice], gstr2b: Mapping[Hashable, Gstr2bEntry]) -> list[Pair]:
    books_df = _frame([
        {"key": k, "gstin": v.supplier_gstin.upper(), "norm": normalise_invoice_no(v.invoice_no)}
        for k, v in books.items()
    ])
    twob_df = _frame([
        {"key": k, "gstin": v.supplier_gstin.upper(), "norm": normalise_invoice_no(v.invoice_no)}
        for k, v in gstr2b.items()
    ])
    used_books: set = set()
    used_2b: set = set()

    # 1. Exact: same GSTIN + same normalised invoice number.
    exact = books_df.merge(twob_df, on=["gstin", "norm"], suffixes=("_b", "_t"))
    pairs = _greedy_assign(
        [(100.0, r.key_b, r.key_t, None) for r in exact.itertuples()], used_books, used_2b
    )

    # 2. Fuzzy invoice number within the same GSTIN.
    fuzzy = []
    for b in books_df[~books_df.key.isin(used_books)].itertuples():
        same_gstin = twob_df[(twob_df.gstin == b.gstin) & ~twob_df.key.isin(used_2b)]
        for t in same_gstin.itertuples():
            score = fuzz.ratio(b.norm, t.norm)
            if score >= FUZZY_INVOICE_THRESHOLD:
                fuzzy.append((score, b.key, t.key, None))
    pairs += _greedy_assign(fuzzy, used_books, used_2b)

    # 3. Invalid GSTIN on the invoice: same invoice number, GSTIN close to a 2B supplier's.
    typo = []
    for b in books_df[~books_df.key.isin(used_books)].itertuples():
        if is_valid_gstin(b.gstin):
            continue
        same_no = twob_df[(twob_df.norm == b.norm) & ~twob_df.key.isin(used_2b)]
        for t in same_no.itertuples():
            score = fuzz.ratio(b.gstin, t.gstin)
            if score >= FUZZY_GSTIN_THRESHOLD:
                typo.append((score, b.key, t.key, t.gstin))
    pairs += _greedy_assign(typo, used_books, used_2b)
    return pairs


def pick_status(issue_codes: list[str]) -> str:
    for code in STATUS_PRIORITY:
        if code in issue_codes:
            return code
    return MATCHED


def _compare(inv: ExtractedInvoice, row: Gstr2bEntry) -> list[Issue]:
    issues = []
    taxable_diff = abs(inv.taxable_value - row.taxable_value)
    tax_diff = abs(inv.total_tax - row.total_tax)  # total tax, so a head swap isn't double-counted
    if taxable_diff > TOLERANCE or tax_diff > TOLERANCE:
        issues.append(Issue(
            code=AMOUNT_MISMATCH,
            message=(
                f"As per invoice: taxable Rs {inv.taxable_value:.2f}, tax Rs {inv.total_tax:.2f}; "
                f"as per GSTR-2B: taxable Rs {row.taxable_value:.2f}, tax Rs {row.total_tax:.2f}."
            ),
        ))
    if inv.invoice_date != row.invoice_date:
        issues.append(Issue(
            code=DATE_MISMATCH,
            message=(
                f"Invoice date is {inv.invoice_date:%d-%m-%Y} but GSTR-2B shows {row.invoice_date:%d-%m-%Y}."
            ),
        ))
    return issues


def itc_at_risk(status: str, books_tax: Decimal, gstr2b_tax: Decimal | None) -> Decimal:
    if status in FULL_TAX_AT_RISK:
        return books_tax
    if status == AMOUNT_MISMATCH and gstr2b_tax is not None:
        return max(ZERO, books_tax - gstr2b_tax)
    return ZERO


def _books_result(key: Hashable, inv: ExtractedInvoice) -> ReconResult:
    return ReconResult(
        status=MATCHED, book_key=key, supplier_gstin=inv.supplier_gstin, supplier_name=inv.supplier_name,
        invoice_no=inv.invoice_no, invoice_date=inv.invoice_date, taxable_value=inv.taxable_value,
        books_tax=inv.total_tax,
    )


def reconcile(
    books: Mapping[Hashable, ExtractedInvoice],
    gstr2b: Mapping[Hashable, Gstr2bEntry],
    buyer_state: str,
) -> list[ReconResult]:
    """One result per books invoice (in input order), then one per unused 2B row."""
    pair_by_book = {p.book_key: p for p in find_pairs(books, gstr2b)}
    used_2b = {p.gstr2b_key for p in pair_by_book.values()}
    results = []

    for key, inv in books.items():
        result = _books_result(key, inv)
        validation_issues = validate_invoice(inv, buyer_state)
        pair = pair_by_book.get(key)
        if pair is None:
            result.status = MISSING_IN_2B
            result.issues = [
                Issue(code=MISSING_IN_2B,
                      message=f"Invoice not found in GSTR-2B for supplier GSTIN {inv.supplier_gstin}."),
                *validation_issues,
            ]
        else:
            row = gstr2b[pair.gstr2b_key]
            result.gstr2b_key = pair.gstr2b_key
            result.gstr2b_tax = row.total_tax
            result.suggested_gstin = pair.suggested_gstin
            if pair.suggested_gstin:
                validation_issues = [
                    Issue(code=i.code, message=f"{i.message} GSTR-2B shows {pair.suggested_gstin} for this invoice.")
                    if i.code == INVALID_GSTIN else i
                    for i in validation_issues
                ]
            result.issues = [*validation_issues, *_compare(inv, row)]
            result.status = pick_status([i.code for i in result.issues])
        result.itc_at_risk = itc_at_risk(result.status, inv.total_tax, result.gstr2b_tax)
        results.append(result)

    for key, row in gstr2b.items():
        if key in used_2b:
            continue
        results.append(ReconResult(
            status=MISSING_IN_BOOKS, gstr2b_key=key, supplier_gstin=row.supplier_gstin,
            supplier_name=row.supplier_name, invoice_no=row.invoice_no, invoice_date=row.invoice_date,
            taxable_value=row.taxable_value, gstr2b_tax=row.total_tax, unclaimed_itc=row.total_tax,
            issues=[Issue(code=MISSING_IN_BOOKS,
                          message="Invoice appears in GSTR-2B but is not recorded in our books.")],
        ))
    return results
