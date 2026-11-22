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
