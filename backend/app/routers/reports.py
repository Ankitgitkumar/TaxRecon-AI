"""Results table, ITC report and CSV download for a run."""

import csv
import io
import uuid

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, owned_run
from app.models import MatchResult, Run, User
from app.schemas import Issue, ReportOut, ResultRow, SupplierRisk
from app.services.report import summarize

router = APIRouter(prefix="/runs", tags=["reports"])

CSV_COLUMNS = ["invoice_no", "supplier_name", "supplier_gstin", "invoice_date", "taxable_value", "total_tax",
               "status", "issues", "itc_at_risk", "unclaimed_itc", "suggested_gstin", "explanation"]


def _load(db: Session, run_id: uuid.UUID, user: User) -> tuple[Run, list[MatchResult]]:
    run = owned_run(db, run_id, user)
    rows = list(db.scalars(select(MatchResult).where(MatchResult.run_id == run_id).order_by(MatchResult.id)))
    return run, rows


def to_row(r: MatchResult) -> ResultRow:
    return ResultRow(
        id=r.id, invoice_no=r.invoice_no, supplier_name=r.supplier_name, supplier_gstin=r.supplier_gstin,
        invoice_date=r.invoice_date, taxable_value=r.taxable_value,
        total_tax=r.books_tax if r.books_tax is not None else r.gstr2b_tax,
        status=r.status, issues=[Issue.model_validate(i) for i in r.issues or []], explanation=r.explanation,
        itc_at_risk=r.itc_at_risk, unclaimed_itc=r.unclaimed_itc, suggested_gstin=r.suggested_gstin,
    )


@router.get("/{run_id}/results", response_model=list[ResultRow])
def results(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ResultRow]:
    _, rows = _load(db, run_id, user)
    return [to_row(r) for r in rows]


@router.get("/{run_id}/report", response_model=ReportOut)
def report(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ReportOut:
    run, rows = _load(db, run_id, user)
    s = summarize(rows)
    return ReportOut(
        run_id=str(run.id), period=run.period, itc_in_books=s.itc_in_books, itc_at_risk=s.itc_at_risk,
        safe_to_claim=s.safe_to_claim, unclaimed_itc=s.unclaimed_itc, at_risk_by_status=s.at_risk_by_status,
        at_risk_by_supplier=[SupplierRisk(**x) for x in s.at_risk_by_supplier],
        counts_by_status=s.counts_by_status,
    )


@router.get("/{run_id}/report.csv")
def report_csv(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    _, rows = _load(db, run_id, user)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    for r in rows:
        data = to_row(r).model_dump(mode="json")
        data["issues"] = "; ".join(f"{i['code']}: {i['message']}" for i in data["issues"])
        writer.writerow({k: data.get(k) for k in CSV_COLUMNS})
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="gst-recon-{run_id}.csv"'},
    )
