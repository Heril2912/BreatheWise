import uuid
from datetime import date, datetime
from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ActivityStatusEnum(str, Enum):
    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class SubjectTypeEnum(str, Enum):
    ADULT = "adult"
    CHILD = "child"


class SupportedOperationEnum(str, Enum):
    CREATE_ACTIVITY = "create_activity"
    UPDATE_ACTIVITY = "update_activity"
    QUERY_ACTIVITIES = "query_activities"


# -------------------------------------------------------------------------
# Manual Activity Contracts (Client Payloads & Responses)
# -------------------------------------------------------------------------


class ManualCreateActivityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=200)

    # Subject specification: if not provided, defaults to authenticated actor (adult)
    subject_type: SubjectTypeEnum = Field(default=SubjectTypeEnum.ADULT)
    # When subject_type == 'child', subject_child_id is required
    subject_child_id: uuid.UUID | None = None

    # Schedule semantics:
    # Option A: unscheduled (scheduled_date=None, scheduled_start=None, scheduled_end=None)
    # Option B: date-only (scheduled_date provided, start/end None)
    # Option C: exact instant (scheduled_start provided, scheduled_date None, optional scheduled_end)
    scheduled_date: date | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None

    @field_validator("title")
    @classmethod
    def validate_title_stripped(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Activity title cannot be empty or whitespace.")
        return s

    @field_validator("description", "location")
    @classmethod
    def strip_optional_strings(cls, v: str | None) -> str | None:
        if v is not None:
            s = v.strip()
            return s if s else None
        return None

    @model_validator(mode="after")
    def validate_schedule_and_subject(self) -> ManualCreateActivityRequest:
        # Subject validation
        if self.subject_type == SubjectTypeEnum.CHILD and not self.subject_child_id:
            raise ValueError("subject_child_id must be provided when subject_type is 'child'.")
        if self.subject_type == SubjectTypeEnum.ADULT and self.subject_child_id is not None:
            raise ValueError("subject_child_id must be null when subject_type is 'adult'.")

        # Schedule validation
        has_date = self.scheduled_date is not None
        has_start = self.scheduled_start is not None
        has_end = self.scheduled_end is not None

        if has_date and (has_start or has_end):
            raise ValueError(
                "Conflicting schedule fields: cannot set both scheduled_date and scheduled_start/end."
            )
        if has_end and not has_start:
            raise ValueError("scheduled_end requires scheduled_start to be set.")
        if has_start and has_end and self.scheduled_end <= self.scheduled_start:
            raise ValueError("scheduled_end must be strictly after scheduled_start.")

        return self


class ManualUpdateActivityRequest(BaseModel):
    """
    Explicit patch contract for activities.
    - Omitted fields (None) remain unchanged.
    - Fields listed in clear_fields are set to None.
    - Setting a field in the body and also in clear_fields is rejected.
    - Required fields (title, status) cannot be cleared.
    - Target version is required for optimistic concurrency.
    """
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(..., ge=1, description="Expected record version for optimistic locking")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=200)
    status: ActivityStatusEnum | None = None

    # Modifying schedule
    scheduled_date: date | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None

    # Explicit list of optional fields to clear: 'description', 'location', 'scheduled_date', 'scheduled_start', 'scheduled_end', 'schedule'
    clear_fields: list[str] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def validate_title_stripped(cls, v: str | None) -> str | None:
        if v is not None:
            s = v.strip()
            if not s:
                raise ValueError("Activity title cannot be empty or whitespace.")
            return s
        return None

    @model_validator(mode="after")
    def validate_update_semantics(self) -> ManualUpdateActivityRequest:
        # Disallowed clear fields
        disallowed_clears = {"title", "status", "id", "household_id", "creator_user_id", "subject_user_id", "subject_child_id", "version", "created_at", "updated_at"}
        allowed_clears = {"description", "location", "scheduled_date", "scheduled_start", "scheduled_end", "schedule"}
        
        for field in self.clear_fields:
            if field in disallowed_clears:
                raise ValueError(f"Required or protected field '{field}' cannot be cleared.")
            if field not in allowed_clears:
                raise ValueError(f"Unknown or un-clearable field '{field}' in clear_fields.")

        # Cannot set and clear the same field
        if "description" in self.clear_fields and self.description is not None:
            raise ValueError("Cannot set and clear 'description' in the same request.")
        if "location" in self.clear_fields and self.location is not None:
            raise ValueError("Cannot set and clear 'location' in the same request.")
        if "scheduled_date" in self.clear_fields and self.scheduled_date is not None:
            raise ValueError("Cannot set and clear 'scheduled_date' in the same request.")
        if "scheduled_start" in self.clear_fields and self.scheduled_start is not None:
            raise ValueError("Cannot set and clear 'scheduled_start' in the same request.")
        if "scheduled_end" in self.clear_fields and self.scheduled_end is not None:
            raise ValueError("Cannot set and clear 'scheduled_end' in the same request.")

        # If clearing schedule completely
        if "schedule" in self.clear_fields and (
            self.scheduled_date is not None
            or self.scheduled_start is not None
            or self.scheduled_end is not None
        ):
            raise ValueError("Cannot set schedule fields when 'schedule' is specified in clear_fields.")

        # Range check if both start and end are provided in update
        if (
            self.scheduled_start is not None
            and self.scheduled_end is not None
            and self.scheduled_end <= self.scheduled_start
        ):
            raise ValueError("scheduled_end must be strictly after scheduled_start.")
        if self.scheduled_date is not None and (self.scheduled_start is not None or self.scheduled_end is not None):
            raise ValueError("Conflicting schedule fields: cannot set both date and start/end in update.")

        return self


class ActivityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    household_id: uuid.UUID
    creator_user_id: uuid.UUID
    subject_type: SubjectTypeEnum
    subject_user_id: uuid.UUID | None
    subject_child_id: uuid.UUID | None
    title: str
    description: str | None
    location: str | None
    status: ActivityStatusEnum
    scheduled_date: date | None
    scheduled_start: datetime | None
    scheduled_end: datetime | None
    version: int
    completed_at: datetime | None = None
    purge_eligible_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


# -------------------------------------------------------------------------
# Phase 3C.1 Progress & Lifecycle Schemas
# -------------------------------------------------------------------------


class ProgressKindEnum(str, Enum):
    DURATION = "duration"
    COUNT = "count"


class ProgressUnitEnum(str, Enum):
    MINUTES = "minutes"
    HOURS = "hours"
    REPETITIONS = "repetitions"
    STEPS = "steps"
    KM = "km"
    METERS = "meters"
    SESSIONS = "sessions"


class ProgressStatusEnum(str, Enum):
    ACTIVE = "active"
    CORRECTED = "corrected"


class ProgressReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    progress_kind: ProgressKindEnum
    amount: float = Field(..., gt=0)
    unit: ProgressUnitEnum
    occurrence_time: datetime | None = None
    note: str | None = Field(default=None, max_length=500)

    @field_validator("amount")
    @classmethod
    def validate_amount_finite(cls, v: float) -> float:
        if v <= 0 or v > 1000000:
            raise ValueError("Progress amount must be positive and bounded (<= 1,000,000).")
        return round(v, 2)


class ProgressCorrectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(..., ge=1, description="Expected version of the progress report to correct")
    amount: float = Field(..., gt=0)
    unit: ProgressUnitEnum
    occurrence_time: datetime | None = None
    note: str | None = Field(default=None, max_length=500)
    correction_reason: str | None = Field(default=None, max_length=500)

    @field_validator("amount")
    @classmethod
    def validate_amount_finite(cls, v: float) -> float:
        if v <= 0 or v > 1000000:
            raise ValueError("Progress amount must be positive and bounded (<= 1,000,000).")
        return round(v, 2)


class ProgressReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    activity_id: uuid.UUID
    household_id: uuid.UUID
    actor_user_id: uuid.UUID
    progress_kind: ProgressKindEnum
    amount: float
    unit: ProgressUnitEnum
    occurrence_time: datetime
    note: str | None = None
    status: ProgressStatusEnum
    version: int
    correction_of_id: uuid.UUID | None = None
    corrected_by_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class ProgressSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activity_id: uuid.UUID
    total_duration_minutes: float = 0.0
    total_count: float = 0.0
    count_unit: str | None = None
    active_reports_count: int = 0
    is_completed: bool = False
    completed_at: datetime | None = None


class ProgressListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activity_id: uuid.UUID
    summary: ProgressSummary
    reports: list[ProgressReportResponse]
    total_count: int


class ActivityCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(..., ge=1, description="Expected activity version")
    completion_time: datetime | None = Field(default=None, description="Optional occurrence instant")


class ActivityReopenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(..., ge=1, description="Expected activity version")
    target_status: ActivityStatusEnum = Field(
        default=ActivityStatusEnum.PLANNED,
        description="Target status upon reopening (planned or in_progress)",
    )


class ActivityListQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject_type: SubjectTypeEnum | None = None
    subject_id: uuid.UUID | None = None  # user_id or child_id depending on subject_type
    status: ActivityStatusEnum | None = None
    include_archived: bool = Field(
        default=False,
        description="Whether to include unexpired completed activities (archive view). Purge-eligible records are always excluded.",
    )
    from_date: date | None = None
    to_date: date | None = None
    q: str | None = Field(default=None, max_length=200)
    unscheduled_only: bool = False
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class ActivityListResponse(BaseModel):
    activities: list[ActivityResponse]
    total_count: int
    limit: int
    offset: int


class ActivityPermanentDeleteItem(BaseModel):
    activity_id: uuid.UUID
    expected_version: int = Field(ge=1)


class ActivityPermanentDeleteRequest(BaseModel):
    items: list[ActivityPermanentDeleteItem] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def validate_unique_ids(self) -> "ActivityPermanentDeleteRequest":
        ids = [item.activity_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate activity_id values are not allowed.")
        return self


class ActivityPermanentDeleteResponse(BaseModel):
    deleted_ids: list[uuid.UUID]
    deleted_count: int


# -------------------------------------------------------------------------
# Future Assistant & Proposal Contracts (Provider-Independent)
# -------------------------------------------------------------------------


class InterpretationEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    turn_id: str | None = None
    quote: str = Field(..., max_length=500)


class ProposedCreateActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal[SupportedOperationEnum.CREATE_ACTIVITY] = SupportedOperationEnum.CREATE_ACTIVITY
    title: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=200)
    subject_type: SubjectTypeEnum = SubjectTypeEnum.ADULT
    subject_child_id: uuid.UUID | None = None
    scheduled_date: date | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    evidence: list[InterpretationEvidence] = Field(default_factory=list)


class ProposedUpdateActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal[SupportedOperationEnum.UPDATE_ACTIVITY] = SupportedOperationEnum.UPDATE_ACTIVITY
    target_activity_id: uuid.UUID
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=200)
    status: ActivityStatusEnum | None = None
    scheduled_date: date | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    clear_fields: list[str] = Field(default_factory=list)
    evidence: list[InterpretationEvidence] = Field(default_factory=list)


class ProposedQueryActivities(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal[SupportedOperationEnum.QUERY_ACTIVITIES] = SupportedOperationEnum.QUERY_ACTIVITIES
    query_text: str | None = None
    status: ActivityStatusEnum | None = None
    target_date: date | None = None
    evidence: list[InterpretationEvidence] = Field(default_factory=list)


ProposedOperation = Annotated[
    ProposedCreateActivity | ProposedUpdateActivity | ProposedQueryActivities,
    Field(discriminator="operation"),
]


# Discriminated interpretation outcomes
class ProposeDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["propose"] = "propose"
    operations: list[ProposedOperation] = Field(..., min_length=1)


class ClarifyDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["clarify"] = "clarify"
    question: str = Field(..., min_length=1, max_length=500)
    candidate_activity_ids: list[uuid.UUID] = Field(default_factory=list)


class QueryDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["query"] = "query"
    query_operation: ProposedQueryActivities


class NoActionDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["no_action"] = "no_action"
    reason: str = Field(..., max_length=500)


InterpretationResult = Annotated[
    ProposeDecision | ClarifyDecision | QueryDecision | NoActionDecision,
    Field(discriminator="decision"),
]


# Backend-validated proposal (Ready for user review before persistence in Phase 2B/2C)
class ValidatedProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposal_id: uuid.UUID
    household_id: uuid.UUID
    actor_user_id: uuid.UUID
    operations: list[ProposedOperation]
    target_activity_versions: dict[str, int] = Field(default_factory=dict)
    expires_at: datetime
    created_at: datetime
