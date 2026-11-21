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
