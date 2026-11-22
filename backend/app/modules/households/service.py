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
    ChildProfile,
    GuardianInvitation,
    GuardianRelationship,
    Household,
    HouseholdCreationIdempotency,
    HouseholdInvitation,
    Membership,
    PrivacyPreference,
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

        # Check child guardianship dependencies: if target is the sole active guardian of any active child, block
        # Admin gets a generic dependency message without child names, counts, or profile details
        cls._verify_no_sole_guardianship_conflict(
            db,
            target_user_id,
            household_id,
            is_self=False,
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

        # End departing adult's guardian access and cancel affected guardian invitations
        cls._deactivate_guardianships_and_invitations(db, target_user_id, household_id)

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

        # Check child guardianship dependencies: if caller is the sole active guardian of any active child, block
        # Detailed guidance explaining that another guardian must accept or profile must be archived
        cls._verify_no_sole_guardianship_conflict(
            db,
            user.id,
            household_id,
            is_self=True,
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

        # End departing adult's guardian access and cancel affected guardian invitations
        cls._deactivate_guardianships_and_invitations(db, user.id, household_id)

        db.commit()

    @classmethod
    def _verify_no_sole_guardianship_conflict(
        cls,
        db: Session,
        user_id: uuid.UUID,
        household_id: uuid.UUID,
        is_self: bool,
    ) -> None:
        """Check all active child profiles managed by user in this household.

        If user is the sole active guardian for any active profile, block.
        """
        # Find all active guardianship relationships for this user
        my_guardianships = (
            db.execute(
                select(GuardianRelationship)
                .join(ChildProfile, ChildProfile.id == GuardianRelationship.child_id)
                .where(
                    GuardianRelationship.user_id == user_id,
                    GuardianRelationship.status == "active",
                    ChildProfile.household_id == household_id,
                    ChildProfile.status == "active",
                )
                .with_for_update()
            )
            .scalars()
            .all()
        )

        for rel in my_guardianships:
            # Check how many active guardians exist for this child
            other_active_count = (
                db.execute(
                    select(GuardianRelationship).where(
                        GuardianRelationship.child_id == rel.child_id,
                        GuardianRelationship.user_id != user_id,
                        GuardianRelationship.status == "active",
                    )
                )
                .scalars()
                .all()
            )

            if not other_active_count:
                if is_self:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=(
                            "You are the sole active guardian for a managed child profile in this household. "
                            "Another active adult member must accept guardianship, or the profile must be archived, "
                            "before you can leave the household."
                        ),
                    )
                else:
                    # Non-guardian administrator gets a generic dependency message without child names, counts, or profile details
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Member has active dependencies in this household and cannot be removed.",
                    )

    @classmethod
    def _deactivate_guardianships_and_invitations(
        cls,
        db: Session,
        user_id: uuid.UUID,
        household_id: uuid.UUID,
    ) -> None:
        now = utc_now()
        # Find active child profiles in this household
        child_ids = (
            db.execute(
                select(ChildProfile.id).where(
                    ChildProfile.household_id == household_id,
                )
            )
            .scalars()
            .all()
        )
        if not child_ids:
            return

        # Deactivate user's active guardian relationships for these children
        db.execute(
            update(GuardianRelationship)
            .where(
                GuardianRelationship.child_id.in_(child_ids),
                GuardianRelationship.user_id == user_id,
                GuardianRelationship.status == "active",
            )
            .values(status="inactive", updated_at=now)
        )

        # Cancel pending invitations proposed by or sent to this user
        db.execute(
            update(GuardianInvitation)
            .where(
                GuardianInvitation.child_id.in_(child_ids),
                GuardianInvitation.status == "pending",
                (GuardianInvitation.proposing_guardian_user_id == user_id)
                | (GuardianInvitation.proposed_adult_user_id == user_id),
            )
            .values(status="cancelled", updated_at=now)
        )

    # =========================================================================
    # --- PHASE 1C.3: CHILD PROFILES & GUARDIANSHIP METHODS ---
    # =========================================================================

    @classmethod
    def require_child_guardian(
        cls,
        db: Session,
        user_id: uuid.UUID,
        household_id: uuid.UUID,
        child_id: uuid.UUID,
    ) -> tuple[ChildProfile, GuardianRelationship]:
        """Authorize that caller is an active adult member and active guardian of this child."""
        cls.get_membership(db, user_id, household_id)

        child = db.execute(
            select(ChildProfile).where(
                ChildProfile.id == child_id,
                ChildProfile.household_id == household_id,
            )
        ).scalar_one_or_none()

        if not child:
            # 404 to avoid leaking whether child profile exists
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Child profile not found or access denied.",
            )

        guardian_rel = db.execute(
            select(GuardianRelationship).where(
                GuardianRelationship.child_id == child_id,
                GuardianRelationship.user_id == user_id,
                GuardianRelationship.status == "active",
            )
        ).scalar_one_or_none()

        if not guardian_rel:
            # 404 to non-guardians (including administrators)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Child profile not found or access denied.",
            )

        return child, guardian_rel

    @classmethod
    def list_accessible_children(
        cls,
        db: Session,
        user_id: uuid.UUID,
        household_id: uuid.UUID,
    ) -> list[ChildProfile]:
        """Return active child profiles for which the caller is an active guardian."""
        cls.get_membership(db, user_id, household_id)

        children = (
            db.execute(
                select(ChildProfile)
                .join(
                    GuardianRelationship,
                    GuardianRelationship.child_id == ChildProfile.id,
                )
                .where(
                    ChildProfile.household_id == household_id,
                    ChildProfile.status == "active",
                    GuardianRelationship.user_id == user_id,
                    GuardianRelationship.status == "active",
                )
                .order_by(ChildProfile.created_at.asc())
            )
            .scalars()
            .all()
        )
        return list(children)

    @classmethod
    def create_child_profile(
        cls,
        db: Session,
        creator: User,
        household_id: uuid.UUID,
        display_name: str,
        age_group: str | None,
        confirm_management: bool,
    ) -> tuple[ChildProfile, GuardianRelationship]:
        if not confirm_management:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="You must explicitly confirm that you will manage this child profile.",
            )

        trimmed_name = display_name.strip()
        if not trimmed_name or len(trimmed_name) > 100:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Child display name must be between 1 and 100 characters.",
            )

        cls.get_membership(db, creator.id, household_id)

        now = utc_now()
        child = ChildProfile(
            household_id=household_id,
            display_name=trimmed_name,
            age_group=age_group,
            status="active",
            version=1,
            created_at=now,
            updated_at=now,
        )
        db.add(child)
        db.flush()

        guardian_rel = GuardianRelationship(
            child_id=child.id,
            user_id=creator.id,
            status="active",
            created_at=now,
            updated_at=now,
        )
        db.add(guardian_rel)
        db.commit()
        db.refresh(child)
        db.refresh(guardian_rel)
        return child, guardian_rel

    @classmethod
    def get_child_detail(
        cls,
        db: Session,
        user_id: uuid.UUID,
        household_id: uuid.UUID,
        child_id: uuid.UUID,
    ) -> tuple[ChildProfile, list[dict]]:
        child, _ = cls.require_child_guardian(db, user_id, household_id, child_id)

        # Query all active guardians
        guardians_rows = db.execute(
            select(GuardianRelationship, User.display_name)
            .join(User, User.id == GuardianRelationship.user_id)
            .where(
                GuardianRelationship.child_id == child_id,
                GuardianRelationship.status == "active",
            )
            .order_by(GuardianRelationship.created_at.asc())
        ).all()

        guardians_list = [
            {
                "user_id": rel.user_id,
                "display_name": name,
                "status": rel.status,
                "is_current_user": (rel.user_id == user_id),
                "created_at": rel.created_at,
            }
            for rel, name in guardians_rows
        ]
        return child, guardians_list

    @classmethod
    def update_child_profile(
        cls,
        db: Session,
        user_id: uuid.UUID,
        household_id: uuid.UUID,
        child_id: uuid.UUID,
        display_name: str,
        age_group: str | None,
        version: int,
    ) -> ChildProfile:
        child, _ = cls.require_child_guardian(db, user_id, household_id, child_id)

        if child.status != "active":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot edit an archived child profile.",
            )

        if child.version != version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Conflict: child profile has been modified by another guardian. Please refresh and try again.",
            )

        trimmed_name = display_name.strip()
        if not trimmed_name or len(trimmed_name) > 100:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Child display name must be between 1 and 100 characters.",
            )

        child.display_name = trimmed_name
        child.age_group = age_group
        child.version += 1
        child.updated_at = utc_now()
        db.commit()
        db.refresh(child)
        return child

    @classmethod
    def archive_child_profile(
        cls,
        db: Session,
        user: User,
        household_id: uuid.UUID,
        child_id: uuid.UUID,
        current_password: str,
        version: int,
    ) -> None:
        if not verify_password(current_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Current password is incorrect.",
            )

        child, _ = cls.require_child_guardian(db, user.id, household_id, child_id)

        if child.status != "active":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Child profile is already archived.",
            )

        if child.version != version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Conflict: child profile has been modified by another guardian.",
            )

        now = utc_now()
        child.status = "archived"
        child.version += 1
        child.updated_at = now

        # Cancel pending invitations
        db.execute(
            update(GuardianInvitation)
            .where(
                GuardianInvitation.child_id == child_id,
                GuardianInvitation.status == "pending",
            )
            .values(status="cancelled", updated_at=now)
        )

        db.commit()

    @classmethod
    def propose_guardian(
        cls,
        db: Session,
        proposing_guardian: User,
        household_id: uuid.UUID,
        child_id: uuid.UUID,
        proposed_adult_user_id: uuid.UUID,
        current_password: str,
        expiry_days: int = 7,
    ) -> GuardianInvitation:
        if not verify_password(current_password, proposing_guardian.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Current password is incorrect.",
            )

        child, _ = cls.require_child_guardian(
            db, proposing_guardian.id, household_id, child_id
        )

        if child.status != "active":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot propose a guardian for an archived child profile.",
            )

        if proposed_adult_user_id == proposing_guardian.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You are already a guardian for this child.",
            )

        # Verify proposed adult is an active adult member in the SAME household
        proposed_membership = db.execute(
            select(Membership).where(
                Membership.household_id == household_id,
                Membership.user_id == proposed_adult_user_id,
                Membership.status == "active",
            )
        ).scalar_one_or_none()

        if not proposed_membership:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Proposed adult must be an active member of this household.",
            )

        # Check if already an active guardian
        existing_guardian = db.execute(
            select(GuardianRelationship).where(
                GuardianRelationship.child_id == child_id,
                GuardianRelationship.user_id == proposed_adult_user_id,
                GuardianRelationship.status == "active",
            )
        ).scalar_one_or_none()

        if existing_guardian:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User is already an active guardian for this child.",
            )

        now = utc_now()
        # Cancel any existing pending invitation for this child & proposed user
        db.execute(
            update(GuardianInvitation)
            .where(
                GuardianInvitation.child_id == child_id,
                GuardianInvitation.proposed_adult_user_id == proposed_adult_user_id,
                GuardianInvitation.status == "pending",
            )
            .values(status="cancelled", updated_at=now)
        )

        invitation = GuardianInvitation(
            child_id=child_id,
            proposing_guardian_user_id=proposing_guardian.id,
            proposed_adult_user_id=proposed_adult_user_id,
            status="pending",
            expires_at=now + timedelta(days=expiry_days),
            created_at=now,
            updated_at=now,
        )
        db.add(invitation)
        db.commit()
        db.refresh(invitation)
        return invitation

    @classmethod
    def cancel_guardian_invitation(
        cls,
        db: Session,
        proposing_guardian_user_id: uuid.UUID,
        household_id: uuid.UUID,
        child_id: uuid.UUID,
        invitation_id: uuid.UUID,
    ) -> None:
        cls.require_child_guardian(
            db, proposing_guardian_user_id, household_id, child_id
        )

        invitation = db.execute(
            select(GuardianInvitation).where(
                GuardianInvitation.id == invitation_id,
                GuardianInvitation.child_id == child_id,
            )
        ).scalar_one_or_none()

        if not invitation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Guardian invitation not found.",
            )

        if invitation.status == "pending":
            invitation.status = "cancelled"
            invitation.updated_at = utc_now()
            db.commit()

    @classmethod
    def list_my_pending_guardian_invitations(
        cls,
        db: Session,
        user_id: uuid.UUID,
        household_id: uuid.UUID,
    ) -> list[dict]:
        cls.get_membership(db, user_id, household_id)

        now = utc_now()
        invitations = db.execute(
            select(GuardianInvitation, ChildProfile.display_name, User.display_name)
            .join(ChildProfile, ChildProfile.id == GuardianInvitation.child_id)
            .join(User, User.id == GuardianInvitation.proposing_guardian_user_id)
            .where(
                ChildProfile.household_id == household_id,
                GuardianInvitation.proposed_adult_user_id == user_id,
                GuardianInvitation.status == "pending",
                ChildProfile.status == "active",
            )
            .order_by(GuardianInvitation.created_at.desc())
        ).all()

        results = []
        for inv, child_name, proposer_name in invitations:
            exp = ensure_utc(inv.expires_at)
            if exp and now > exp:
                inv.status = "expired"
                inv.updated_at = now
                db.commit()
                continue

            results.append(
                {
                    "invitation_id": inv.id,
                    "child_id": inv.child_id,
                    "child_display_name": child_name,
                    "proposing_guardian_name": proposer_name,
                    "expires_at": inv.expires_at,
                    "status": inv.status,
                }
            )
        return results

    @classmethod
    def respond_to_guardian_invitation(
        cls,
        db: Session,
        user: User,
        household_id: uuid.UUID,
        invitation_id: uuid.UUID,
        accept: bool,
    ) -> None:
        cls.get_membership(db, user.id, household_id)

        invitation = db.execute(
            select(GuardianInvitation)
            .where(
                GuardianInvitation.id == invitation_id,
                GuardianInvitation.proposed_adult_user_id == user.id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        now = utc_now()
        if not invitation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Guardian invitation not found.",
            )

        if invitation.status != "pending":
            if invitation.status == "accepted" and accept:
                # Idempotent return if already accepted
                return
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invitation is no longer pending (status: {invitation.status}).",
            )

        exp = ensure_utc(invitation.expires_at)
        if exp and now > exp:
            invitation.status = "expired"
            invitation.updated_at = now
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Guardian invitation has expired.",
            )

        if not accept:
            invitation.status = "declined"
            invitation.updated_at = now
            db.commit()
            return

        # Transactional revalidation:
        # 1. Child is active
        child = db.get(ChildProfile, invitation.child_id)
        if not child or child.status != "active":
            invitation.status = "cancelled"
            invitation.updated_at = now
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Child profile is no longer active.",
            )

        # 2. Proposer is still an active guardian
        proposer_rel = db.execute(
            select(GuardianRelationship).where(
                GuardianRelationship.child_id == invitation.child_id,
                GuardianRelationship.user_id == invitation.proposing_guardian_user_id,
                GuardianRelationship.status == "active",
            )
        ).scalar_one_or_none()
        if not proposer_rel:
            invitation.status = "cancelled"
            invitation.updated_at = now
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Proposing guardian is no longer an active guardian for this child.",
            )

        # 3. Recipient is still an active member in the same household
        recipient_membership = db.execute(
            select(Membership).where(
                Membership.household_id == household_id,
                Membership.user_id == user.id,
                Membership.status == "active",
            )
        ).scalar_one_or_none()
        if not recipient_membership:
            invitation.status = "cancelled"
            invitation.updated_at = now
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You are no longer an active member of this household.",
            )

        # 4. Check / activate guardianship
        existing_rel = db.execute(
            select(GuardianRelationship).where(
                GuardianRelationship.child_id == invitation.child_id,
                GuardianRelationship.user_id == user.id,
            )
        ).scalar_one_or_none()

        if existing_rel:
            existing_rel.status = "active"
            existing_rel.updated_at = now
        else:
            new_rel = GuardianRelationship(
                child_id=invitation.child_id,
                user_id=user.id,
                status="active",
                created_at=now,
                updated_at=now,
            )
            db.add(new_rel)

        invitation.status = "accepted"
        invitation.updated_at = now
        db.commit()

    @classmethod
    def relinquish_guardianship(
        cls,
        db: Session,
        user: User,
        household_id: uuid.UUID,
        child_id: uuid.UUID,
        current_password: str,
    ) -> None:
        if not verify_password(current_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Current password is incorrect.",
            )

        child, my_rel = cls.require_child_guardian(db, user.id, household_id, child_id)

        # If child is active, verify there is at least one other active guardian
        if child.status == "active":
            other_guardians = (
                db.execute(
                    select(GuardianRelationship)
                    .where(
                        GuardianRelationship.child_id == child_id,
                        GuardianRelationship.user_id != user.id,
                        GuardianRelationship.status == "active",
                    )
                    .with_for_update()
                )
                .scalars()
                .all()
            )
            if not other_guardians:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "Cannot relinquish guardianship as the last active guardian of an active child profile. "
                        "Please propose another guardian or archive the profile first."
                    ),
                )

        now = utc_now()
        my_rel.status = "inactive"
        my_rel.updated_at = now

        # Cancel pending invitations created by this guardian for this child
        db.execute(
            update(GuardianInvitation)
            .where(
                GuardianInvitation.child_id == child_id,
                GuardianInvitation.proposing_guardian_user_id == user.id,
                GuardianInvitation.status == "pending",
            )
            .values(status="cancelled", updated_at=now)
        )

        db.commit()

    # =========================================================================
    # --- PHASE 1C.3: PRIVACY PREFERENCES METHODS ---
    # =========================================================================

    @classmethod
    def get_privacy_preferences(
        cls,
        db: Session,
        user_id: uuid.UUID,
        household_id: uuid.UUID,
    ) -> PrivacyPreference:
        cls.get_membership(db, user_id, household_id)

        pref = db.execute(
            select(PrivacyPreference).where(
                PrivacyPreference.household_id == household_id,
                PrivacyPreference.user_id == user_id,
            )
        ).scalar_one_or_none()

        if not pref:
            # Create default preferences
            now = utc_now()
            pref = PrivacyPreference(
                household_id=household_id,
                user_id=user_id,
                detail_visibility="private",
                allow_matching=False,
                allow_busy_time=False,
                selected_adult_ids="[]",
                version=1,
                created_at=now,
                updated_at=now,
            )
            db.add(pref)
            db.commit()
            db.refresh(pref)

        return pref

    @classmethod
    def update_privacy_preferences(
        cls,
        db: Session,
        user_id: uuid.UUID,
        household_id: uuid.UUID,
        detail_visibility: str,
        allow_matching: bool,
        allow_busy_time: bool,
        selected_adult_ids: list[uuid.UUID],
        version: int,
    ) -> PrivacyPreference:
        cls.get_membership(db, user_id, household_id)

        pref = db.execute(
            select(PrivacyPreference)
            .where(
                PrivacyPreference.household_id == household_id,
                PrivacyPreference.user_id == user_id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if not pref:
            # Initialize if somehow missing
            pref = cls.get_privacy_preferences(db, user_id, household_id)

        if pref.version != version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Conflict: privacy preferences have been updated on another device. Please refresh.",
            )

        # Validate selected adult IDs against active adults in the same household
        validated_adult_ids: list[str] = []
        if detail_visibility == "selected_adults" and selected_adult_ids:
            active_members = (
                db.execute(
                    select(Membership.user_id).where(
                        Membership.household_id == household_id,
                        Membership.status == "active",
                        Membership.user_id != user_id,
                    )
                )
                .scalars()
                .all()
            )
            active_member_set = set(active_members)

            for target_id in selected_adult_ids:
                if target_id not in active_member_set:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Selected user {target_id} is not an active adult member of this household.",
                    )
                validated_adult_ids.append(str(target_id))

        pref.detail_visibility = detail_visibility
        pref.allow_matching = allow_matching
        pref.allow_busy_time = allow_busy_time
        pref.selected_adult_ids = json.dumps(validated_adult_ids)
        pref.version += 1
        pref.updated_at = utc_now()
        db.commit()
        db.refresh(pref)
        return pref
