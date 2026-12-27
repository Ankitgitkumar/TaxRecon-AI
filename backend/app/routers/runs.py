"""Run endpoints: upload files, review extracted invoices, continue into matching."""

import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import get_current_user, owned_run
from app.models import (
    EmailDraft,
    EmailStatus,
    ExtractionStatus,
    Gstr2bEntryRow,
    Invoice,
    MatchResult,
    Run,
    RunStatus,
    User,
)
from app.schemas import ExtractedInvoice, InvoiceOut, InvoiceUpdate, RunCreated, RunDetail, RunOut
from app.services import pipeline
from app.services.buyer import BuyerInputError, resolve_buyer
from app.services.gstr2b_parser import Gstr2bParseError, parse_gstr2b

router = APIRouter(prefix="/runs", tags=["runs"])

MAX_PDF_BYTES = 10 * 1024 * 1024
_INVOICE_FIELDS = list(ExtractedInvoice.model_fields)


def _safe_name(name: str, taken: set[str]) -> str:
    """Strip any directory part and de-duplicate file names within a run."""
    base = Path(name or "invoice.pdf").name or "invoice.pdf"
    stem, suffix = Path(base).stem, Path(base).suffix.lower()
    candidate, n = f"{stem}{suffix}", 1
    while candidate.lower() in taken:
        n += 1
        candidate = f"{stem}_{n}{suffix}"
    taken.add(candidate.lower())
    return candidate


def _create_run(
    db: Session,
    period: str | None,
    user: User,
    buyer_gstin: str | None,
    buyer_state_code: str | None,
) -> Run:
    run = Run(
        id=uuid.uuid4(),
        period=period,
        user_id=user.id,
        buyer_gstin=buyer_gstin,
        buyer_state_code=buyer_state_code,
    )
    db.add(run)
    db.commit()
    return run


def _buyer_or_400(file_gstin: str | None, override_gstin: str | None, override_state: str | None) -> tuple[str | None, str | None]:
    try:
        return resolve_buyer(file_gstin, override_gstin, override_state)
    except BuyerInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _count(db: Session, model: type, run_id: uuid.UUID, *conditions) -> int:
    stmt = select(func.count()).select_from(model).where(model.run_id == run_id, *conditions)
    return db.scalar(stmt) or 0


def _detail(db: Session, run: Run) -> RunDetail:
    by_status = dict(
        db.execute(
            select(MatchResult.status, func.count()).where(MatchResult.run_id == run.id).group_by(MatchResult.status)
        ).all()
    )
    counts = {
        "invoices": _count(db, Invoice, run.id),
        "extracted": _count(db, Invoice, run.id, Invoice.extraction_status == ExtractionStatus.EXTRACTED),
        "extraction_failed": _count(
            db, Invoice, run.id, Invoice.extraction_status == ExtractionStatus.EXTRACTION_FAILED
        ),
        "gstr2b_entries": _count(db, Gstr2bEntryRow, run.id),
        "results": sum(by_status.values()),
        "results_by_status": by_status,
        "emails": _count(db, EmailDraft, run.id),
        "emails_approved": _count(db, EmailDraft, run.id, EmailDraft.status == EmailStatus.APPROVED),
    }
    return RunDetail(**RunOut.model_validate(run).model_dump(), counts=counts)


def _sync_extraction(invoice: Invoice) -> None:
    """A complete, valid row is EXTRACTED. Anything still incomplete stays EXTRACTION_FAILED and visible."""
    payload = {field: getattr(invoice, field) for field in _INVOICE_FIELDS}
    try:
        parsed = ExtractedInvoice.model_validate(payload)
    except ValidationError as exc:
        invoice.extraction_status = ExtractionStatus.EXTRACTION_FAILED
        err = exc.errors()[0]
        loc = ".".join(str(part) for part in err.get("loc", ()))
        invoice.extraction_error = f"{loc}: {err['msg']}" if loc else str(err["msg"])
        return
    for field, value in parsed.model_dump().items():
        setattr(invoice, field, value)
    invoice.extraction_status = ExtractionStatus.EXTRACTED
    invoice.extraction_error = None


@router.post("", response_model=RunCreated, status_code=201)
async def create_run(
    background: BackgroundTasks,
    invoices: list[UploadFile] = File(..., description="Purchase invoice PDFs"),
    gstr2b: UploadFile = File(..., description="GSTR-2B JSON for the same month"),
    buyer_gstin: str | None = Form(None),
    buyer_state_code: str | None = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> RunCreated:
    if not (gstr2b.filename or "").lower().endswith(".json"):
        raise HTTPException(status_code=400, detail="gstr2b must be a .json file")
    gstr2b_bytes = await gstr2b.read()
    try:
        parsed = parse_gstr2b(gstr2b_bytes)
    except Gstr2bParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    pdfs: list[tuple[str, bytes]] = []
    taken: set[str] = set()
    for upload in invoices:
        if not (upload.filename or "").lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail=f"{upload.filename}: invoices must be .pdf files")
        content = await upload.read()
        if not content or len(content) > MAX_PDF_BYTES:
            raise HTTPException(status_code=400, detail=f"{upload.filename}: empty or larger than 10 MB")
        pdfs.append((_safe_name(upload.filename, taken), content))

    gstin, state = _buyer_or_400(parsed.buyer_gstin, buyer_gstin, buyer_state_code)
    run = _create_run(db, parsed.period, user, gstin, state)
    inv_dir = settings.run_invoices_dir(run.id)
    inv_dir.mkdir(parents=True, exist_ok=True)
    for name, content in pdfs:
        (inv_dir / name).write_bytes(content)
    settings.run_gstr2b_path(run.id).write_bytes(gstr2b_bytes)

    background.add_task(pipeline.process_run, run.id)
    return RunCreated(run_id=str(run.id))


@router.post("/sample", response_model=RunCreated, status_code=201)
def create_sample_run(
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> RunCreated:
    """Start a run with the bundled files in data/sample."""
    sample = settings.sample_dir
    pdfs = sorted((sample / "invoices").glob("*.pdf"))
    gstr2b_file = sample / "gstr2b.json"
    if not pdfs or not gstr2b_file.exists():
        raise HTTPException(
            status_code=404,
            detail="Sample data not found. Run: python -m scripts.generate_sample_data",
        )
    parsed = parse_gstr2b(gstr2b_file.read_bytes())
    gstin, state = _buyer_or_400(parsed.buyer_gstin, None, None)
    run = _create_run(db, parsed.period, user, gstin, state)
    inv_dir = settings.run_invoices_dir(run.id)
    inv_dir.mkdir(parents=True, exist_ok=True)
    for pdf in pdfs:
        shutil.copyfile(pdf, inv_dir / pdf.name)
    shutil.copyfile(gstr2b_file, settings.run_gstr2b_path(run.id))

    background.add_task(pipeline.process_run, run.id)
    return RunCreated(run_id=str(run.id))


@router.get("", response_model=list[RunOut])
def list_runs(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[Run]:
    stmt = select(Run).where(Run.user_id == user.id).order_by(Run.created_at.desc()).limit(100)
    return list(db.scalars(stmt))


@router.get("/{run_id}", response_model=RunDetail)
def get_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> RunDetail:
    return _detail(db, owned_run(db, run_id, user))


@router.get("/{run_id}/invoices", response_model=list[InvoiceOut])
def list_invoices(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Invoice]:
    """Books invoices after extraction, including rows the AI could not read."""
    run = owned_run(db, run_id, user)
    stmt = select(Invoice).where(Invoice.run_id == run.id).order_by(Invoice.id)
    return list(db.scalars(stmt))


@router.patch("/{run_id}/invoices/{invoice_id}", response_model=InvoiceOut)
def update_invoice(
    run_id: uuid.UUID,
    invoice_id: int,
    payload: InvoiceUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Invoice:
    run = owned_run(db, run_id, user)
    if run.status != RunStatus.AWAITING_REVIEW:
        raise HTTPException(status_code=409, detail=f"Invoices can only be edited while the run is AWAITING_REVIEW (now {run.status})")
    invoice = db.get(Invoice, invoice_id)
    if invoice is None or invoice.run_id != run.id:
        raise HTTPException(status_code=404, detail="Invoice not found")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="No fields to update")
    for field, value in changes.items():
        setattr(invoice, field, value)
    _sync_extraction(invoice)
    db.commit()
    db.refresh(invoice)
    return invoice


@router.post("/{run_id}/continue", response_model=RunOut)
def continue_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Run:
    """Leave the review pause and run validate_and_match → explain → draft_emails."""
    run = owned_run(db, run_id, user)
    if run.status != RunStatus.AWAITING_REVIEW:
        raise HTTPException(status_code=409, detail=f"Run is {run.status}, not AWAITING_REVIEW")
    try:
        pipeline.continue_after_review(run_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Continue failed: {exc}") from exc
    db.expire_all()
    return owned_run(db, run_id, user)
