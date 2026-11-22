import hashlib
import json
import secrets
import uuid
import zoneinfo
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.modules.households.models import (
    Household,
    HouseholdCreationIdempotency,
    HouseholdInvitation,
    Membership,
)
from app.modules.households.schemas import (
    CreateHouseholdRequest,
    HouseholdSummary,
    InvitationMetadata,
    MemberDirectoryEntry,
)
from app.modules.identity.models import User


def utc_now() -> datetime:
    return datetime.now(UTC)


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def hash_invitation_token(raw_token: str) -> str:
    """Hash the 256-bit cryptographically secure invitation token."""
    return hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()


class HouseholdService:
    @staticmethod
    def validate_name(name: str) -> str:
        trimmed = name.strip()
        if not trimmed:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Household name cannot be empty.",
            )
        if len(trimmed) > 120:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Household name cannot exceed 120 characters.",
            )
        return trimmed

    @staticmethod
    def validate_timezone(tz_name: str) -> str:
        trimmed = tz_name.strip()
        if not trimmed or trimmed not in zoneinfo.available_timezones():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid IANA time zone identifier.",
            )
        return trimmed

    @classmethod
    def create_household(
        cls,
        db: Session,
        creator: User,
        req: CreateHouseholdRequest,
        idempotency_key: str | None = None,
    ) -> tuple[Household, Membership]:
        valid_name = cls.validate_name(req.name)
        valid_tz = cls.validate_timezone(req.timezone)

        # Idempotency handling
        payload_dict = {"name": valid_name, "timezone": valid_tz}
        payload_bytes = json.dumps(payload_dict, sort_keys=True).encode("utf-8")
        payload_hash = hashlib.sha256(payload_bytes).hexdigest()

        if idempotency_key:
            clean_key = idempotency_key.strip()
            existing_record = db.execute(
                select(HouseholdCreationIdempotency).where(
                    HouseholdCreationIdempotency.user_id == creator.id,
                    HouseholdCreationIdempotency.idempotency_key == clean_key,
                )
            ).scalar_one_or_none()

            if existing_record:
                if existing_record.payload_hash != payload_hash:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Idempotency key reused with different payload.",
                    )
                # Same key and payload: return existing household & membership
                household = db.get(Household, existing_record.household_id)
                if household:
                    membership = db.execute(
                        select(Membership).where(
                            Membership.household_id == household.id,
                            Membership.user_id == creator.id,
                        )
                    ).scalar_one_or_none()
                    if membership:
                        return household, membership

        # Transactionally create Household and Administrator Membership
        now = utc_now()
        household = Household(
            name=valid_name,
            timezone=valid_tz,
            created_at=now,
            updated_at=now,
        )
        db.add(household)
        db.flush()

        membership = Membership(
            household_id=household.id,
            user_id=creator.id,
            role="administrator",
            status="active",
            created_at=now,
            updated_at=now,
        )
        db.add(membership)

        if idempotency_key:
            idemp = HouseholdCreationIdempotency(
                user_id=creator.id,
                idempotency_key=idempotency_key.strip(),
                payload_hash=payload_hash,
                household_id=household.id,
                created_at=now,
            )
            db.add(idemp)

        db.commit()
        db.refresh(household)
        db.refresh(membership)
        return household, membership

    @staticmethod
    def get_user_households(db: Session, user_id: uuid.UUID) -> list[HouseholdSummary]:
        results = db.execute(
            select(Household, Membership.role)
            .join(Membership, Membership.household_id == Household.id)
            .where(
                Membership.user_id == user_id,
                Membership.status == "active",
            )
            .order_by(Household.created_at.desc())
        ).all()

        summaries: list[HouseholdSummary] = []
        for hh, role in results:
            summaries.append(
                HouseholdSummary(
                    id=hh.id,
                    name=hh.name,
                    timezone=hh.timezone,
                    created_at=hh.created_at,
                    role=role,
                )
            )
        return summaries

    @staticmethod
    def get_membership(
        db: Session, user_id: uuid.UUID, household_id: uuid.UUID
    ) -> tuple[Household, Membership]:
        result = db.execute(
            select(Household, Membership)
            .join(Membership, Membership.household_id == Household.id)
            .where(
                Household.id == household_id,
                Membership.user_id == user_id,
                Membership.status == "active",
            )
        ).first()

        if not result:
            # 404 to avoid leaking whether household exists
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Household not found or access denied.",
            )

        return result[0], result[1]

    @staticmethod
    def require_admin(
        db: Session, user_id: uuid.UUID, household_id: uuid.UUID
    ) -> tuple[Household, Membership]:
        household, membership = HouseholdService.get_membership(
            db, user_id, household_id
        )
        if membership.role != "administrator":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator permissions required.",
            )
        return household, membership

    @staticmethod
    def get_members(
        db: Session, user_id: uuid.UUID, household_id: uuid.UUID
    ) -> list[MemberDirectoryEntry]:
        # Validate current user is active member
        HouseholdService.get_membership(db, user_id, household_id)

        # Query all active adult members in household
        rows = db.execute(
            select(Membership, User.display_name)
            .join(User, User.id == Membership.user_id)
            .where(
                Membership.household_id == household_id,
                Membership.status == "active",
            )
            .order_by(Membership.created_at.asc())
        ).all()

        directory: list[MemberDirectoryEntry] = []
        for membership, display_name in rows:
            directory.append(
                MemberDirectoryEntry(
                    user_id=membership.user_id,
                    display_name=display_name,
                    role=membership.role,
                    is_current_user=(membership.user_id == user_id),
                )
            )
        return directory

    # --- INVITATION METHODS ---

    @classmethod
    def create_invitation(
        cls,
        db: Session,
        admin_user: User,
        household_id: uuid.UUID,
        expiry_days: int = 7,
    ) -> tuple[HouseholdInvitation, str]:
        # Require caller is active administrator
        cls.require_admin(db, admin_user.id, household_id)

        # Generate 256 bits of cryptographic randomness (32 bytes = 43 chars urlsafe)
        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_invitation_token(raw_token)
        now = utc_now()
        expires_at = now + timedelta(days=expiry_days)

        invitation = HouseholdInvitation(
            household_id=household_id,
            created_by_user_id=admin_user.id,
            token_hash=token_hash,
            role="member",
            created_at=now,
            expires_at=expires_at,
        )
        db.add(invitation)
        db.commit()
        db.refresh(invitation)
        return invitation, raw_token

    @classmethod
    def list_invitations(
        cls,
        db: Session,
        admin_user: User,
        household_id: uuid.UUID,
    ) -> list[InvitationMetadata]:
        cls.require_admin(db, admin_user.id, household_id)

        invitations = (
            db.execute(
                select(HouseholdInvitation)
                .where(HouseholdInvitation.household_id == household_id)
                .order_by(HouseholdInvitation.created_at.desc())
            )
            .scalars()
            .all()
        )

        now = utc_now()
        results: list[InvitationMetadata] = []
        for inv in invitations:
            # Determine lifecycle status
            exp = ensure_utc(inv.expires_at)
            if inv.revoked_at is not None:
                inv_status = "revoked"
            elif inv.accepted_at is not None:
                inv_status = "accepted"
            elif exp and now > exp:
                inv_status = "expired"
            else:
                inv_status = "pending"

            results.append(
                InvitationMetadata(
                    id=inv.id,
                    household_id=inv.household_id,
                    role=inv.role,
                    created_at=inv.created_at,
                    expires_at=inv.expires_at,
                    status=inv_status,
                )
            )
        return results

    @classmethod
    def revoke_invitation(
        cls,
        db: Session,
        admin_user: User,
        household_id: uuid.UUID,
        invitation_id: uuid.UUID,
    ) -> None:
        cls.require_admin(db, admin_user.id, household_id)

        invitation = db.execute(
            select(HouseholdInvitation).where(
                HouseholdInvitation.id == invitation_id,
                HouseholdInvitation.household_id == household_id,
            )
        ).scalar_one_or_none()

        if not invitation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invitation not found.",
            )

        # Cannot turn an accepted invitation into a revocation / member removal
        if invitation.accepted_at is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot revoke an already accepted invitation.",
            )

        if invitation.revoked_at is None:
            invitation.revoked_at = utc_now()
            db.commit()

    @staticmethod
    def review_invitation(
        db: Session,
        raw_token: str,
    ) -> tuple[Household, HouseholdInvitation]:
        token_hash = hash_invitation_token(raw_token)
        invitation = db.execute(
            select(HouseholdInvitation).where(
                HouseholdInvitation.token_hash == token_hash
            )
        ).scalar_one_or_none()

        now = utc_now()
        exp = ensure_utc(invitation.expires_at) if invitation else None
        if (
            not invitation
            or invitation.revoked_at is not None
            or invitation.accepted_at is not None
            or (exp and now > exp)
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invitation is invalid, expired, or has already been used.",
            )

        # Verify creator still has active administrator authority
        creator_membership = db.execute(
            select(Membership).where(
                Membership.household_id == invitation.household_id,
                Membership.user_id == invitation.created_by_user_id,
                Membership.role == "administrator",
                Membership.status == "active",
            )
        ).scalar_one_or_none()

        if not creator_membership:
            invitation.revoked_at = now
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invitation is no longer valid.",
            )

        household = db.get(Household, invitation.household_id)
        if not household:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Household not found.",
            )

        return household, invitation

    @classmethod
    def accept_invitation(
        cls,
        db: Session,
        accepting_user: User,
        raw_token: str,
    ) -> tuple[Household, Membership, bool]:
        token_hash = hash_invitation_token(raw_token)

        # Lock invitation row with SELECT FOR UPDATE to prevent race conditions
        invitation = db.execute(
            select(HouseholdInvitation)
            .where(HouseholdInvitation.token_hash == token_hash)
            .with_for_update()
        ).scalar_one_or_none()

        now = utc_now()
        exp = ensure_utc(invitation.expires_at) if invitation else None
        if not invitation or invitation.revoked_at is not None or (exp and now > exp):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invitation is invalid, expired, or has been revoked.",
            )

        # If already accepted:
        if invitation.accepted_at is not None:
            # If accepted by the same user, return safe idempotent result
            if invitation.accepted_by_user_id == accepting_user.id:
                household = db.get(Household, invitation.household_id)
                membership = db.execute(
                    select(Membership).where(
                        Membership.household_id == invitation.household_id,
                        Membership.user_id == accepting_user.id,
                    )
                ).scalar_one_or_none()
                if household and membership and membership.status == "active":
                    return household, membership, False
            # Accepted by someone else
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This invitation has already been accepted.",
            )

        # Verify creator still has active administrator authority
        creator_membership = db.execute(
            select(Membership).where(
                Membership.household_id == invitation.household_id,
                Membership.user_id == invitation.created_by_user_id,
                Membership.role == "administrator",
                Membership.status == "active",
            )
        ).scalar_one_or_none()

        if not creator_membership:
            invitation.revoked_at = now
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invitation is no longer valid because the creator is no longer an active administrator.",
            )

        household = db.get(Household, invitation.household_id)
        if not household:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Household not found.",
            )

        # Check existing membership for accepting user in this household
        existing_membership = db.execute(
            select(Membership)
            .where(
                Membership.household_id == household.id,
                Membership.user_id == accepting_user.id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if existing_membership and existing_membership.status == "active":
            # Already active member: do not consume the invitation
            return household, existing_membership, True

        # Atomically consume invitation
        invitation.accepted_at = now
        invitation.accepted_by_user_id = accepting_user.id

        if existing_membership:
            # Reactivate previously inactive membership: ALWAYS as ordinary member!
            existing_membership.status = "active"
            existing_membership.role = "member"
            existing_membership.updated_at = now
            membership = existing_membership
        else:
            membership = Membership(
                household_id=household.id,
                user_id=accepting_user.id,
                role="member",
                status="active",
                created_at=now,
                updated_at=now,
            )
            db.add(membership)

        db.commit()
        db.refresh(household)
        db.refresh(membership)
        return household, membership, False

    # --- MEMBERSHIP ADMINISTRATION & LAST-ADMIN PROTECTION ---

    @classmethod
    def change_member_role(
        cls,
        db: Session,
        admin_user: User,
        household_id: uuid.UUID,
        target_user_id: uuid.UUID,
        new_role: str,
        current_password: str,
    ) -> Membership:
        if not verify_password(current_password, admin_user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Current password is incorrect.",
            )

        cls.require_admin(db, admin_user.id, household_id)

        # Lock all active memberships for this household to safely evaluate administrator count
        active_memberships = (
            db.execute(
                select(Membership)
                .where(
                    Membership.household_id == household_id,
                    Membership.status == "active",
                )
                .with_for_update()
            )
            .scalars()
            .all()
        )

        target_membership = next(
            (m for m in active_memberships if m.user_id == target_user_id), None
        )
        if not target_membership:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Active member not found in this household.",
            )

        # If demoting an administrator to member, check last administrator guard
        if target_membership.role == "administrator" and new_role == "member":
            active_admin_count = sum(
                1 for m in active_memberships if m.role == "administrator"
            )
            if active_admin_count <= 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cannot demote the last administrator. Please promote another member first.",
                )

        target_membership.role = new_role
        target_membership.updated_at = utc_now()

        # If demoted user had created any pending invitations, revoke them
        if new_role == "member":
            db.execute(
                update(HouseholdInvitation)
                .where(
                    HouseholdInvitation.household_id == household_id,
                    HouseholdInvitation.created_by_user_id == target_user_id,
                    HouseholdInvitation.revoked_at.is_(None),
                    HouseholdInvitation.accepted_at.is_(None),
                )
                .values(revoked_at=utc_now())
            )

        db.commit()
        db.refresh(target_membership)
        return target_membership

    @classmethod
    def remove_member(
        cls,
        db: Session,
        admin_user: User,
        household_id: uuid.UUID,
        target_user_id: uuid.UUID,
        current_password: str,
    ) -> None:
        if not verify_password(current_password, admin_user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Current password is incorrect.",
            )

        cls.require_admin(db, admin_user.id, household_id)

        active_memberships = (
            db.execute(
                select(Membership)
                .where(
                    Membership.household_id == household_id,
                    Membership.status == "active",
                )
                .with_for_update()
            )
            .scalars()
            .all()
        )

        target_membership = next(
            (m for m in active_memberships if m.user_id == target_user_id), None
        )
        if not target_membership:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Active member not found in this household.",
            )

        # Protect last administrator
        if target_membership.role == "administrator":
            active_admin_count = sum(
                1 for m in active_memberships if m.role == "administrator"
            )
            if active_admin_count <= 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cannot remove the last administrator. Please promote another member first.",
                )

        now = utc_now()
        target_membership.status = "inactive"
        target_membership.updated_at = now

        # Revoke pending invitations created by removed member
        db.execute(
            update(HouseholdInvitation)
            .where(
                HouseholdInvitation.household_id == household_id,
                HouseholdInvitation.created_by_user_id == target_user_id,
                HouseholdInvitation.revoked_at.is_(None),
                HouseholdInvitation.accepted_at.is_(None),
            )
            .values(revoked_at=now)
        )

        db.commit()

    @classmethod
    def leave_household(
        cls,
        db: Session,
        user: User,
        household_id: uuid.UUID,
    ) -> None:
        active_memberships = (
            db.execute(
                select(Membership)
                .where(
                    Membership.household_id == household_id,
                    Membership.status == "active",
                )
                .with_for_update()
            )
            .scalars()
            .all()
        )

        my_membership = next(
            (m for m in active_memberships if m.user_id == user.id), None
        )
        if not my_membership:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="You are not an active member of this household.",
            )

        # Protect last administrator
        if my_membership.role == "administrator":
            active_admin_count = sum(
                1 for m in active_memberships if m.role == "administrator"
            )
            if active_admin_count <= 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cannot leave as the last administrator. Please promote another member first.",
                )

        now = utc_now()
        my_membership.status = "inactive"
        my_membership.updated_at = now

        # Revoke pending invitations created by leaving user
        db.execute(
            update(HouseholdInvitation)
            .where(
                HouseholdInvitation.household_id == household_id,
                HouseholdInvitation.created_by_user_id == user.id,
                HouseholdInvitation.revoked_at.is_(None),
                HouseholdInvitation.accepted_at.is_(None),
            )
            .values(revoked_at=now)
        )

        db.commit()
