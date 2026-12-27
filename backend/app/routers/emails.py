"""Email draft review and approval. Emails are never sent from this app."""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, owned_email, owned_run
from app.models import EmailDraft, EmailStatus, Run, RunStatus, User
from app.schemas import EmailOut, EmailUpdate, RunOut
from app.services import pipeline

router = APIRouter(tags=["emails"])


@router.get("/runs/{run_id}/emails", response_model=list[EmailOut])
def list_emails(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[EmailDraft]:
    owned_run(db, run_id, user)
    stmt = select(EmailDraft).where(EmailDraft.run_id == run_id).order_by(EmailDraft.supplier_name, EmailDraft.id)
    return list(db.scalars(stmt))


@router.put("/emails/{email_id}", response_model=EmailOut)
def update_email(
    email_id: int,
    payload: EmailUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> EmailDraft:
    email = owned_email(db, email_id, user)
    if email.status != EmailStatus.DRAFT:
        raise HTTPException(status_code=409, detail="Only DRAFT emails can be edited")
    if payload.subject is not None:
        email.subject = payload.subject
    if payload.body is not None:
        email.body = payload.body
    db.commit()
    db.refresh(email)
    return email


@router.post("/emails/{email_id}/approve", response_model=EmailOut)
def approve_email(
    email_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> EmailDraft:
    email = owned_email(db, email_id, user)
    email.status = EmailStatus.APPROVED
    db.commit()
    db.refresh(email)
    return email


@router.post("/runs/{run_id}/resume", response_model=RunOut)
def resume(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Run:
    run = owned_run(db, run_id, user)
    if run.status != RunStatus.AWAITING_APPROVAL:
        raise HTTPException(status_code=409, detail=f"Run is {run.status}, not AWAITING_APPROVAL")
    drafts = list(db.scalars(select(EmailDraft).where(EmailDraft.run_id == run_id)))
    pending = [d.supplier_name or d.supplier_gstin for d in drafts if d.status != EmailStatus.APPROVED]
    if pending:
        raise HTTPException(status_code=409, detail=f"Approve every email first. Still in draft: {', '.join(pending)}")
    try:
        pipeline.resume_run(run_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Resume failed: {exc}") from exc
    db.expire_all()
    return owned_run(db, run_id, user)
