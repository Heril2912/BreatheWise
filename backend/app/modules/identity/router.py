from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import auth_rate_limiter, recovery_rate_limiter
from app.core.security import generate_csrf_token
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.identity.schemas import (
    ChangePasswordRequest,
    CsrfResponse,
    LoginRequest,
    LoginResponse,
    LogoutAllRequest,
    RecoverRequest,
    RegenerateCodesRequest,
    RegenerateCodesResponse,
    RegisterRequest,
    RegisterResponse,
    SessionResponse,
    SuccessResponse,
    UserResponse,
)
from app.modules.identity.service import IdentityService

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def set_auth_cookies(response: Response, session_token: str, csrf_token: str) -> None:
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=session_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        path="/",
        max_age=settings.SESSION_ABSOLUTE_TIMEOUT_SECONDS,
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        path="/",
        max_age=settings.SESSION_ABSOLUTE_TIMEOUT_SECONDS,
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key=settings.SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key=settings.CSRF_COOKIE_NAME, path="/")


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def get_current_user_and_session(
    request: Request,
    db: Session = Depends(get_db),
) -> tuple[User, DbSession]:
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ", 1)[1].strip()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    return IdentityService.get_session_and_user(db, token)


def verify_csrf(
    request: Request,
    x_csrf_token: str | None = Header(None, alias="X-CSRF-Token"),
) -> None:
    """Validate CSRF token header against cookie and verify request origin."""
    origin = request.headers.get("origin")
    if (
        origin
        and settings.FRONTEND_ORIGIN
        and origin not in (settings.FRONTEND_ORIGIN, "http://localhost:5173")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-origin request rejected.",
        )

    csrf_cookie = request.cookies.get(settings.CSRF_COOKIE_NAME)
    if not x_csrf_token or not csrf_cookie or x_csrf_token != csrf_cookie:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token validation failed.",
        )


def to_user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        display_name=user.display_name,
        email=user.email,
        email_verified=user.email_verified_at is not None,
        recovery_codes_acknowledged=user.recovery_codes_acknowledged_at is not None,
    )


@router.get("/csrf", response_model=CsrfResponse)
def get_csrf_token(response: Response) -> CsrfResponse:
    token = generate_csrf_token()
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=token,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        path="/",
        max_age=settings.SESSION_ABSOLUTE_TIMEOUT_SECONDS,
    )
    return CsrfResponse(csrf_token=token)


@router.post("/register", response_model=RegisterResponse)
def register(
    req: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> RegisterResponse:
    ip = get_client_ip(request)
    if not auth_rate_limiter.is_allowed(f"register:{ip}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many registration attempts. Please wait a moment.",
        )

    user_agent = request.headers.get("user-agent")
    user, codes, session_token, csrf_token = IdentityService.register_user(
        db, req, ip_address=ip, user_agent=user_agent
    )
    set_auth_cookies(response, session_token, csrf_token)

    return RegisterResponse(
        user=to_user_response(user),
        recovery_codes=codes,
    )


@router.post("/login", response_model=LoginResponse)
def login(
    req: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> LoginResponse:
    ip = get_client_ip(request)
    rate_key = f"login:{ip}:{req.email.lower()}"
    if not auth_rate_limiter.is_allowed(rate_key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many sign-in attempts. Please try again shortly.",
        )

    user_agent = request.headers.get("user-agent")
    user, session_token, csrf_token = IdentityService.authenticate_user(
        db, req, ip_address=ip, user_agent=user_agent
    )
    set_auth_cookies(response, session_token, csrf_token)

    return LoginResponse(
        user=to_user_response(user),
        active_household=None,
    )


@router.get("/me", response_model=SessionResponse)
def get_current_user(
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
) -> SessionResponse:
    user, _ = auth
    return SessionResponse(
        user=to_user_response(user),
        active_household=None,
    )


@router.post("/logout", response_model=SuccessResponse)
def logout(
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> SuccessResponse:
    _, session = auth
    IdentityService.logout_session(db, session)
    clear_auth_cookies(response)
    return SuccessResponse(success=True, message="Logged out successfully.")


@router.post("/logout-all", response_model=SuccessResponse)
def logout_all(
    req: LogoutAllRequest,
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> SuccessResponse:
    user, _ = auth
    IdentityService.logout_all_sessions(db, user, req.current_password)
    clear_auth_cookies(response)
    return SuccessResponse(
        success=True, message="Signed out of all devices successfully."
    )


@router.post("/password/change", response_model=SuccessResponse)
def change_password(
    req: ChangePasswordRequest,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> SuccessResponse:
    user, session = auth
    IdentityService.change_password(db, user, session, req)
    return SuccessResponse(success=True, message="Password updated successfully.")


@router.post("/recovery-codes/regenerate", response_model=RegenerateCodesResponse)
def regenerate_recovery_codes(
    req: RegenerateCodesRequest,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> RegenerateCodesResponse:
    user, _ = auth
    new_codes = IdentityService.regenerate_recovery_codes(db, user, req)
    return RegenerateCodesResponse(recovery_codes=new_codes)


@router.post("/recovery-codes/acknowledge", response_model=SuccessResponse)
def acknowledge_recovery_codes(
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> SuccessResponse:
    user, _ = auth
    IdentityService.acknowledge_recovery_codes(db, user)
    return SuccessResponse(success=True, message="Recovery codes confirmed and saved.")


@router.post("/recover", response_model=SuccessResponse)
def recover(
    req: RecoverRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> SuccessResponse:
    ip = get_client_ip(request)
    if not recovery_rate_limiter.is_allowed(f"recover:{ip}:{req.email.lower()}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many recovery attempts. Please try again later.",
        )

    IdentityService.recover_account(db, req)
    clear_auth_cookies(response)
    return SuccessResponse(
        success=True,
        message="Password reset successfully. Please log in with your new password.",
    )
