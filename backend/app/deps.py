"""Shared FastAPI dependencies: the logged-in user, and runs they own."""

import uuid

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.auth import token_from_request, user_from_token
from app.db import get_db
from app.models import EmailDraft, Run, User


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = token_from_request(request.cookies, request.headers.get("authorization"))
    user = user_from_token(db, token)
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


def owned_run(db: Session, run_id: uuid.UUID, user: User) -> Run:
    run = db.get(Run, run_id)
    if run is None or run.user_id != user.id:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


def owned_email(db: Session, email_id: int, user: User) -> EmailDraft:
    email = db.get(EmailDraft, email_id)
    if email is None:
        raise HTTPException(status_code=404, detail="Email draft not found")
    run = db.get(Run, email.run_id)
    if run is None or run.user_id != user.id:
        raise HTTPException(status_code=404, detail="Email draft not found")
    return email
