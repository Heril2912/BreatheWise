import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import RateLimiter
from app.modules.households.schemas import (
    ActionSuccessResponse,
    ChangeMemberRoleRequest,
    CreateHouseholdRequest,
    HouseholdDetailResponse,
    HouseholdMembershipListResponse,
    HouseholdSummary,
    InvitationAcceptRequest,
    InvitationAcceptResponse,
    InvitationCreateResponse,
    InvitationListResponse,
    InvitationReviewRequest,
    InvitationReviewResponse,
    MemberDirectoryResponse,
    RemoveMemberRequest,
)
from app.modules.households.service import HouseholdService
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.identity.router import (
    get_client_ip,
    get_current_user_and_session,
    verify_csrf,
)

router = APIRouter(prefix="/api/v1", tags=["households"])

# Rate limiters for invitations
invitation_review_rate_limiter = RateLimiter(max_requests=20, window_seconds=300)
invitation_create_rate_limiter = RateLimiter(max_requests=10, window_seconds=60)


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


# --- INVITATIONS ENDPOINTS ---


@router.post(
    "/households/{household_id}/invitations",
    response_model=InvitationCreateResponse,
)
def create_invitation(
    household_id: uuid.UUID,
    request: Request,
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> InvitationCreateResponse:
    user, _ = auth
    ip = get_client_ip(request)
    if not invitation_create_rate_limiter.is_allowed(f"create_inv:{user.id}:{ip}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many invitation creation attempts. Please wait a moment.",
        )

    # Use no-store for token-bearing response
    response.headers["Cache-Control"] = "no-store, no-cache, private"

    invitation, raw_token = HouseholdService.create_invitation(db, user, household_id)
    return InvitationCreateResponse(
        id=invitation.id,
        household_id=invitation.household_id,
        role=invitation.role,
        token=raw_token,
        created_at=invitation.created_at,
        expires_at=invitation.expires_at,
    )


@router.get(
    "/households/{household_id}/invitations",
    response_model=InvitationListResponse,
)
def list_invitations(
    household_id: uuid.UUID,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> InvitationListResponse:
    user, _ = auth
    invitations = HouseholdService.list_invitations(db, user, household_id)
    return InvitationListResponse(invitations=invitations)


@router.post(
    "/households/{household_id}/invitations/{invitation_id}/revoke",
    response_model=ActionSuccessResponse,
)
def revoke_invitation(
    household_id: uuid.UUID,
    invitation_id: uuid.UUID,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ActionSuccessResponse:
    user, _ = auth
    HouseholdService.revoke_invitation(db, user, household_id, invitation_id)
    return ActionSuccessResponse(
        success=True, message="Invitation revoked successfully."
    )


@router.post(
    "/household-invitations/review",
    response_model=InvitationReviewResponse,
)
def review_invitation(
    req: InvitationReviewRequest,
    request: Request,
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> InvitationReviewResponse:
    ip = get_client_ip(request)
    if not invitation_review_rate_limiter.is_allowed(f"review_inv:{ip}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many invitation review attempts. Please try again later.",
        )

    response.headers["Cache-Control"] = "no-store, no-cache, private"
    household, invitation = HouseholdService.review_invitation(db, req.token)
    return InvitationReviewResponse(
        household_name=household.name,
        role_offered=invitation.role,
        expires_at=invitation.expires_at,
    )


@router.post(
    "/household-invitations/accept",
    response_model=InvitationAcceptResponse,
)
def accept_invitation(
    req: InvitationAcceptRequest,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> InvitationAcceptResponse:
    user, _ = auth
    household, membership, already_member = HouseholdService.accept_invitation(
        db, user, req.token
    )
    summary = HouseholdSummary(
        id=household.id,
        name=household.name,
        timezone=household.timezone,
        created_at=household.created_at,
        role=membership.role,
    )
    return InvitationAcceptResponse(
        household=summary,
        current_membership={
            "role": membership.role,
            "status": membership.status,
            "joined_at": membership.created_at.isoformat(),
        },
        already_member=already_member,
    )


# --- MEMBERSHIP ADMINISTRATION ENDPOINTS ---


@router.post(
    "/households/{household_id}/members/{user_id}/role",
    response_model=ActionSuccessResponse,
)
def change_member_role(
    household_id: uuid.UUID,
    user_id: uuid.UUID,
    req: ChangeMemberRoleRequest,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ActionSuccessResponse:
    current_user, _ = auth
    HouseholdService.change_member_role(
        db, current_user, household_id, user_id, req.new_role, req.current_password
    )
    return ActionSuccessResponse(
        success=True, message="Member role updated successfully."
    )


@router.post(
    "/households/{household_id}/members/{user_id}/remove",
    response_model=ActionSuccessResponse,
)
def remove_member(
    household_id: uuid.UUID,
    user_id: uuid.UUID,
    req: RemoveMemberRequest,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ActionSuccessResponse:
    current_user, _ = auth
    HouseholdService.remove_member(
        db, current_user, household_id, user_id, req.current_password
    )
    return ActionSuccessResponse(success=True, message="Member removed from household.")


@router.post(
    "/households/{household_id}/leave",
    response_model=ActionSuccessResponse,
)
def leave_household(
    household_id: uuid.UUID,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ActionSuccessResponse:
    current_user, _ = auth
    HouseholdService.leave_household(db, current_user, household_id)
    return ActionSuccessResponse(success=True, message="You have left the household.")
