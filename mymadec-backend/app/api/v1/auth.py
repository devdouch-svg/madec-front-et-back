from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.dependencies import get_db
from app.core.exceptions import BadRequestException, UnauthorizedException
from app.core.permissions import require_human_user
from app.core.security import hash_password, verify_password
from app.core.rate_limits import (
    change_password_rate_limit,
    check_login_failures,
    login_rate_limit,
    record_login_failure,
    refresh_rate_limit,
    reset_confirm_rate_limit,
    reset_password_rate_limit,
)
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    PasswordResetRequestResponse,
    RefreshRequest,
    TokenResponse,
)
from app.schemas.common import MessageResponse
from app.services import auth as auth_svc
from app.services import sessions
from app.services.email import send_password_reset_email, send_password_changed_email

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(
    login_data: LoginRequest,
    db: Session = Depends(get_db),
    _rl: None = Depends(login_rate_limit),
):
    check_login_failures(login_data.matricule)
    try:
        user = auth_svc.authenticate(db, login_data.matricule, login_data.password)
    except UnauthorizedException:
        record_login_failure(login_data.matricule)
        raise
    return auth_svc.issue_tokens(db, user)


@router.post("/logout", response_model=MessageResponse)
def logout(db: Session = Depends(get_db), current_user=Depends(require_human_user)):
    sessions.revoke_session(db, current_user.session_id)
    return {"message": "Logged out successfully"}


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    refresh_data: RefreshRequest,
    db: Session = Depends(get_db),
    _rl: None = Depends(refresh_rate_limit),
):
    return auth_svc.refresh_access_token(db, refresh_data.refresh_token)


@router.post("/reset-password/request", response_model=PasswordResetRequestResponse)
def reset_password_request(
    reset_data: PasswordResetRequest,
    db: Session = Depends(get_db),
    _rl: None = Depends(reset_password_rate_limit),
):
    if (
        reset_data.supports_login_prompt
        and not (reset_data.user_login or "").strip()
        and len(auth_svc.reset_accounts(db, reset_data.email)) > 1
    ):
        return {
            "message": "Several accounts use this email: enter your login",
            "requires_login": True,
        }
    for user, token in auth_svc.create_reset_tokens(db, reset_data.email, reset_data.user_login):
        sent = send_password_reset_email(user.email, user.full_name, token, login=user.user_login)
        if not sent:
            from app.core.logging import logger
            logger.error("Password reset token created for %s but email was not sent", user.email)
    # Always return success to prevent user enumeration
    return {"message": "If that email is registered, a reset code has been sent"}


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    change_data: ChangePasswordRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_human_user),
    _rl: None = Depends(change_password_rate_limit),
):
    """Logged-in user changes their own password."""
    if not verify_password(change_data.current_password, current_user.hashed_password):
        # 400, not 401: the session is fine, clients must not treat this as expired.
        raise BadRequestException("Current password is incorrect")
    current_user.hashed_password = hash_password(change_data.new_password)
    db.commit()
    sessions.revoke_user_sessions(db, current_user.id, keep=current_user.session_id)
    send_password_changed_email(current_user.email, current_user.full_name, role=current_user.role)
    return {"message": "Password changed successfully"}


@router.post("/reset-password/confirm", response_model=MessageResponse)
def reset_password_confirm(
    confirm_data: PasswordResetConfirm,
    db: Session = Depends(get_db),
    _rl: None = Depends(reset_confirm_rate_limit),
):
    user = auth_svc.confirm_reset_token(db, confirm_data.token, confirm_data.new_password)
    send_password_changed_email(user.email, user.full_name, role=user.role)
    return {"message": "Password reset successfully"}
