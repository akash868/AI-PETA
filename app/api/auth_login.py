from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.services.captcha_service import validate_captcha
from app.schemas.user_schema import (
    BlockedAccountResetRequest,
    CurrentUserResponse,
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    TokenResponse,
    VerifyForgotPasswordOtpRequest,
    CreateNewPasswordRequest,
    RefreshTokenResponse
)
from app.services.auth_service import (
    AuthService,
    create_new_password,
    forgot_password,
    login_user,
    logout_user,
    refresh_tokens,
    reset_blocked_account_password,
    verify_forgot_password_otp,
)

 
router = APIRouter(prefix="/auth", tags=["Auth"])
 
 
@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db)
):
    validate_captcha(payload.captcha_id, payload.captcha_answer)
    return login_user(db, payload)
 
 
@router.post("/refresh", response_model=RefreshTokenResponse)
def refresh(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db)
):
    return refresh_tokens(db, payload)
 
 
@router.post("/logout")
def logout(
    payload: LogoutRequest,
    db: Session = Depends(get_db)
):
    return logout_user(db, payload)
 
 
@router.post("/forgot-password")
def forgot_password_route(
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db)
):
    return forgot_password(db, payload)

@router.post("/verify-forgot-password-otp")
def verify_forgot_password_otp_route(
    payload: VerifyForgotPasswordOtpRequest,
    db: Session = Depends(get_db)
):
    return verify_forgot_password_otp(db, payload)


@router.post("/reset-blocked-account-password")
def reset_blocked_account_password_route(
    payload: BlockedAccountResetRequest,
    db: Session = Depends(get_db)
):
    return reset_blocked_account_password(db, payload)
 

@router.post("/create-new-password")
def create_new_password_route(
    request: CreateNewPasswordRequest,
    db: Session = Depends(get_db)
):
    return create_new_password(
        db,
        request
    )
 
@router.get("/me", response_model=CurrentUserResponse)
def me(current_user=Depends(get_current_user)):
    """Validates the bearer token and echoes back the identity behind it.

    The frontend calls this on startup before rendering any protected page, so a
    token that is expired, revoked, or belongs to a now-inactive user fails here
    instead of being trusted from storage.
    """
    return CurrentUserResponse(
        id=current_user.id,
        full_name=current_user.full_name,
        email=current_user.email,
        phone_number=current_user.phone_number,
        role_id=current_user.role_id,
        role_name=(
            current_user.role.name.strip().lower()
            if current_user.role
            else None
        ),
    )
 
 
