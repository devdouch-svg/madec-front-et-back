"""Server-side login sessions: refresh rotation, reuse detection, revocation."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import UnauthorizedException
from app.core.security import create_access_token, create_refresh_token, new_token_id
from app.models.user import AuthSession, PasswordResetToken, User

logger = logging.getLogger("mymadec.audit")

# Two tabs/requests may present the same refresh token almost simultaneously.
REUSE_GRACE_SECONDS = 20


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _tokens(user: User, session_id: str, jti: str) -> dict:
    extra = {"role": user.role, "email": user.email, "sid": session_id}
    return {
        "access_token": create_access_token(user.id, extra),
        "refresh_token": create_refresh_token(user.id, session_id, jti),
        "token_type": "bearer",
    }


def open_session(db: Session, user: User) -> dict:
    now = _now()
    db.query(AuthSession).filter(
        AuthSession.user_id == user.id, AuthSession.expires_at < now
    ).delete(synchronize_session=False)
    session = AuthSession(
        id=new_token_id(),
        user_id=user.id,
        refresh_jti=new_token_id(),
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(session)
    db.commit()
    return _tokens(user, session.id, session.refresh_jti)


def is_active_session(db: Session, session_id: str, user_id: int) -> bool:
    session = db.get(AuthSession, session_id)
    return bool(session and session.user_id == user_id and session.revoked_at is None)


def rotate_session(db: Session, user: User, session_id: str, jti: str) -> dict:
    now = _now()
    new_jti = new_token_id()
    # Conditional update: only one request can consume a given refresh token.
    rotated = (
        db.query(AuthSession)
        .filter(
            AuthSession.id == session_id,
            AuthSession.user_id == user.id,
            AuthSession.refresh_jti == jti,
            AuthSession.revoked_at.is_(None),
        )
        .update(
            {
                AuthSession.refresh_jti: new_jti,
                AuthSession.previous_jti: jti,
                AuthSession.rotated_at: now,
                AuthSession.expires_at: now
                + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            },
            synchronize_session=False,
        )
    )
    db.commit()
    if rotated:
        return _tokens(user, session_id, new_jti)

    session = db.get(AuthSession, session_id)
    if not session or session.user_id != user.id or session.revoked_at is not None:
        raise UnauthorizedException("Session expired or revoked")
    rotated_at = session.rotated_at
    if rotated_at is not None and rotated_at.tzinfo is None:  # SQLite drops the zone
        rotated_at = rotated_at.replace(tzinfo=timezone.utc)
    if (
        session.previous_jti == jti
        and rotated_at is not None
        and now - rotated_at <= timedelta(seconds=REUSE_GRACE_SECONDS)
    ):
        return _tokens(user, session.id, session.refresh_jti)

    session.revoked_at = now
    db.commit()
    logger.warning("Refresh token reuse for user %s: session revoked", user.id)
    raise UnauthorizedException("Session expired or revoked")


def revoke_session(db: Session, session_id: str) -> None:
    db.query(AuthSession).filter(
        AuthSession.id == session_id, AuthSession.revoked_at.is_(None)
    ).update({AuthSession.revoked_at: _now()}, synchronize_session=False)
    db.commit()


def revoke_user_sessions(db: Session, user_id: int, keep: Optional[str] = None) -> None:
    """End every session of a user and void pending password-reset links."""
    query = db.query(AuthSession).filter(
        AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None)
    )
    if keep:
        query = query.filter(AuthSession.id != keep)
    query.update({AuthSession.revoked_at: _now()}, synchronize_session=False)
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user_id, PasswordResetToken.used == False  # noqa: E712
    ).update({PasswordResetToken.used: True}, synchronize_session=False)
    db.commit()
