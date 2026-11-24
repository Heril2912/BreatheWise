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
    SubjectTypeEnum,
    SupportedOperationEnum,
)

INTERPRETATION_SCHEMA_VERSION = "2026-11-24.v1"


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
    operation: Literal[SupportedOperationEnum.CREATE_ACTIVITY] = (
        SupportedOperationEnum.CREATE_ACTIVITY
    )
    title: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=200)
    subject_type: SubjectTypeEnum = SubjectTypeEnum.ADULT
    subject_child_id: uuid.UUID | None = None
    scheduled_date: date | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    raw_time_expression: str | None = Field(default=None, max_length=200)
    evidence: list[InterpretationEvidence] = Field(default_factory=list, max_length=10)

    @field_validator("title")
    @classmethod
    def validate_title_stripped(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Activity title cannot be empty or whitespace.")
        return s

    @model_validator(mode="after")
    def validate_schedule_consistency(self) -> RawProposedCreateActivity:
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
    operation: Literal[SupportedOperationEnum.UPDATE_ACTIVITY] = (
        SupportedOperationEnum.UPDATE_ACTIVITY
    )
    target_activity_id: uuid.UUID
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=200)
    status: ActivityStatusEnum | None = None
    scheduled_date: date | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    raw_time_expression: str | None = Field(default=None, max_length=200)
    clear_fields: list[str] = Field(default_factory=list, max_length=6)
    evidence: list[InterpretationEvidence] = Field(default_factory=list, max_length=10)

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
    operation: Literal[SupportedOperationEnum.QUERY_ACTIVITIES] = (
        SupportedOperationEnum.QUERY_ACTIVITIES
    )
    query_text: str | None = Field(default=None, max_length=500)
    status: ActivityStatusEnum | None = None
    target_date: date | None = None
    evidence: list[InterpretationEvidence] = Field(default_factory=list, max_length=10)


RawProposedOperation = Annotated[
    RawProposedCreateActivity | RawProposedUpdateActivity | RawProposedQueryActivities,
    Field(discriminator="operation"),
]


# Discriminated interpretation outcomes
class RawProposeDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["propose"] = "propose"
    # Phase 2B.2 prefers exactly 1 operation per interpretation
    operations: list[RawProposedOperation] = Field(..., min_length=1, max_length=1)


class RawClarifyDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["clarify"] = "clarify"
    question: str = Field(..., min_length=1, max_length=500)
    candidate_activity_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)


class RawQueryDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["query"] = "query"
    query_operation: RawProposedQueryActivities


class RawNoActionDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["no_action"] = "no_action"
    reason: str = Field(..., min_length=1, max_length=500)


RawInterpretationPayload = Annotated[
    RawProposeDecision | RawClarifyDecision | RawQueryDecision | RawNoActionDecision,
    Field(discriminator="decision"),
]


# Service Input Context Envelope
class CandidateActivitySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID
    title: str = Field(..., max_length=200)
    status: ActivityStatusEnum
    scheduled_date: date | None = None
    scheduled_start: datetime | None = None
    subject_type: SubjectTypeEnum = SubjectTypeEnum.ADULT


class InterpretationContextEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_text: str = Field(..., min_length=1, max_length=2000)
    timezone: str = Field(default="UTC", max_length=100)
    request_timestamp: datetime = Field(...)
    candidates: list[CandidateActivitySummary] = Field(default_factory=list, max_length=10)
    pending_context: str | None = Field(default=None, max_length=500)

    @field_validator("user_text")
    @classmethod
    def validate_non_empty_text(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("user_text cannot be empty or whitespace.")
        return s


class InterpretationDiagnostics(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt_version: str
    schema_version: str
    model: str
    duration_ms: float
    finish_reason: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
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
    scheduled_date: date | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    raw_time_expression: str | None = None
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
    raw_time_expression: str | None = None
    evidence: list[InterpretationEvidence] = Field(default_factory=list)


ValidatedPreviewOperation = Annotated[
    CreateActivityPreview | UpdateActivityPreview,
    Field(discriminator="operation"),
]


class AssistantProposeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_kind: Literal["proposal_preview"] = "proposal_preview"
    preview_id: uuid.UUID = Field(
        description="Non-executable preview identifier. Does not persist or reserve changes."
    )
    household_id: uuid.UUID
    actor_user_id: uuid.UUID
    status: Literal["preview_not_applied"] = "preview_not_applied"
    review_required: Literal[True] = True
    operation: ValidatedPreviewOperation
    notice: str = Field(
        default="This is an unpersisted preview. No activity changes have been saved."
    )


class AssistantClarifyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_kind: Literal["clarify"] = "clarify"
    question: str
    candidate_activities: list[CandidateActivitySummary] = Field(default_factory=list)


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
    notice: str | None = None


class AssistantNoActionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_kind: Literal["no_action"] = "no_action"
    reason: str
    preserved_intent: str | None = None


class AssistantErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_kind: Literal["error"] = "error"
    error_code: str
    message: str


AssistantInterpretationResponse = Annotated[
    AssistantProposeResponse
    | AssistantClarifyResponse
    | AssistantQueryResponse
    | AssistantNoActionResponse
    | AssistantErrorResponse,
    Field(discriminator="result_kind"),
]


class InterpretationRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(..., min_length=1, max_length=2000)
    timezone: str = Field(default="UTC", max_length=100)

