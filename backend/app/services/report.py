"""ITC report totals. Pure aggregation over reconciliation results (ORM rows or ReconResult)."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

import pandas as pd

from app.services.matching import ALL_STATUSES

ZERO = Decimal("0.00")


class ResultLike(Protocol):
    status: str
    supplier_name: str | None
    supplier_gstin: str | None
    suggested_gstin: str | None
    books_tax: Decimal | None
    itc_at_risk: Decimal
    unclaimed_itc: Decimal


@dataclass
class ReportSummary:
    itc_in_books: Decimal
    itc_at_risk: Decimal
    safe_to_claim: Decimal
    unclaimed_itc: Decimal
    at_risk_by_status: dict[str, Decimal]
    at_risk_by_supplier: list[dict[str, Any]]
    counts_by_status: dict[str, int]


def _dsum(values: Iterable[Any]) -> Decimal:
    """Sum Decimals, skipping None/NaN that pandas may hold for missing values."""
    return sum((v for v in values if isinstance(v, Decimal)), ZERO)


def summarize(results: Iterable[ResultLike]) -> ReportSummary:
    frame = pd.DataFrame([
        {
            "status": r.status,
            "supplier_name": r.supplier_name or "Unknown supplier",
            # Group on the corrected GSTIN when we found one, so typo invoices stay with their supplier.
            "gstin": r.suggested_gstin or r.supplier_gstin,
            "books_tax": r.books_tax,
            "itc_at_risk": r.itc_at_risk or ZERO,
            "unclaimed_itc": r.unclaimed_itc or ZERO,
        }
        for r in results
    ], columns=["status", "supplier_name", "gstin", "books_tax", "itc_at_risk", "unclaimed_itc"])

    in_books = _dsum(frame.books_tax)
    at_risk = _dsum(frame.itc_at_risk)

    by_status = {s: _dsum(g.itc_at_risk) for s, g in frame.groupby("status", sort=False)}
    at_risk_by_status = {s: by_status[s] for s in ALL_STATUSES if by_status.get(s, ZERO) > 0}

    suppliers = []
    for gstin, group in frame.groupby(frame.gstin.fillna(""), sort=False):
        risk = _dsum(group.itc_at_risk)
        if risk > 0:
            suppliers.append({
                "supplier_name": group.supplier_name.iloc[0],
                "supplier_gstin": gstin or None,
                "itc_at_risk": risk,
            })
    suppliers.sort(key=lambda s: (-s["itc_at_risk"], s["supplier_name"]))

    counts = frame.status.value_counts().to_dict()
    return ReportSummary(
        itc_in_books=in_books,
        itc_at_risk=at_risk,
        safe_to_claim=in_books - at_risk,
        unclaimed_itc=_dsum(frame.unclaimed_itc),
        at_risk_by_status=at_risk_by_status,
        at_risk_by_supplier=suppliers,
        counts_by_status={s: int(counts[s]) for s in ALL_STATUSES if s in counts},
    )
