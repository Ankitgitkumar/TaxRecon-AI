"""Passwords and server-side sessions.

The browser stores a random token in an httpOnly cookie (and may send the same token as
`Authorization: Bearer`). The token is looked up in `auth_sessions`; it is not a stateless JWT.
Passwords are PBKDF2-HMAC-SHA256 with a random salt and a work factor (stdlib only).
"""

import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Response
from sqlalchemy.orm import Session

from app.models import AuthSession, User, utcnow

logger = logging.getLogger(__name__)

SESSION_COOKIE = "gst_session"
SESSION_DAYS = 14
PBKDF2_ITERATIONS = 600_000
_HASH_PREFIX = "pbkdf2_sha256"


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"{_HASH_PREFIX}${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        prefix, rounds, salt_hex, digest_hex = stored.split("$", 3)
        if prefix != _HASH_PREFIX:
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(rounds))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest, expected)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def user_from_token(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    row = db.get(AuthSession, token)
    if row is None:
        return None
    if _as_utc(row.expires_at) <= datetime.now(timezone.utc):
        db.delete(row)
        db.commit()
        return None
    return db.get(User, row.user_id)


def start_session(db: Session, user: User, response: Response, *, secure: bool) -> None:
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(
        token=token,
        user_id=user.id,
        expires_at=utcnow() + timedelta(days=SESSION_DAYS),
    ))
    db.commit()
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=secure,
        max_age=SESSION_DAYS * 24 * 60 * 60,
        path="/",
    )


def end_session(db: Session, token: str | None, response: Response) -> None:
    if token:
        row = db.get(AuthSession, token)
        if row is not None:
            db.delete(row)
            db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/", samesite="lax")


def token_from_request(cookies: dict, authorization: str | None) -> str | None:
    cookie = cookies.get(SESSION_COOKIE)
    if cookie:
        return cookie
    if authorization and authorization.lower().startswith("bearer "):
        bearer = authorization[7:].strip()
        return bearer or None
    return None


