import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CreateHouseholdRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    timezone: str = Field(..., min_length=1, max_length=64)


class HouseholdSummary(BaseModel):
    id: uuid.UUID
    name: str
    timezone: str
    created_at: datetime
    role: str  # 'administrator' | 'member'

    model_config = ConfigDict(from_attributes=True)


class HouseholdDetailResponse(BaseModel):
    household: HouseholdSummary
    current_membership: dict


class MemberDirectoryEntry(BaseModel):
    user_id: uuid.UUID
    display_name: str
    role: str
    is_current_user: bool = False

    model_config = ConfigDict(from_attributes=True)


class MemberDirectoryResponse(BaseModel):
    members: list[MemberDirectoryEntry]


class HouseholdMembershipListResponse(BaseModel):
    households: list[HouseholdSummary]


# Invitation Schemas
class InvitationCreateResponse(BaseModel):
    id: uuid.UUID
    household_id: uuid.UUID
    role: str
    token: str  # Plaintext token returned ONCE only
    created_at: datetime
    expires_at: datetime


class InvitationMetadata(BaseModel):
    id: uuid.UUID
    household_id: uuid.UUID
    role: str
    created_at: datetime
    expires_at: datetime
    status: str  # 'pending', 'accepted', 'revoked', 'expired'


class InvitationListResponse(BaseModel):
    invitations: list[InvitationMetadata]


class InvitationReviewRequest(BaseModel):
    token: str = Field(..., min_length=10, max_length=128)


class InvitationReviewResponse(BaseModel):
    household_name: str
    role_offered: str
    expires_at: datetime


class InvitationAcceptRequest(BaseModel):
    token: str = Field(..., min_length=10, max_length=128)


class InvitationAcceptResponse(BaseModel):
    household: HouseholdSummary
    current_membership: dict
    already_member: bool = False


# Membership Administration Schemas
class ChangeMemberRoleRequest(BaseModel):
    new_role: str = Field(..., pattern="^(administrator|member)$")
    current_password: str = Field(..., min_length=1)


class RemoveMemberRequest(BaseModel):
    current_password: str = Field(..., min_length=1)


class LeaveHouseholdRequest(BaseModel):
    confirm: bool = True


class ActionSuccessResponse(BaseModel):
    success: bool = True
    message: str | None = None


# --- PHASE 1C.3: CHILD PROFILES & GUARDIANSHIP SCHEMAS ---


class CreateChildProfileRequest(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=100)
    age_group: str | None = Field(None, pattern="^(infant|toddler|child|teen)$")
    confirm_management: bool = Field(
        ...,
        description="Explicit confirmation that the creator will manage this profile.",
    )


class UpdateChildProfileRequest(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=100)
    age_group: str | None = Field(None, pattern="^(infant|toddler|child|teen)$")
    version: int = Field(
        ..., description="Expected current version for optimistic concurrency."
    )


class ArchiveChildProfileRequest(BaseModel):
    current_password: str = Field(
        ..., min_length=1, description="Server-verified reauthentication password."
    )
    version: int = Field(..., description="Expected current version.")


class GuardianEntry(BaseModel):
    user_id: uuid.UUID
    display_name: str
    status: str
    is_current_user: bool = False
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ChildProfileSummary(BaseModel):
    id: uuid.UUID
    household_id: uuid.UUID
    display_name: str
    age_group: str | None
    status: str
    version: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ChildProfileDetailResponse(BaseModel):
    child: ChildProfileSummary
    guardians: list[GuardianEntry]


class ChildProfileListResponse(BaseModel):
    children: list[ChildProfileSummary]


class ProposeGuardianRequest(BaseModel):
    proposed_adult_user_id: uuid.UUID
    current_password: str = Field(
        ..., min_length=1, description="Server-verified reauthentication password."
    )


class GuardianInvitationReviewResponse(BaseModel):
    invitation_id: uuid.UUID
    child_id: uuid.UUID
    child_display_name: str
    proposing_guardian_name: str
    expires_at: datetime
    status: str


class GuardianInvitationListResponse(BaseModel):
    invitations: list[GuardianInvitationReviewResponse]


class RelinquishGuardianshipRequest(BaseModel):
    current_password: str = Field(
        ..., min_length=1, description="Server-verified reauthentication password."
    )


# --- PHASE 1C.3: PRIVACY PREFERENCES SCHEMAS ---


class PrivacyPreferenceResponse(BaseModel):
    household_id: uuid.UUID
    user_id: uuid.UUID
    detail_visibility: str  # 'private', 'selected_adults', 'household'
    allow_matching: bool
    allow_busy_time: bool
    selected_adult_ids: list[uuid.UUID]
    version: int
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UpdatePrivacyPreferenceRequest(BaseModel):
    detail_visibility: str = Field(..., pattern="^(private|selected_adults|household)$")
    allow_matching: bool = False
    allow_busy_time: bool = False
    selected_adult_ids: list[uuid.UUID] = Field(default_factory=list)
    version: int = Field(
        ..., description="Expected current version for optimistic concurrency."
    )


class HouseholdLocationUpdateRequest(BaseModel):
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    label: str | None = Field(default=None, max_length=120)


class HouseholdLocationResponse(BaseModel):
    household_id: uuid.UUID
    has_location: bool
    approximate_latitude: float | None = None
    approximate_longitude: float | None = None
    label: str | None = None
    updated_at: datetime | None = None
    can_edit: bool = False
