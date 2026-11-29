import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import RateLimiter
from app.modules.households.schemas import (
    ActionSuccessResponse,
    ArchiveChildProfileRequest,
    ChangeMemberRoleRequest,
    ChildProfileDetailResponse,
    ChildProfileListResponse,
    ChildProfileSummary,
    CreateChildProfileRequest,
    CreateHouseholdRequest,
    GuardianEntry,
    GuardianInvitationListResponse,
    GuardianInvitationReviewResponse,
    HouseholdDetailResponse,
    HouseholdLocationResponse,
    HouseholdLocationUpdateRequest,
    HouseholdMembershipListResponse,
    HouseholdSummary,
    InvitationAcceptRequest,
    InvitationAcceptResponse,
    InvitationCreateResponse,
    InvitationListResponse,
    InvitationReviewRequest,
    InvitationReviewResponse,
    MemberDirectoryResponse,
    PrivacyPreferenceResponse,
    ProposeGuardianRequest,
    RelinquishGuardianshipRequest,
    RemoveMemberRequest,
    UpdateChildProfileRequest,
    UpdatePrivacyPreferenceRequest,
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


# --- PHASE 1C.3: CHILD PROFILES ENDPOINTS ---


@router.get(
    "/households/{household_id}/children",
    response_model=ChildProfileListResponse,
)
def list_children(
    household_id: uuid.UUID,
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> ChildProfileListResponse:
    user, _ = auth
    response.headers["Cache-Control"] = "no-store, no-cache, private"
    children = HouseholdService.list_accessible_children(db, user.id, household_id)
    return ChildProfileListResponse(
        children=[
            ChildProfileSummary(
                id=c.id,
                household_id=c.household_id,
                display_name=c.display_name,
                age_group=c.age_group,
                status=c.status,
                version=c.version,
                created_at=c.created_at,
                updated_at=c.updated_at,
            )
            for c in children
        ]
    )


@router.post(
    "/households/{household_id}/children",
    response_model=ChildProfileDetailResponse,
)
def create_child_profile(
    household_id: uuid.UUID,
    req: CreateChildProfileRequest,
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ChildProfileDetailResponse:
    user, _ = auth
    response.headers["Cache-Control"] = "no-store, no-cache, private"
    child, guardian_rel = HouseholdService.create_child_profile(
        db,
        user,
        household_id,
        req.display_name,
        req.age_group,
        req.confirm_management,
    )
    return ChildProfileDetailResponse(
        child=ChildProfileSummary(
            id=child.id,
            household_id=child.household_id,
            display_name=child.display_name,
            age_group=child.age_group,
            status=child.status,
            version=child.version,
            created_at=child.created_at,
            updated_at=child.updated_at,
        ),
        guardians=[
            GuardianEntry(
                user_id=guardian_rel.user_id,
                display_name=user.display_name,
                status=guardian_rel.status,
                is_current_user=True,
                created_at=guardian_rel.created_at,
            )
        ],
    )


@router.get(
    "/households/{household_id}/children/{child_id}",
    response_model=ChildProfileDetailResponse,
)
def get_child_detail(
    household_id: uuid.UUID,
    child_id: uuid.UUID,
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> ChildProfileDetailResponse:
    user, _ = auth
    response.headers["Cache-Control"] = "no-store, no-cache, private"
    child, guardians = HouseholdService.get_child_detail(
        db, user.id, household_id, child_id
    )
    return ChildProfileDetailResponse(
        child=ChildProfileSummary(
            id=child.id,
            household_id=child.household_id,
            display_name=child.display_name,
            age_group=child.age_group,
            status=child.status,
            version=child.version,
            created_at=child.created_at,
            updated_at=child.updated_at,
        ),
        guardians=[GuardianEntry(**g) for g in guardians],
    )


@router.patch(
    "/households/{household_id}/children/{child_id}",
    response_model=ChildProfileSummary,
)
def update_child_profile(
    household_id: uuid.UUID,
    child_id: uuid.UUID,
    req: UpdateChildProfileRequest,
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ChildProfileSummary:
    user, _ = auth
    response.headers["Cache-Control"] = "no-store, no-cache, private"
    child = HouseholdService.update_child_profile(
        db,
        user.id,
        household_id,
        child_id,
        req.display_name,
        req.age_group,
        req.version,
    )
    return ChildProfileSummary(
        id=child.id,
        household_id=child.household_id,
        display_name=child.display_name,
        age_group=child.age_group,
        status=child.status,
        version=child.version,
        created_at=child.created_at,
        updated_at=child.updated_at,
    )


@router.post(
    "/households/{household_id}/children/{child_id}/archive",
    response_model=ActionSuccessResponse,
)
def archive_child_profile(
    household_id: uuid.UUID,
    child_id: uuid.UUID,
    req: ArchiveChildProfileRequest,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ActionSuccessResponse:
    user, _ = auth
    HouseholdService.archive_child_profile(
        db,
        user,
        household_id,
        child_id,
        req.current_password,
        req.version,
    )
    return ActionSuccessResponse(
        success=True, message="Child profile has been archived."
    )


# --- GUARDIAN MANAGEMENT ENDPOINTS ---


@router.post(
    "/households/{household_id}/children/{child_id}/guardians/propose",
    response_model=ActionSuccessResponse,
)
def propose_guardian(
    household_id: uuid.UUID,
    child_id: uuid.UUID,
    req: ProposeGuardianRequest,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ActionSuccessResponse:
    user, _ = auth
    HouseholdService.propose_guardian(
        db,
        user,
        household_id,
        child_id,
        req.proposed_adult_user_id,
        req.current_password,
    )
    return ActionSuccessResponse(
        success=True, message="Guardian invitation has been sent to the member."
    )


@router.post(
    "/households/{household_id}/children/{child_id}/guardians/invitations/{invitation_id}/cancel",
    response_model=ActionSuccessResponse,
)
def cancel_guardian_invitation(
    household_id: uuid.UUID,
    child_id: uuid.UUID,
    invitation_id: uuid.UUID,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ActionSuccessResponse:
    user, _ = auth
    HouseholdService.cancel_guardian_invitation(
        db, user.id, household_id, child_id, invitation_id
    )
    return ActionSuccessResponse(
        success=True, message="Guardian invitation has been cancelled."
    )


@router.get(
    "/households/{household_id}/guardian-invitations/pending",
    response_model=GuardianInvitationListResponse,
)
def list_pending_guardian_invitations(
    household_id: uuid.UUID,
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> GuardianInvitationListResponse:
    user, _ = auth
    response.headers["Cache-Control"] = "no-store, no-cache, private"
    items = HouseholdService.list_my_pending_guardian_invitations(
        db, user.id, household_id
    )
    return GuardianInvitationListResponse(
        invitations=[GuardianInvitationReviewResponse(**item) for item in items]
    )


@router.post(
    "/households/{household_id}/guardian-invitations/{invitation_id}/respond",
    response_model=ActionSuccessResponse,
)
def respond_to_guardian_invitation(
    household_id: uuid.UUID,
    invitation_id: uuid.UUID,
    accept: bool,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ActionSuccessResponse:
    user, _ = auth
    HouseholdService.respond_to_guardian_invitation(
        db, user, household_id, invitation_id, accept=accept
    )
    msg = (
        "Guardianship accepted successfully."
        if accept
        else "Guardianship invitation declined."
    )
    return ActionSuccessResponse(success=True, message=msg)


@router.post(
    "/households/{household_id}/children/{child_id}/guardians/relinquish",
    response_model=ActionSuccessResponse,
)
def relinquish_guardianship(
    household_id: uuid.UUID,
    child_id: uuid.UUID,
    req: RelinquishGuardianshipRequest,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ActionSuccessResponse:
    user, _ = auth
    HouseholdService.relinquish_guardianship(
        db, user, household_id, child_id, req.current_password
    )
    return ActionSuccessResponse(
        success=True, message="You have relinquished guardianship for this child."
    )


# --- PRIVACY PREFERENCES ENDPOINTS ---


@router.get(
    "/households/{household_id}/privacy-preferences",
    response_model=PrivacyPreferenceResponse,
)
def get_privacy_preferences(
    household_id: uuid.UUID,
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> PrivacyPreferenceResponse:
    import json

    user, _ = auth
    response.headers["Cache-Control"] = "no-store, no-cache, private"
    pref = HouseholdService.get_privacy_preferences(db, user.id, household_id)
    selected_uuids = [
        uuid.UUID(uid) for uid in json.loads(pref.selected_adult_ids or "[]")
    ]
    return PrivacyPreferenceResponse(
        household_id=pref.household_id,
        user_id=pref.user_id,
        detail_visibility=pref.detail_visibility,
        allow_matching=pref.allow_matching,
        allow_busy_time=pref.allow_busy_time,
        selected_adult_ids=selected_uuids,
        version=pref.version,
        updated_at=pref.updated_at,
    )


@router.put(
    "/households/{household_id}/privacy-preferences",
    response_model=PrivacyPreferenceResponse,
)
def update_privacy_preferences(
    household_id: uuid.UUID,
    req: UpdatePrivacyPreferenceRequest,
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> PrivacyPreferenceResponse:
    import json

    user, _ = auth
    response.headers["Cache-Control"] = "no-store, no-cache, private"
    pref = HouseholdService.update_privacy_preferences(
        db,
        user.id,
        household_id,
        req.detail_visibility,
        req.allow_matching,
        req.allow_busy_time,
        req.selected_adult_ids,
        req.version,
    )
    selected_uuids = [
        uuid.UUID(uid) for uid in json.loads(pref.selected_adult_ids or "[]")
    ]
    return PrivacyPreferenceResponse(
        household_id=pref.household_id,
        user_id=pref.user_id,
        detail_visibility=pref.detail_visibility,
        allow_matching=pref.allow_matching,
        allow_busy_time=pref.allow_busy_time,
        selected_adult_ids=selected_uuids,
        version=pref.version,
        updated_at=pref.updated_at,
    )


def _get_household_and_membership_for_location(
    db: Session, user_id: uuid.UUID, household_id: uuid.UUID
):
    from sqlalchemy import select

    from app.modules.households.models import Household, Membership

    membership = db.execute(
        select(Membership).where(
            Membership.household_id == household_id,
            Membership.user_id == user_id,
            Membership.status == "active",
        )
    ).scalar_one_or_none()
    if not membership:
        raise HTTPException(status_code=403, detail="Active household membership required.")
    household = db.get(Household, household_id)
    if not household:
        raise HTTPException(status_code=404, detail="Household not found.")
    return household, membership


@router.get(
    "/households/{household_id}/location",
    response_model=HouseholdLocationResponse,
)
def get_household_location(
    household_id: uuid.UUID,
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> HouseholdLocationResponse:
    user, _ = auth
    response.headers["Cache-Control"] = "no-store, no-cache, private"
    hh, mem = _get_household_and_membership_for_location(db, user.id, household_id)
    return HouseholdLocationResponse(
        household_id=hh.id,
        has_location=hh.default_latitude is not None and hh.default_longitude is not None,
        approximate_latitude=hh.default_latitude,
        approximate_longitude=hh.default_longitude,
        label=hh.default_location_label,
        updated_at=hh.default_location_updated_at,
        can_edit=(mem.role == "admin"),
    )


@router.put(
    "/households/{household_id}/location",
    response_model=HouseholdLocationResponse,
)
def update_household_location(
    household_id: uuid.UUID,
    req: HouseholdLocationUpdateRequest,
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> HouseholdLocationResponse:
    import math
    from datetime import UTC, datetime

    user, _ = auth
    response.headers["Cache-Control"] = "no-store, no-cache, private"
    hh, mem = _get_household_and_membership_for_location(db, user.id, household_id)
    if mem.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Only household admins can update the shared household default location.",
        )
    if not (math.isfinite(req.latitude) and math.isfinite(req.longitude)):
        raise HTTPException(status_code=422, detail="Coordinates must be finite numbers.")

    new_lat = round(req.latitude, 2)
    new_lon = round(req.longitude, 2)
    if (
        hh.default_latitude is not None
        and hh.default_longitude is not None
        and (round(hh.default_latitude, 2) != new_lat or round(hh.default_longitude, 2) != new_lon)
    ):
        from app.ai.forecast_cache import ForecastCacheService

        ForecastCacheService.invalidate_location_cache(
            db, latitude=hh.default_latitude, longitude=hh.default_longitude
        )

    hh.default_latitude = new_lat
    hh.default_longitude = new_lon
    hh.default_location_label = req.label or "Household default area"
    hh.default_location_updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(hh)
    return HouseholdLocationResponse(
        household_id=hh.id,
        has_location=True,
        approximate_latitude=hh.default_latitude,
        approximate_longitude=hh.default_longitude,
        label=hh.default_location_label,
        updated_at=hh.default_location_updated_at,
        can_edit=True,
    )


@router.delete(
    "/households/{household_id}/location",
    response_model=HouseholdLocationResponse,
)
def clear_household_location(
    household_id: uuid.UUID,
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> HouseholdLocationResponse:
    from datetime import UTC, datetime

    user, _ = auth
    response.headers["Cache-Control"] = "no-store, no-cache, private"
    hh, mem = _get_household_and_membership_for_location(db, user.id, household_id)
    if mem.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Only household admins can clear the shared household default location.",
        )
    if hh.default_latitude is not None and hh.default_longitude is not None:
        from app.ai.forecast_cache import ForecastCacheService

        ForecastCacheService.invalidate_location_cache(
            db, latitude=hh.default_latitude, longitude=hh.default_longitude
        )
    hh.default_latitude = None
    hh.default_longitude = None
    hh.default_location_label = None
    hh.default_location_updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(hh)
    return HouseholdLocationResponse(
        household_id=hh.id,
        has_location=False,
        approximate_latitude=None,
        approximate_longitude=None,
        label=None,
        updated_at=hh.default_location_updated_at,
        can_edit=True,
    )
