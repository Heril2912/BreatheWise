import hashlib
import json
import uuid
import zoneinfo
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.households.models import (
    Household,
    HouseholdCreationIdempotency,
    Membership,
)
from app.modules.households.schemas import (
    CreateHouseholdRequest,
    HouseholdSummary,
    MemberDirectoryEntry,
)
from app.modules.identity.models import User


def utc_now() -> datetime:
    return datetime.now(UTC)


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
