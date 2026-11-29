"""
Pydantic contracts and schemas for AI interpretation in Phase 2B.2.

These contracts maintain strict separation between:
1. Untrusted model output parsed from provider.
2. Normalized internal interpretation result.
3. Validated proposals (Phase 2B.3) and saved domain activities.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.planner.schemas import (
    ActivityStatusEnum,
    ProgressKindEnum,
    ProgressUnitEnum,
    SubjectTypeEnum,
    SupportedOperationEnum,
)

INTERPRETATION_SCHEMA_VERSION = "2026-11-28.v7"


class ActivitySettingEnum(str, Enum):
    OUTDOOR = "outdoor"
    INDOOR = "indoor"
    UNKNOWN = "unknown"


class ActivityCategoryEnum(str, Enum):
    WALK = "walk"
    RUN = "run"
    CYCLING = "cycling"
    PLAY = "play"
    COMMUTE = "commute"
    OTHER = "other"
    UNKNOWN = "unknown"


class ActivityContext(BaseModel):
    """Bounded, validated activity context extracted alongside CRUD interpretation."""

    model_config = ConfigDict(extra="forbid")
    setting: ActivitySettingEnum = ActivitySettingEnum.UNKNOWN
    category: ActivityCategoryEnum = ActivityCategoryEnum.UNKNOWN
    evidence: list[str] = Field(default_factory=list, max_length=3)
    qualifiers: dict[str, bool | str] = Field(default_factory=dict)


class CrudFamilyEnum(str, Enum):
    CREATE = "create"
    READ = "read"
    UPDATE = "update"
    DELETE = "delete"


class ScheduleTypeEnum(str, Enum):
    UNSCHEDULED = "unscheduled"
    DATE_ONLY = "date_only"
    EXACT_TIME = "exact_time"


class UnresolvedConstraint(BaseModel):
    """Represents a constraint extracted from user text that cannot yet be executed in the owning domain."""
    model_config = ConfigDict(extra="forbid")
    constraint_type: str = Field(..., max_length=100)  # e.g., "recurrence", "flexibility_window", "weather_condition"
    raw_expression: str = Field(..., max_length=500)
    reason: str = Field(..., max_length=500)


class InterpretationEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    turn_id: str | None = None
    quote: str = Field(..., min_length=1, max_length=500)

    @field_validator("quote")
    @classmethod
    def validate_quote_stripped(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Evidence quote cannot be empty or whitespace.")
        return s


class RawProposedCreateActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    crud_family: Literal[CrudFamilyEnum.CREATE] = CrudFamilyEnum.CREATE
    operation: Literal[SupportedOperationEnum.CREATE_ACTIVITY] = (
        SupportedOperationEnum.CREATE_ACTIVITY
    )
    title: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=200)
    subject_type: SubjectTypeEnum = SubjectTypeEnum.ADULT
    subject_child_id: uuid.UUID | None = None
    schedule_type: ScheduleTypeEnum | None = None
    scheduled_date: date | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    raw_time_expression: str | None = Field(default=None, max_length=200)
    unresolved_constraints: list[UnresolvedConstraint] = Field(default_factory=list)
    evidence: list[InterpretationEvidence] = Field(default_factory=list, max_length=10)

    @field_validator("title")
    @classmethod
    def validate_title_stripped(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Activity title cannot be empty or whitespace.")
        # Reject generic fallback titles from extraction failure
        if s.lower() in {"activity", "unscheduled", "new activity", "none", "null"}:
            raise ValueError("A meaningful, specific activity title is required; generic fallback titles are rejected.")
        return s

    @model_validator(mode="after")
    def validate_schedule_consistency(self) -> RawProposedCreateActivity:
        # Infer or validate schedule_type
        if self.scheduled_date is not None and (
            self.scheduled_start is not None or self.scheduled_end is not None
        ):
            raise ValueError("Cannot specify both scheduled_date and scheduled_start/end.")
        if self.scheduled_end is not None and self.scheduled_start is None:
            raise ValueError("scheduled_end requires scheduled_start.")
        if (
            self.scheduled_start is not None
            and self.scheduled_end is not None
            and self.scheduled_end <= self.scheduled_start
        ):
            raise ValueError("scheduled_end must be strictly after scheduled_start.")

        # Duration consistency with scheduled_start/end
        if self.scheduled_start is not None and self.scheduled_end is not None and self.duration_minutes is not None:
            calc_minutes = int((self.scheduled_end - self.scheduled_start).total_seconds() / 60)
            if self.duration_minutes != calc_minutes:
                raise ValueError(
                    f"duration_minutes ({self.duration_minutes}) conflicts with start/end duration ({calc_minutes} mins)."
                )

        if self.schedule_type is None:
            if self.scheduled_start is not None:
                self.schedule_type = ScheduleTypeEnum.EXACT_TIME
            elif self.scheduled_date is not None:
                self.schedule_type = ScheduleTypeEnum.DATE_ONLY
            else:
                self.schedule_type = ScheduleTypeEnum.UNSCHEDULED

        return self


ALLOWED_CLEAR_FIELDS = {
    "description",
    "location",
    "scheduled_date",
    "scheduled_start",
    "scheduled_end",
    "schedule",
}


class RawProposedUpdateActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    crud_family: Literal[CrudFamilyEnum.UPDATE] = CrudFamilyEnum.UPDATE
    operation: Literal[SupportedOperationEnum.UPDATE_ACTIVITY] = (
        SupportedOperationEnum.UPDATE_ACTIVITY
    )
    target_activity_id: uuid.UUID
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=200)
    status: ActivityStatusEnum | None = None
    schedule_type: ScheduleTypeEnum | None = None
    scheduled_date: date | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    raw_time_expression: str | None = Field(default=None, max_length=200)
    clear_fields: list[str] = Field(default_factory=list, max_length=6)
    unresolved_constraints: list[UnresolvedConstraint] = Field(default_factory=list)
    evidence: list[InterpretationEvidence] = Field(default_factory=list, max_length=10)

    @field_validator("title")
    @classmethod
    def validate_title_stripped(cls, v: str | None) -> str | None:
        if v is not None:
            s = v.strip()
            if not s:
                raise ValueError("Activity title cannot be empty or whitespace.")
            if s.lower() in {"activity", "unscheduled", "new activity", "none", "null"}:
                raise ValueError("Activity title cannot be a generic fallback.")
            return s
        return None

    @model_validator(mode="after")
    def validate_update_constraints(self) -> RawProposedUpdateActivity:
        for f in self.clear_fields:
            if f not in ALLOWED_CLEAR_FIELDS:
                raise ValueError(f"Field '{f}' is not permitted in clear_fields.")

        # Check collision between setting and clearing
        if "description" in self.clear_fields and self.description is not None:
            raise ValueError("Cannot set and clear description in the same update.")
        if "location" in self.clear_fields and self.location is not None:
            raise ValueError("Cannot set and clear location in the same update.")
        if "scheduled_date" in self.clear_fields and self.scheduled_date is not None:
            raise ValueError("Cannot set and clear scheduled_date in the same update.")
        if "scheduled_start" in self.clear_fields and self.scheduled_start is not None:
            raise ValueError("Cannot set and clear scheduled_start in the same update.")
        if "scheduled_end" in self.clear_fields and self.scheduled_end is not None:
            raise ValueError("Cannot set and clear scheduled_end in the same update.")
        if "schedule" in self.clear_fields and (
            self.scheduled_date is not None
            or self.scheduled_start is not None
            or self.scheduled_end is not None
        ):
            raise ValueError("Cannot set schedule fields when schedule is cleared.")

        if (
            self.scheduled_start is not None
            and self.scheduled_end is not None
            and self.scheduled_end <= self.scheduled_start
        ):
            raise ValueError("scheduled_end must be strictly after scheduled_start.")
        if self.scheduled_date is not None and (
            self.scheduled_start is not None or self.scheduled_end is not None
        ):
            raise ValueError("Cannot set both date and start/end in update.")
        return self


class RawProposedQueryActivities(BaseModel):
    model_config = ConfigDict(extra="forbid")
    crud_family: Literal[CrudFamilyEnum.READ] = CrudFamilyEnum.READ
    operation: Literal[SupportedOperationEnum.QUERY_ACTIVITIES] = (
        SupportedOperationEnum.QUERY_ACTIVITIES
    )
    query_text: str | None = Field(default=None, max_length=200)
    status: ActivityStatusEnum | None = None
    target_date: date | None = None
    unscheduled_only: bool = False
    evidence: list[InterpretationEvidence] = Field(default_factory=list, max_length=10)


class RawProposedReportProgress(BaseModel):
    model_config = ConfigDict(extra="forbid")
    crud_family: Literal[CrudFamilyEnum.UPDATE] = CrudFamilyEnum.UPDATE
    operation: Literal["report_progress"] = "report_progress"
    target_activity_id: uuid.UUID
    progress_kind: ProgressKindEnum
    amount: float = Field(..., gt=0)
    unit: ProgressUnitEnum
    occurrence_time: datetime | None = None
    note: str | None = Field(default=None, max_length=500)
    evidence: list[InterpretationEvidence] = Field(default_factory=list, max_length=10)

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v: float) -> float:
        if v <= 0 or v > 1000000:
            raise ValueError("Progress amount must be positive and bounded (<= 1,000,000).")
        return round(v, 2)


class RawProposedCorrectProgress(BaseModel):
    model_config = ConfigDict(extra="forbid")
    crud_family: Literal[CrudFamilyEnum.UPDATE] = CrudFamilyEnum.UPDATE
    operation: Literal["correct_progress"] = "correct_progress"
    target_activity_id: uuid.UUID
    target_report_id: uuid.UUID | None = None
    amount: float = Field(..., gt=0)
    unit: ProgressUnitEnum
    occurrence_time: datetime | None = None
    note: str | None = Field(default=None, max_length=500)
    correction_reason: str | None = Field(default=None, max_length=500)
    evidence: list[InterpretationEvidence] = Field(default_factory=list, max_length=10)

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v: float) -> float:
        if v <= 0 or v > 1000000:
            raise ValueError("Corrected amount must be positive and bounded (<= 1,000,000).")
        return round(v, 2)


class RawProposedCompleteActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    crud_family: Literal[CrudFamilyEnum.UPDATE] = CrudFamilyEnum.UPDATE
    operation: Literal["complete_activity"] = "complete_activity"
    target_activity_id: uuid.UUID
    completion_time: datetime | None = None
    evidence: list[InterpretationEvidence] = Field(default_factory=list, max_length=10)


class RawProposedReopenActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    crud_family: Literal[CrudFamilyEnum.UPDATE] = CrudFamilyEnum.UPDATE
    operation: Literal["reopen_activity"] = "reopen_activity"
    target_activity_id: uuid.UUID
    target_status: ActivityStatusEnum = ActivityStatusEnum.PLANNED
    evidence: list[InterpretationEvidence] = Field(default_factory=list, max_length=10)


class RawProposedCancelActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    crud_family: Literal[CrudFamilyEnum.DELETE] = CrudFamilyEnum.DELETE
    operation: Literal["cancel_activity"] = "cancel_activity"
    target_activity_id: uuid.UUID
    reason: str | None = Field(default=None, max_length=500)
    evidence: list[InterpretationEvidence] = Field(default_factory=list, max_length=10)


RawProposedOperation = Annotated[
    RawProposedCreateActivity
    | RawProposedUpdateActivity
    | RawProposedQueryActivities
    | RawProposedReportProgress
    | RawProposedCorrectProgress
    | RawProposedCompleteActivity
    | RawProposedReopenActivity
    | RawProposedCancelActivity,
    Field(discriminator="operation"),
]


# Discriminated interpretation outcomes with hybrid conversational message
class RawProposeDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["propose"] = "propose"
    assistant_message: str | None = Field(default=None, max_length=500, description="Compact user-facing conversational explanation")
    operations: list[RawProposedOperation] = Field(..., min_length=1, max_length=1)
    activity_setting: Literal["outdoor", "indoor", "unknown"] | None = Field(
        default=None,
        description="Optional activity setting metadata: outdoor, indoor, or unknown",
    )
    activity_category: str | None = Field(
        default=None,
        max_length=40,
        description="Optional activity category: walk, run, cycling, play, commute, other, or unknown",
    )
    activity_setting_evidence: str | None = Field(
        default=None,
        max_length=160,
        description="Short phrase from user input supporting activity_setting",
    )


def extract_activity_context(raw: RawProposeDecision) -> ActivityContext:
    """Map flat provider context fields into bounded internal ActivityContext."""
    try:
        setting = ActivitySettingEnum(raw.activity_setting) if raw.activity_setting else ActivitySettingEnum.UNKNOWN
    except ValueError:
        setting = ActivitySettingEnum.UNKNOWN

    try:
        cat_str = (raw.activity_category or "").strip().lower()
        category = ActivityCategoryEnum(cat_str) if cat_str else ActivityCategoryEnum.UNKNOWN
    except ValueError:
        category = ActivityCategoryEnum.UNKNOWN

    evidence = [raw.activity_setting_evidence.strip()] if raw.activity_setting_evidence and raw.activity_setting_evidence.strip() else []
    return ActivityContext(setting=setting, category=category, evidence=evidence)


class RawClarifyDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["clarify"] = "clarify"
    question: str = Field(..., min_length=1, max_length=500)
    assistant_message: str | None = Field(default=None, max_length=500, description="Canonical user-facing question/message")
    candidate_activity_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)

    @field_validator("question")
    @classmethod
    def validate_no_raw_uuids_in_question(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Clarification question cannot be empty.")
        # Reject asking the user for internal IDs/UUIDs
        lower = s.lower()
        if "or id" in lower or "activity id" in lower or "uuid" in lower:
            raise ValueError("Clarification question must not ask users for internal IDs or technical UUIDs.")
        return s


class RawQueryDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["query"] = "query"
    assistant_message: str | None = Field(default=None, max_length=500)
    query_operation: RawProposedQueryActivities


class RawNoActionDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["no_action"] = "no_action"
    reason: str = Field(..., min_length=1, max_length=500)
    assistant_message: str | None = Field(default=None, max_length=500)


RawInterpretationPayload = Annotated[
    RawProposeDecision | RawClarifyDecision | RawQueryDecision | RawNoActionDecision,
    Field(discriminator="decision"),
]


# Service Input Context Envelope
class CandidateActivitySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID
    version: int | None = None
    title: str = Field(..., max_length=200)
    status: ActivityStatusEnum
    schedule_type: ScheduleTypeEnum | None = None
    scheduled_date: date | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    duration_minutes: int | None = None
    location: str | None = Field(default=None, max_length=200)
    subject_type: SubjectTypeEnum = SubjectTypeEnum.ADULT


class RetrievalScopeSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject_scope: str = Field(default="authorized_household", max_length=100)
    date_window: str | None = Field(default=None, max_length=100)
    result_limit: int = Field(default=10, ge=1, le=50)
    total_matched: int = Field(default=0, ge=0)
    truncated: bool = False


class ConversationTurnSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    turn_id: str
    role: Literal["user", "assistant"]
    text: str = Field(..., max_length=1000)


class PartialDraftActivity(BaseModel):
    """Accumulated validated/partial draft from prior turns."""
    model_config = ConfigDict(extra="forbid")
    operation: SupportedOperationEnum
    target_activity_id: uuid.UUID | None = None
    title: str | None = None
    description: str | None = None
    location: str | None = None
    schedule_type: ScheduleTypeEnum | None = None
    scheduled_date: date | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    duration_minutes: int | None = None
    raw_time_expression: str | None = None
    clear_fields: list[str] = Field(default_factory=list)


class InterpretationContextEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_text: str = Field(..., min_length=1, max_length=2000)
    timezone: str = Field(default="UTC", max_length=100)
    request_timestamp: datetime = Field(...)
    candidates: list[CandidateActivitySummary] = Field(default_factory=list, max_length=10)
    pending_context: str | None = Field(default=None, max_length=1000)
    
    # Phase 3A.1 Context Expansion
    original_request_text: str | None = Field(default=None, max_length=2000)
    accumulated_draft: PartialDraftActivity | None = None
    pending_question: str | None = Field(default=None, max_length=500)
    unresolved_fields: list[str] = Field(default_factory=list, max_length=10)
    previous_assistant_message: str | None = Field(default=None, max_length=1000)
    recent_turns: list[ConversationTurnSummary] = Field(default_factory=list, max_length=6)

    # Phase 3B.2 Conversation Focus & Context Extension
    current_focus: ActivityFocusSummary | None = None
    retrieval_scope: RetrievalScopeSummary | None = None

    @field_validator("user_text")
    @classmethod
    def validate_non_empty_text(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("user_text cannot be empty or whitespace.")
        return s


class InterpretationDiagnostics(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str = "gemini"
    prompt_version: str
    schema_version: str
    model: str
    duration_ms: float
    attempt_count: int = 1
    correlation_id: str | None = None
    finish_reason: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    thoughts_tokens: int | None = None
    total_tokens: int | None = None
    validation_status: str
    rejection_reason: str | None = None


class InterpretationResultEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: (
        RawProposeDecision
        | RawClarifyDecision
        | RawQueryDecision
        | RawNoActionDecision
        | None
    ) = None
    is_valid: bool
    error_code: str | None = None
    error_message: str | None = None
    diagnostics: InterpretationDiagnostics


# -----------------------------------------------------------------------------
# Phase 2B.3 Backend-Validated Proposal Preview & API Response Contracts
# -----------------------------------------------------------------------------


class CreateActivityPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal[SupportedOperationEnum.CREATE_ACTIVITY] = (
        SupportedOperationEnum.CREATE_ACTIVITY
    )
    title: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    location: str | None = None
    subject_type: SubjectTypeEnum = SubjectTypeEnum.ADULT
    subject_user_id: uuid.UUID | None = None
    subject_child_id: uuid.UUID | None = None
    schedule_type: ScheduleTypeEnum = ScheduleTypeEnum.UNSCHEDULED
    scheduled_date: date | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    duration_minutes: int | None = None
    raw_time_expression: str | None = None
    unresolved_constraints: list[UnresolvedConstraint] = Field(default_factory=list)
    evidence: list[InterpretationEvidence] = Field(default_factory=list)


class UpdateActivityPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal[SupportedOperationEnum.UPDATE_ACTIVITY] = (
        SupportedOperationEnum.UPDATE_ACTIVITY
    )
    target_activity_id: uuid.UUID
    target_version: int
    before_state: dict[str, Any]
    proposed_changes: dict[str, Any]
    clear_fields: list[str] = Field(default_factory=list)
    schedule_type: ScheduleTypeEnum | None = None
    duration_minutes: int | None = None
    raw_time_expression: str | None = None
    unresolved_constraints: list[UnresolvedConstraint] = Field(default_factory=list)
    evidence: list[InterpretationEvidence] = Field(default_factory=list)


class ReportProgressPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["report_progress"] = "report_progress"
    target_activity_id: uuid.UUID
    target_version: int
    activity_title: str
    progress_kind: ProgressKindEnum
    amount: float
    unit: ProgressUnitEnum
    occurrence_time: datetime
    note: str | None = None
    current_total_duration: float = 0.0
    current_total_count: float = 0.0
    new_total_duration: float = 0.0
    new_total_count: float = 0.0
    evidence: list[InterpretationEvidence] = Field(default_factory=list)
    raw_time_expression: str | None = None


class CorrectProgressPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["correct_progress"] = "correct_progress"
    target_activity_id: uuid.UUID
    target_version: int
    target_report_id: uuid.UUID
    report_expected_version: int
    activity_title: str
    progress_kind: ProgressKindEnum
    original_amount: float
    corrected_amount: float
    unit: ProgressUnitEnum
    occurrence_time: datetime
    correction_reason: str | None = None
    new_total_duration: float = 0.0
    new_total_count: float = 0.0
    evidence: list[InterpretationEvidence] = Field(default_factory=list)
    raw_time_expression: str | None = None


class CompleteActivityPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["complete_activity"] = "complete_activity"
    target_activity_id: uuid.UUID
    target_version: int
    activity_title: str
    completion_time: datetime
    previous_status: ActivityStatusEnum
    evidence: list[InterpretationEvidence] = Field(default_factory=list)
    raw_time_expression: str | None = None


class ReopenActivityPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["reopen_activity"] = "reopen_activity"
    target_activity_id: uuid.UUID
    target_version: int
    activity_title: str
    target_status: ActivityStatusEnum
    previous_status: ActivityStatusEnum
    evidence: list[InterpretationEvidence] = Field(default_factory=list)
    raw_time_expression: str | None = None


class CancelActivityPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["cancel_activity"] = "cancel_activity"
    target_activity_id: uuid.UUID
    target_version: int
    activity_title: str
    previous_status: ActivityStatusEnum
    reason: str | None = None
    evidence: list[InterpretationEvidence] = Field(default_factory=list)
    raw_time_expression: str | None = None


ValidatedPreviewOperation = Annotated[
    CreateActivityPreview
    | UpdateActivityPreview
    | ReportProgressPreview
    | CorrectProgressPreview
    | CompleteActivityPreview
    | ReopenActivityPreview
    | CancelActivityPreview,
    Field(discriminator="operation"),
]


class SpeechMetadata(BaseModel):
    """
    Grounded speakable text and metadata associated with an assistant response (Phase 5B.1).
    Ready for client playback or explicit synthesis via Kokoro TTS.
    """
    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., max_length=500, description="Speakable concise text")
    voice: str = Field(default="af_heart", description="Allowlisted voice name")
    speed: float = Field(default=1.0, ge=0.8, le=1.2, description="Speech rate")
    response_kind: str = Field(..., description="Kind of response")
    reference_id: str | None = Field(default=None, description="Correlating entity ID")


class ProposalPreviewResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_kind: Literal["unpersisted_preview"] = "unpersisted_preview"
    assistant_message: str | None = None
    operation: ValidatedPreviewOperation
    speech: SpeechMetadata | None = Field(
        default=None, description="Optional grounded speakable text and metadata (Phase 5B.1)"
    )


class AssistantProposeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_kind: Literal["proposal_preview"] = "proposal_preview"
    workflow_id: uuid.UUID | None = Field(
        default=None, description="Persisted workflow identifier (Phase 2C.1)"
    )
    workflow_revision: int = Field(default=1, description="Optimistic workflow revision counter")
    proposal_id: uuid.UUID = Field(
        description="Persisted pending proposal identifier"
    )
    household_id: uuid.UUID
    actor_user_id: uuid.UUID
    status: Literal["pending_review"] = "pending_review"
    review_required: Literal[True] = True
    operation: ValidatedPreviewOperation
    expires_at: datetime
    assistant_message: str | None = Field(
        default=None, description="User-facing conversational explanation"
    )
    notice: str = Field(
        default="This is a pending proposal awaiting user review. No activity changes have been saved."
    )
    environmental_review: Any = Field(
        default=None,
        description="Optional Phase 4/5A pre-application environmental review for outdoor activities",
    )
    speech: SpeechMetadata | None = Field(
        default=None, description="Optional grounded speakable text and metadata (Phase 5B.1)"
    )


class AssistantClarifyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_kind: Literal["clarify"] = "clarify"
    workflow_id: uuid.UUID | None = Field(
        default=None, description="Persisted workflow identifier"
    )
    workflow_revision: int = Field(default=1, description="Optimistic workflow revision counter")
    clarification_id: uuid.UUID | None = None
    turn_number: int = 1
    question: str
    assistant_message: str | None = Field(
        default=None, description="User-facing conversational question"
    )
    candidate_activities: list[CandidateActivitySummary] = Field(default_factory=list)
    unresolved_fields: list[str] = Field(default_factory=list)
    expires_at: datetime | None = None
    speech: SpeechMetadata | None = Field(
        default=None, description="Optional grounded speakable text and metadata (Phase 5B.1)"
    )


class ActivityQueryMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID
    title: str
    status: ActivityStatusEnum
    scheduled_date: date | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    location: str | None = None
    subject_type: SubjectTypeEnum


class AssistantQueryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_kind: Literal["query_result"] = "query_result"
    query_text: str | None = None
    matching_activities: list[ActivityQueryMatch]
    total_matches: int
    is_truncated: bool
    assistant_message: str | None = Field(
        default=None, description="Conversational explanation of query results"
    )
    notice: str | None = None
    speech: SpeechMetadata | None = Field(
        default=None, description="Optional grounded speakable text and metadata (Phase 5B.1)"
    )


class AssistantNoActionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_kind: Literal["no_action"] = "no_action"
    reason: str
    assistant_message: str | None = Field(
        default=None, description="Conversational explanation of why no action was taken"
    )
    preserved_intent: str | None = None
    speech: SpeechMetadata | None = Field(
        default=None, description="Optional grounded speakable text and metadata (Phase 5B.1)"
    )


class EnvironmentalQuestionKind(str, Enum):
    WEATHER = "weather"
    AQI = "aqi"
    SUITABILITY = "suitability"
    HOME_GUIDANCE = "home_guidance"
    COMBINED = "combined"


class AssistantEnvironmentalReadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_kind: Literal["environmental_read"] = "environmental_read"
    question_kind: EnvironmentalQuestionKind
    location_label: str | None = None
    period_label: str | None = None
    weather_summary: str | None = None
    weather_available: bool = False
    aqi_summary: str | None = None
    aqi_available: bool = False
    aqi_convention: str | None = None
    official_category: str | None = None
    advice_severity: str | None = None
    home_guidance: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    assistant_message: str
    notice: str = "Read-only environmental guidance. No activities were created or modified."
    speech: SpeechMetadata | None = Field(
        default=None, description="Optional grounded speakable text and metadata"
    )


class AssistantErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_kind: Literal["error"] = "error"
    error_code: str
    message: str
    speech: SpeechMetadata | None = Field(
        default=None, description="Optional grounded speakable text and metadata (Phase 5B.1)"
    )


AssistantInterpretationResponse = Annotated[
    AssistantProposeResponse
    | ProposalPreviewResult
    | AssistantClarifyResponse
    | AssistantQueryResponse
    | AssistantEnvironmentalReadResponse
    | AssistantNoActionResponse
    | AssistantErrorResponse,
    Field(discriminator="result_kind"),
]


class InterpretationRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(..., min_length=1, max_length=2000)
    timezone: str = Field(default="UTC", max_length=100)
    submission_key: str | None = Field(
        default=None, max_length=128, description="Optional client idempotency submission key"
    )


class ClarificationReplyPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: uuid.UUID
    expected_revision: int = Field(..., ge=1)
    clarification_id: uuid.UUID
    reply_text: str = Field(..., min_length=1, max_length=1000)

    @field_validator("reply_text")
    @classmethod
    def validate_reply_text(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("reply_text cannot be empty or whitespace.")
        return s


# -----------------------------------------------------------------------------
# Phase 2C.2 Apply and Reject Proposal Payloads & Responses
# -----------------------------------------------------------------------------


class ApplyProposalPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(
        ..., ge=1, description="Expected workflow revision matching reviewed draft"
    )


class RejectProposalPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(
        ..., ge=1, description="Expected workflow revision matching reviewed draft"
    )
    reason: str | None = Field(default=None, max_length=500)


class ProposalApplyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_kind: Literal["proposal_applied"] = "proposal_applied"
    proposal_id: uuid.UUID
    workflow_id: uuid.UUID
    activity_id: uuid.UUID | None = None
    is_replayed: bool = Field(
        default=False,
        description="True if returning existing committed result from an earlier identical application",
    )
    is_purged: bool = Field(
        default=False,
        description="True if the associated activity was purged under retention policy",
    )
    applied_at: datetime
    message: str = "Proposal successfully applied and activity committed."
    speech: SpeechMetadata | None = Field(
        default=None, description="Optional grounded speakable text and metadata (Phase 5B.1)"
    )


class ProposalRejectResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_kind: Literal["proposal_rejected"] = "proposal_rejected"
    proposal_id: uuid.UUID
    workflow_id: uuid.UUID
    rejected_at: datetime
    message: str = "Proposal has been rejected and discarded. No activity changes were saved."
    speech: SpeechMetadata | None = Field(
        default=None, description="Optional grounded speakable text and metadata (Phase 5B.1)"
    )


# -----------------------------------------------------------------------------
# Phase 3B.1 Conversation & Activity Focus Schemas
# -----------------------------------------------------------------------------


class FocusSourceType(str, Enum):
    APPLIED_ACTIVITY = "applied_activity"
    EXPLICIT_SELECTION = "explicit_selection"
    RESOLVED_TARGET = "resolved_target"


class ActivityFocusSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    activity_id: uuid.UUID
    title: str
    focus_source: FocusSourceType
    observed_version: int
    scheduled_date: date | None = None
    scheduled_start: datetime | None = None
    subject_type: SubjectTypeEnum = SubjectTypeEnum.ADULT
    created_at: datetime
    expires_at: datetime


class ConversationTurnOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    turn_id: uuid.UUID
    sequence_number: int
    role: str
    content: str
    workflow_id: uuid.UUID | None = None
    created_at: datetime


class ConversationStateOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: uuid.UUID
    household_id: uuid.UUID
    actor_user_id: uuid.UUID
    status: str
    revision: int
    timezone: str
    ask_before_saving: bool = False
    active_workflow_id: uuid.UUID | None = None
    current_focus: ActivityFocusSummary | None = None
    recent_turns: list[ConversationTurnOut] = []
    expires_at: datetime
    ended_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ConversationResetPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(..., ge=1, description="Expected conversation revision to guard concurrency")
    reason: str | None = Field(default=None, max_length=500)


class ConversationResetResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_kind: Literal["conversation_reset"] = "conversation_reset"
    conversation_id: uuid.UUID
    revision: int
    message: str = "Conversation context reset. Focus and pending workflow cleared without deleting activities."


class ConversationFocusSelectPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    activity_id: uuid.UUID
    expected_revision: int = Field(..., ge=1, description="Expected conversation revision")


# ---------------------------------------------------------------------------
# Conversation Session & Saving Policy Contracts (Phase 6A.1)
# ---------------------------------------------------------------------------


class ConversationSessionStartPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    timezone: str = Field(default="UTC", min_length=1, max_length=100)
    resume_existing: bool = Field(
        default=True,
        description="If true, resumes the active session for (actor, household) when present.",
    )
    ask_before_saving: bool | None = Field(
        default=None,
        description="Optional initial confirmation preference when creating a new session.",
    )


class ConversationSessionPolicyUpdatePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ask_before_saving: bool
    expected_revision: int = Field(
        ..., ge=1, description="Expected conversation revision to guard concurrency"
    )


class ConversationSessionEndPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int | None = Field(
        default=None,
        ge=1,
        description="Optional expected conversation revision when ending an active session",
    )


class ConversationSessionOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: uuid.UUID
    household_id: uuid.UUID
    actor_user_id: uuid.UUID
    status: str
    revision: int
    ask_before_saving: bool
    timezone: str
    active_workflow_id: uuid.UUID | None = None
    last_interaction_at: datetime
    expires_at: datetime
    ended_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PendingConfirmationBinding(BaseModel):
    """
    Contract binding a pending proposal awaiting conversational confirmation
    to its exact identifiers and policy revision (Phase 6A.1).
    """
    model_config = ConfigDict(extra="forbid")
    proposal_id: uuid.UUID
    workflow_id: uuid.UUID
    workflow_revision: int
    policy_revision: int
    operation: str


# ---------------------------------------------------------------------------
# Finalized Conversational Turn Contracts (Phase 6A.2)
# ---------------------------------------------------------------------------


class ConversationTurnRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(..., min_length=1, max_length=2000)
    turn_id: str = Field(..., min_length=1, max_length=128)
    expected_revision: int = Field(..., ge=1)
    timezone: str | None = Field(default=None, min_length=1, max_length=100)

    @field_validator("text", "turn_id")
    @classmethod
    def validate_non_empty(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Field cannot be empty or whitespace.")
        return s


class ConversationTurnResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_kind: Literal[
        "applied",
        "awaiting_confirmation",
        "clarify",
        "query_result",
        "no_action",
        "rejected",
        "error",
    ]
    conversation_id: uuid.UUID
    turn_id: str
    revision: int
    ask_before_saving: bool
    display_text: str
    speakable_text: str
    workflow_id: uuid.UUID | None = None
    workflow_revision: int | None = None
    proposal_id: uuid.UUID | None = None
    clarification_id: uuid.UUID | None = None
    applied_activity_id: uuid.UUID | None = None
    apply_result: ProposalApplyResponse | None = None
    interpretation_result: AssistantInterpretationResponse | None = None
    error_code: str | None = None


# ---------------------------------------------------------------------------
# Voice & Audio Transcription Contracts (Phase 4A.2)
# ---------------------------------------------------------------------------


class TranscriptionOutcomeEnum(str, Enum):
    SUCCESS = "success"
    NO_SPEECH = "no_speech"


class AudioSegmentDiagnostic(BaseModel):
    """Optional segment timing/diagnostic, only populated when actually supplied by provider."""
    model_config = ConfigDict(extra="forbid")
    start_second: float | None = None
    end_second: float | None = None
    text: str | None = None


class TranscriptResult(BaseModel):
    """
    Internal strict transcription result returned by the backend speech service.
    
    Distinguishes 'finalized recognized text' from 'user-reviewed transcript'.
    No text is automatically accepted, interpreted, or saved as conversation turns or activities.
    """
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(..., description="Correlating request identifier")
    text: str = Field(..., description="Finalized recognized text; stripped of whitespace")
    outcome: TranscriptionOutcomeEnum = Field(..., description="Explicit success or no_speech outcome")
    language: str = Field(default="en", description="Detected or configured audio language")
    audio_duration_seconds: float = Field(..., ge=0.0, description="Measured input audio duration in seconds")
    segments: list[AudioSegmentDiagnostic] | None = Field(
        default=None,
        description="Optional segment timings and diagnostics when provided by the speech provider",
    )


# ---------------------------------------------------------------------------
# Text-to-Speech (Kokoro) Contracts (Phase 5A.3)
# ---------------------------------------------------------------------------


class SpeechSynthesisRequestPayload(BaseModel):
    """
    Contract for caller-supplied text synthesis requests.
    Synthesizes caller-supplied text. Does not certify text as a factual assistant response.
    Does not write to database or approve domain mutations.
    """
    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., min_length=1, max_length=1000, description="Bounded text for synthesis")
    voice: str | None = Field(default=None, description="Optional allowlisted voice name")
    speed: float = Field(default=1.0, ge=0.8, le=1.2, description="Speech speed rate between 0.8 and 1.2")

    @field_validator("text")
    @classmethod
    def validate_text_not_empty(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Synthesis text cannot be empty or whitespace.")
        return s

    @field_validator("voice")
    @classmethod
    def validate_voice(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip().lower()
        if s != "af_heart":
            raise ValueError(f"Voice '{v}' is not supported. Supported voice: 'af_heart'")
        return s





