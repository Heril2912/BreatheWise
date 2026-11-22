import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    generate_csrf_token,
    generate_recovery_codes,
    generate_session_token,
    hash_password,
    hash_recovery_code,
    hash_session_token,
    normalize_email,
    verify_dummy_password,
    verify_password,
    verify_recovery_code,
)
from app.modules.identity.models import RecoveryCode, User
from app.modules.identity.models import Session as DbSession
from app.modules.identity.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    RecoverRequest,
    RegenerateCodesRequest,
    RegisterRequest,
)


def utc_now() -> datetime:
    return datetime.now(UTC)


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


class IdentityService:
    @staticmethod
    def validate_password_policy(password: str) -> None:
        if len(password) < settings.PASSWORD_MIN_LENGTH:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Password must be at least {settings.PASSWORD_MIN_LENGTH} characters long.",
            )

    @staticmethod
    def create_session(
        db: Session,
        user: User,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> tuple[str, str, DbSession]:
        raw_token = generate_session_token()
        csrf_token = generate_csrf_token()
        token_hash = hash_session_token(raw_token)
        now = utc_now()
        expires_at = now + timedelta(seconds=settings.SESSION_ABSOLUTE_TIMEOUT_SECONDS)

        session = DbSession(
            user_id=user.id,
            session_token_hash=token_hash,
            csrf_token=csrf_token,
            ip_address=ip_address,
            user_agent=user_agent,
            created_at=now,
            last_activity_at=now,
            expires_at=expires_at,
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        return raw_token, csrf_token, session

    @classmethod
    def register_user(
        cls,
        db: Session,
        req: RegisterRequest,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> tuple[User, list[str], str, str]:
        cls.validate_password_policy(req.password)
        norm_email = normalize_email(req.email)

        # Check existing user
        existing = db.execute(
            select(User).where(User.normalized_email == norm_email)
        ).scalar_one_or_none()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email address already exists.",
            )

        hashed_pw = hash_password(req.password)
        user = User(
            display_name=req.display_name.strip(),
            email=req.email.strip(),
            normalized_email=norm_email,
            password_hash=hashed_pw,
            email_verified_at=None,
            recovery_codes_acknowledged_at=None,
        )
        db.add(user)
        db.flush()

        # Generate 10 recovery codes
        raw_codes = generate_recovery_codes(10)
        batch_id = uuid.uuid4()
        now = utc_now()
        for code in raw_codes:
            code_hash = hash_recovery_code(code)
            rec_code = RecoveryCode(
                user_id=user.id,
                batch_id=batch_id,
                code_hash=code_hash,
                created_at=now,
            )
            db.add(rec_code)

        db.commit()
        db.refresh(user)

        # Create session
        raw_token, csrf_token, _ = cls.create_session(db, user, ip_address, user_agent)
        return user, raw_codes, raw_token, csrf_token

    @classmethod
    def authenticate_user(
        cls,
        db: Session,
        req: LoginRequest,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> tuple[User, str, str]:
        norm_email = normalize_email(req.email)
        user = db.execute(
            select(User).where(User.normalized_email == norm_email)
        ).scalar_one_or_none()

        if not user:
            verify_dummy_password()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

        if not verify_password(req.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

        raw_token, csrf_token, _ = cls.create_session(db, user, ip_address, user_agent)
        return user, raw_token, csrf_token

    @staticmethod
    def get_session_and_user(db: Session, raw_token: str) -> tuple[User, DbSession]:
        token_hash = hash_session_token(raw_token)
        session = db.execute(
            select(DbSession).where(
                DbSession.session_token_hash == token_hash,
                DbSession.revoked_at.is_(None),
            )
        ).scalar_one_or_none()

        if not session:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required.",
            )

        now = utc_now()
        expires_at = ensure_utc(session.expires_at)
        last_activity_at = ensure_utc(session.last_activity_at)

        # Check absolute expiry
        if expires_at and now > expires_at:
            session.revoked_at = now
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session has expired. Please sign in again.",
            )

        # Check idle timeout
        if last_activity_at:
            idle_seconds = (now - last_activity_at).total_seconds()
            if idle_seconds > settings.SESSION_IDLE_TIMEOUT_SECONDS:
                session.revoked_at = now
                db.commit()
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session timed out due to inactivity.",
                )

        # Update last activity
        session.last_activity_at = now
        db.commit()

        user = db.get(User, session.user_id)
        if not user:
            session.revoked_at = now
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found.",
            )

        return user, session

    @staticmethod
    def logout_session(db: Session, session: DbSession) -> None:
        session.revoked_at = utc_now()
        db.commit()

    @staticmethod
    def logout_all_sessions(db: Session, user: User, current_password: str) -> None:
        if not verify_password(current_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Current password is incorrect.",
            )
        now = utc_now()
        db.execute(
            update(DbSession)
            .where(DbSession.user_id == user.id, DbSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()

    @classmethod
    def change_password(
        cls,
        db: Session,
        user: User,
        current_session: DbSession,
        req: ChangePasswordRequest,
    ) -> None:
        if not verify_password(req.current_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Current password is incorrect.",
            )

        cls.validate_password_policy(req.new_password)
        user.password_hash = hash_password(req.new_password)

        # Revoke all other active sessions for this user
        now = utc_now()
        db.execute(
            update(DbSession)
            .where(
                DbSession.user_id == user.id,
                DbSession.id != current_session.id,
                DbSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        db.commit()

    @staticmethod
    def regenerate_recovery_codes(
        db: Session, user: User, req: RegenerateCodesRequest
    ) -> list[str]:
        if not verify_password(req.current_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Current password is incorrect.",
            )

        now = utc_now()
        # Invalidate old recovery codes
        db.execute(
            update(RecoveryCode)
            .where(
                RecoveryCode.user_id == user.id,
                RecoveryCode.invalidated_at.is_(None),
            )
            .values(invalidated_at=now)
        )

        # Generate 10 new codes
        raw_codes = generate_recovery_codes(10)
        batch_id = uuid.uuid4()
        for code in raw_codes:
            code_hash = hash_recovery_code(code)
            rec_code = RecoveryCode(
                user_id=user.id,
                batch_id=batch_id,
                code_hash=code_hash,
                created_at=now,
            )
            db.add(rec_code)

        user.recovery_codes_acknowledged_at = None
        db.commit()
        return raw_codes

    @staticmethod
    def acknowledge_recovery_codes(db: Session, user: User) -> None:
        user.recovery_codes_acknowledged_at = utc_now()
        db.commit()

    @classmethod
    def recover_account(cls, db: Session, req: RecoverRequest) -> None:
        cls.validate_password_policy(req.new_password)
        norm_email = normalize_email(req.email)

        user = db.execute(
            select(User).where(User.normalized_email == norm_email)
        ).scalar_one_or_none()

        if not user:
            verify_dummy_password()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid recovery code or account details.",
            )

        # Look for valid active codes for this user with row locking
        active_codes = (
            db.execute(
                select(RecoveryCode)
                .where(
                    RecoveryCode.user_id == user.id,
                    RecoveryCode.consumed_at.is_(None),
                    RecoveryCode.invalidated_at.is_(None),
                )
                .with_for_update()
            )
            .scalars()
            .all()
        )

        matched_code: RecoveryCode | None = None
        for code_record in active_codes:
            if verify_recovery_code(req.recovery_code, code_record.code_hash):
                matched_code = code_record
                break

        if not matched_code:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid recovery code or account details.",
            )

        now = utc_now()
        # Atomically consume the single code
        matched_code.consumed_at = now
        user.password_hash = hash_password(req.new_password)

        # Revoke all existing sessions for this user
        db.execute(
            update(DbSession)
            .where(DbSession.user_id == user.id, DbSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
