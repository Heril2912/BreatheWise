import uuid

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.households.schemas import (
    CreateHouseholdRequest,
    HouseholdDetailResponse,
    HouseholdMembershipListResponse,
    HouseholdSummary,
    MemberDirectoryResponse,
)
from app.modules.households.service import HouseholdService
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.identity.router import get_current_user_and_session, verify_csrf

router = APIRouter(prefix="/api/v1", tags=["households"])


@router.post("/households", response_model=HouseholdDetailResponse)
def create_household(
    req: CreateHouseholdRequest,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
) -> HouseholdDetailResponse:
    user, _ = auth
    household, membership = HouseholdService.create_household(
        db, user, req, idempotency_key
    )
    summary = HouseholdSummary(
        id=household.id,
        name=household.name,
        timezone=household.timezone,
        created_at=household.created_at,
        role=membership.role,
    )
    return HouseholdDetailResponse(
        household=summary,
        current_membership={
            "role": membership.role,
            "status": membership.status,
            "joined_at": membership.created_at.isoformat(),
        },
    )


@router.get("/me/households", response_model=HouseholdMembershipListResponse)
def get_my_households(
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> HouseholdMembershipListResponse:
    user, _ = auth
    households = HouseholdService.get_user_households(db, user.id)
    return HouseholdMembershipListResponse(households=households)


@router.get("/households/{household_id}", response_model=HouseholdDetailResponse)
def get_household(
    household_id: uuid.UUID,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> HouseholdDetailResponse:
    user, _ = auth
    household, membership = HouseholdService.get_membership(db, user.id, household_id)
    summary = HouseholdSummary(
        id=household.id,
        name=household.name,
        timezone=household.timezone,
        created_at=household.created_at,
        role=membership.role,
    )
    return HouseholdDetailResponse(
        household=summary,
        current_membership={
            "role": membership.role,
            "status": membership.status,
            "joined_at": membership.created_at.isoformat(),
        },
    )


@router.get(
    "/households/{household_id}/members",
    response_model=MemberDirectoryResponse,
)
def get_household_members(
    household_id: uuid.UUID,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> MemberDirectoryResponse:
    user, _ = auth
    members = HouseholdService.get_members(db, user.id, household_id)
    return MemberDirectoryResponse(members=members)
