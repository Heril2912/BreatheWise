"""
Phase 3A.1 Contract & Domain Semantics Tests.

Covers:
1. Operation-specific separation:
   - Create forbids target_activity_id (rejects uuid, "none", "null").
   - Update strictly requires target_activity_id from candidates (rejects missing or "none").
2. Hybrid response contract:
   - Structured output plus compact conversational message (assistant_message).
3. Schedule type semantics:
   - ScheduleTypeEnum (unscheduled, date_only, exact_time).
   - Date-only and exact-time fields are mutually exclusive.
   - Duration minutes consistency with scheduled_start and scheduled_end.
4. Removal of misleading generic defaults:
   - Rejection of "Activity", "Unscheduled", "New Activity", "none" as titles.
5. Unresolved constraints:
   - Constraints like recurring or conditional criteria are captured explicitly.
6. User-friendly clarification questions:
   - Clarification cannot ask users for internal UUIDs or technical IDs.
7. Rich interpretation context envelope:
   - Partial draft, pending question, recent turns serialization.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
import pytest
from pydantic import ValidationError

from app.ai.schemas import (
    InterpretationContextEnvelope,
    PartialDraftActivity,
    ConversationTurnSummary,
    RawClarifyDecision,
    RawNoActionDecision,
    RawProposeDecision,
    RawProposedCreateActivity,
    RawProposedUpdateActivity,
    RawQueryDecision,
    ScheduleTypeEnum,
    SupportedOperationEnum,
    UnresolvedConstraint,
    AssistantProposeResponse,
    AssistantClarifyResponse,
    CreateActivityPreview,
    UpdateActivityPreview,
    InterpretationEvidence,
)
from app.ai.service import InterpretationService


def test_create_activity_forbids_target_activity_id():
    # Valid create without target_activity_id
    valid_op = RawProposedCreateActivity(
        operation="create_activity",
        title="Walk Dog",
        schedule_type=ScheduleTypeEnum.UNSCHEDULED,
        evidence=[InterpretationEvidence(quote="Walk Dog")],
    )
    assert valid_op.title == "Walk Dog"

    # Creating with target_activity_id via service _parse_payload fails
    service = InterpretationService(adapter=None)  # adapter not used for parsing
    data_with_id = {
        "decision": "propose",
        "operations": [
            {
                "operation": "create_activity",
                "target_activity_id": str(uuid.uuid4()),
                "title": "Walk Dog",
            }
        ],
    }
    result, err = service._parse_payload(data_with_id)
    assert result is None
    assert "cannot include a 'target_activity_id'" in err


def test_create_activity_rejects_generic_fallback_titles():
    # Empty title
    with pytest.raises(ValidationError):
        RawProposedCreateActivity(
            operation="create_activity",
            title="",
            evidence=[InterpretationEvidence(quote="test")],
        )

    # Generic titles like "Activity", "Unscheduled", "None"
    for generic in ["Activity", "activity", "Unscheduled", "New Activity", "none"]:
        with pytest.raises(ValidationError) as exc:
            RawProposedCreateActivity(
                operation="create_activity",
                title=generic,
                evidence=[InterpretationEvidence(quote="test")],
            )
        assert "A meaningful, specific activity title is required" in str(exc.value)

    # Whitespace only
    with pytest.raises(ValidationError) as exc:
        RawProposedCreateActivity(
            operation="create_activity",
            title="   ",
            evidence=[InterpretationEvidence(quote="test")],
        )
    assert "Activity title cannot be empty or whitespace" in str(exc.value)


def test_update_activity_requires_target_activity_id():
    service = InterpretationService(adapter=None)

    # Missing target_activity_id
    data_missing_id = {
        "decision": "propose",
        "operations": [
            {
                "operation": "update_activity",
                "title": "New Title",
            }
        ],
    }
    result, err = service._parse_payload(data_missing_id)
    assert result is None
    assert "requires a valid 'target_activity_id'" in err

    # Placeholder "none" as target_activity_id
    data_none_id = {
        "decision": "propose",
        "operations": [
            {
                "operation": "update_activity",
                "target_activity_id": "none",
                "title": "New Title",
            }
        ],
    }
    result, err = service._parse_payload(data_none_id)
    assert result is None
    assert "requires a valid 'target_activity_id'" in err


def test_schedule_type_semantics_and_mutual_exclusion():
    # Date only cannot have scheduled_start
    with pytest.raises(ValidationError) as exc:
        RawProposedCreateActivity(
            operation="create_activity",
            title="Dentist Visit",
            schedule_type=ScheduleTypeEnum.DATE_ONLY,
            scheduled_date=date(2026, 11, 25),
            scheduled_start=datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc),
            evidence=[InterpretationEvidence(quote="Dentist Visit")],
        )
    assert "Cannot specify both scheduled_date and scheduled_start/end" in str(exc.value)

    # Exact time cannot have scheduled_date set separately
    with pytest.raises(ValidationError) as exc:
        RawProposedCreateActivity(
            operation="create_activity",
            title="Dentist Visit",
            schedule_type=ScheduleTypeEnum.EXACT_TIME,
            scheduled_date=date(2026, 11, 25),
            scheduled_start=datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc),
            evidence=[InterpretationEvidence(quote="Dentist Visit")],
        )
    assert "Cannot specify both scheduled_date and scheduled_start/end" in str(exc.value)

    # Duration minutes must match difference between scheduled_start and scheduled_end
    with pytest.raises(ValidationError) as exc:
        RawProposedCreateActivity(
            operation="create_activity",
            title="Running Session",
            schedule_type=ScheduleTypeEnum.EXACT_TIME,
            scheduled_start=datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc),
            scheduled_end=datetime(2026, 11, 25, 11, 0, tzinfo=timezone.utc),
            duration_minutes=45,  # 60 != 45
            evidence=[InterpretationEvidence(quote="Running Session")],
        )
    assert "conflicts with start/end duration" in str(exc.value)

    # Valid duration calculation
    valid_exact = RawProposedCreateActivity(
        operation="create_activity",
        title="Running Session",
        schedule_type=ScheduleTypeEnum.EXACT_TIME,
        scheduled_start=datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc),
        scheduled_end=datetime(2026, 11, 25, 11, 0, tzinfo=timezone.utc),
        duration_minutes=60,
        evidence=[InterpretationEvidence(quote="Running Session")],
    )
    assert valid_exact.duration_minutes == 60


def test_unresolved_constraints_capture():
    op = RawProposedCreateActivity(
        operation="create_activity",
        title="Jogging",
        schedule_type=ScheduleTypeEnum.DATE_ONLY,
        scheduled_date=date(2026, 11, 25),
        unresolved_constraints=[
            UnresolvedConstraint(
                constraint_type="recurrence",
                raw_expression="every Tuesday",
                reason="Recurring activities are not supported in this version",
            )
        ],
        evidence=[InterpretationEvidence(quote="every Tuesday")],
    )
    assert len(op.unresolved_constraints) == 1
    assert op.unresolved_constraints[0].constraint_type == "recurrence"


def test_clarification_question_forbids_asking_internal_ids():
    # Clarification asking for UUID should be rejected by validator
    with pytest.raises(ValidationError) as exc:
        RawClarifyDecision(
            decision="clarify",
            question="Please provide the target UUID for this activity.",
            candidate_activity_ids=[uuid.uuid4()],
        )
    assert "must not ask users for internal IDs" in str(exc.value)

    # User-friendly question is allowed
    valid_clarify = RawClarifyDecision(
        decision="clarify",
        assistant_message="Which activity did you want to change?",
        question="Did you mean your morning jog or evening walk?",
        candidate_activity_ids=[uuid.uuid4()],
    )
    assert valid_clarify.assistant_message == "Which activity did you want to change?"


def test_hybrid_response_contracts():
    now = datetime.now(timezone.utc)
    # Propose with assistant_message
    propose_resp = AssistantProposeResponse(
        assistant_message="I've prepared a proposal to add your morning jog tomorrow.",
        proposal_id=uuid.uuid4(),
        household_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
        expires_at=now + timedelta(minutes=15),
        operation=CreateActivityPreview(
            title="Morning Jog",
            schedule_type=ScheduleTypeEnum.DATE_ONLY,
            scheduled_date=date(2026, 11, 25),
            evidence=[InterpretationEvidence(quote="Morning Jog")],
        ),
    )
    assert propose_resp.assistant_message is not None
    assert "morning jog" in propose_resp.assistant_message.lower()

    # Clarify with assistant_message
    clarify_resp = AssistantClarifyResponse(
        assistant_message="I found two matching activities. Which one did you mean?",
        question="Which activity would you like to update?",
        candidate_activities=[],
    )
    assert clarify_resp.assistant_message is not None


def test_interpretation_context_envelope_rich_state():
    now = datetime.now(timezone.utc)
    turn = ConversationTurnSummary(
        turn_id="turn-1",
        role="user",
        text="Plan a run tomorrow morning",
    )
    draft = PartialDraftActivity(
        operation=SupportedOperationEnum.CREATE_ACTIVITY,
        title="Run",
        scheduled_date=date(2026, 11, 25),
        schedule_type=ScheduleTypeEnum.DATE_ONLY,
    )
    envelope = InterpretationContextEnvelope(
        user_text="Plan a run tomorrow morning at 7am",
        timezone="Asia/Kolkata",
        request_timestamp=now,
        original_request_text="Plan a run tomorrow morning",
        accumulated_draft=draft,
        pending_question="What time would you prefer?",
        unresolved_fields=["scheduled_start"],
        previous_assistant_message="What time would you like to go for your run?",
        recent_turns=[turn],
    )
    assert envelope.original_request_text == "Plan a run tomorrow morning"
    assert envelope.accumulated_draft.title == "Run"
    assert envelope.accumulated_draft.schedule_type == ScheduleTypeEnum.DATE_ONLY
    assert len(envelope.recent_turns) == 1
    assert envelope.unresolved_fields == ["scheduled_start"]
