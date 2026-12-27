"""Register, log in, log out. No email verification and no OAuth."""

import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import end_session, hash_password, start_session, token_from_request, verify_password
from app.db import get_db
from app.deps import get_current_user
from app.models import User

router = APIRouter(tags=["auth"])

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthIn(BaseModel):
    email: str
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        text = value.strip().lower()
        if not _EMAIL.fullmatch(text):
            raise ValueError("Enter a valid email address")
        return text


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str

    @field_validator("id", mode="before")
    @classmethod
    def _id(cls, value: object) -> str:
        return str(value)


def _secure(request: Request) -> bool:
    return request.url.scheme == "https"


@router.post("/auth/register", response_model=UserOut, status_code=201)
def register(payload: AuthIn, request: Request, response: Response, db: Session = Depends(get_db)) -> User:
    user = User(email=payload.email, password_hash=hash_password(payload.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists") from None
    db.refresh(user)
    start_session(db, user, response, secure=_secure(request))
    return user


@router.post("/auth/login", response_model=UserOut)
def login(payload: AuthIn, request: Request, response: Response, db: Session = Depends(get_db)) -> User:
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    start_session(db, user, response, secure=_secure(request))
    return user


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> Response:
    end_session(db, token_from_request(request.cookies, request.headers.get("authorization")), response)
    response.status_code = 204
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user
