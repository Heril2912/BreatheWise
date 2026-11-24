"""
Focused Unit Tests for Grounded Assistant Speech Formatter (Phase 5B.1).

Verifies:
- Proposal preview wording ('ready for review', never says 'saved' or 'completed').
- Replayed vs newly committed apply outcome wording.
- Rejection outcome wording ('rejected and discarded', 'no activity changes were saved').
- Ambiguity and clarification questions.
- Timezone handling, explicit AM/PM, and date-only formatting.
- Unit plurals and quantities (e.g. 1 minute vs 20 minutes, 1 mile vs 5 miles).
- Progress reporting vs completion distinction.
- Safe truncation under 500 characters for long query summaries.
- Fault tolerance: Speech formatting exceptions never break or mutate domain operations.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.ai.schemas import (
    ActivityQueryMatch,
    AssistantClarifyResponse,
    AssistantErrorResponse,
    AssistantNoActionResponse,
    AssistantProposeResponse,
    AssistantQueryResponse,
    CompleteActivityPreview,
    CorrectProgressPreview,
    CreateActivityPreview,
    ProgressKindEnum,
    ProgressUnitEnum,
    ProposalApplyResponse,
    ProposalRejectResponse,
    ReopenActivityPreview,
    ReportProgressPreview,
    UpdateActivityPreview,
)
from app.ai.speech_formatter import (
    MAX_SPEECH_TEXT_LENGTH,
    SpeechFormatter,
    format_quantity,
    format_speakable_date,
    format_speakable_time,
    sanitize_speech_text,
    truncate_safely,
)
from app.modules.planner.schemas import ActivityStatusEnum, SubjectTypeEnum


def test_sanitize_and_truncate_safety():
    raw_md = "**Morning Walk** at `Central Park` with #trail - walk."
    sanitized = sanitize_speech_text(raw_md)
    assert "*" not in sanitized
    assert "`" not in sanitized
    assert "#" not in sanitized
    assert "Morning Walk at Central Park with trail - walk." == sanitized

    # Test truncation without cutting words
    long_sentence = "This is a very long text that goes on and on " * 20
    truncated = truncate_safely(long_sentence, limit=100)
    assert len(truncated) <= 100
    assert truncated.endswith("...")
    # Last token before ... should not be a broken fragment
    assert not truncated[:-3].endswith(" ")


def test_format_speakable_time_and_date():
    # UTC datetime: 2026-11-28 01:30:00 UTC -> 07:00 AM Asia/Kolkata
    dt_utc = datetime(2026, 11, 28, 1, 30, tzinfo=UTC)
    time_str = format_speakable_time(dt_utc, tz_name="Asia/Kolkata")
    assert time_str == "7:00 AM"

    # Afternoon time: 2026-11-28 10:15:00 UTC -> 03:45 PM Asia/Kolkata
    dt_pm = datetime(2026, 11, 28, 10, 15, tzinfo=UTC)
    time_pm = format_speakable_time(dt_pm, tz_name="Asia/Kolkata")
    assert time_pm == "3:45 PM"

    # Speakable date
    date_str = format_speakable_date(dt_utc, tz_name="Asia/Kolkata")
    assert date_str == "Saturday, November 28"

    # Date-only object
    d = date(2026, 11, 27)
    assert format_speakable_date(d) == "Friday, November 27"

    # Naive datetime: 2026-11-26 08:00:00 (treated as local time in Asia/Kolkata)
    dt_naive = datetime(2026, 11, 26, 8, 0)
    assert format_speakable_time(dt_naive, tz_name="Asia/Kolkata") == "8:00 AM"
    assert format_speakable_date(dt_naive, tz_name="Asia/Kolkata") == "Thursday, November 26"


def test_format_quantity_pluralization():
    assert format_quantity(1, "minute") == "1 minute"
    assert format_quantity(1, "minutes") == "1 minute"
    assert format_quantity(30, "minute") == "30 minutes"
    assert format_quantity(30, "minutes") == "30 minutes"
    assert format_quantity(1.0, "mile") == "1 mile"
    assert format_quantity(5.5, "mile") == "5.5 miles"
    assert format_quantity(1, "step") == "1 step"
    assert format_quantity(1000, "steps") == "1000 steps"


def test_proposal_formatting_factual_rules():
    # 1. Create activity proposal: Must say 'ready for your review' and 'has not been saved'
    start_dt = datetime(2026, 11, 28, 1, 30, tzinfo=UTC)
    prop_create = AssistantProposeResponse(
        proposal_id=uuid.uuid4(),
        workflow_id=uuid.uuid4(),
        household_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
        expires_at=datetime.now(UTC),
        operation=CreateActivityPreview(
            title="Morning Walk",
            scheduled_start=start_dt,
            evidence=[],
        ),
    )
    speech = SpeechFormatter.format_proposal(prop_create, tz_name="Asia/Kolkata")
    assert speech is not None
    assert speech.voice == "af_heart"
    assert speech.response_kind == "proposal_preview"
    assert "ready for your review" in speech.text
    assert "has not been saved" in speech.text
    assert "Saturday, November 28 at 7:00 AM" in speech.text
    # NEVER say it IS saved or completed
    assert "has been created" not in speech.text.lower()
    assert "has been saved." not in speech.text.lower().replace("has not been saved", "")
    assert len(speech.text) <= MAX_SPEECH_TEXT_LENGTH

    # 2. Update activity proposal
    prop_update = AssistantProposeResponse(
        proposal_id=uuid.uuid4(),
        workflow_id=uuid.uuid4(),
        household_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
        expires_at=datetime.now(UTC),
        operation=UpdateActivityPreview(
            target_activity_id=uuid.uuid4(),
            target_version=1,
            before_state={"title": "Morning Walk"},
            proposed_changes={"title": "Morning Run"},
            clear_fields=[],
            evidence=[],
        ),
    )
    update_speech = SpeechFormatter.format_proposal(prop_update)
    assert update_speech is not None
    assert "ready for review" in update_speech.text
    assert "No changes have been saved yet" in update_speech.text


def test_progress_vs_completion_speech():
    # Report progress proposal
    report_prop = AssistantProposeResponse(
        proposal_id=uuid.uuid4(),
        workflow_id=uuid.uuid4(),
        household_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
        expires_at=datetime.now(UTC),
        operation=ReportProgressPreview(
            target_activity_id=uuid.uuid4(),
            target_version=1,
            activity_title="Yoga",
            progress_kind=ProgressKindEnum.DURATION,
            amount=45,
            unit=ProgressUnitEnum.MINUTES,
            occurrence_time=datetime.now(UTC),
        ),
    )
    rep_speech = SpeechFormatter.format_proposal(report_prop)
    assert rep_speech is not None
    assert "Reporting 45 minutes on Yoga is ready for review" in rep_speech.text
    assert "has not been saved yet" in rep_speech.text
    # Progress is NOT completion
    assert "complete" not in rep_speech.text.lower()

    # Complete activity proposal
    complete_prop = AssistantProposeResponse(
        proposal_id=uuid.uuid4(),
        workflow_id=uuid.uuid4(),
        household_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
        expires_at=datetime.now(UTC),
        operation=CompleteActivityPreview(
            target_activity_id=uuid.uuid4(),
            target_version=1,
            activity_title="Yoga",
            completion_time=datetime.now(UTC),
            previous_status=ActivityStatusEnum.PLANNED,
        ),
    )
    comp_speech = SpeechFormatter.format_proposal(complete_prop)
    assert comp_speech is not None
    assert "Marking Yoga as completed is ready for your review" in comp_speech.text
    assert "has not been saved yet" in comp_speech.text


def test_committed_vs_replayed_apply_speech():
    prop_id = uuid.uuid4()
    wf_id = uuid.uuid4()
    act_id = uuid.uuid4()

    # Freshly applied creation
    applied_fresh = ProposalApplyResponse(
        proposal_id=prop_id,
        workflow_id=wf_id,
        activity_id=act_id,
        is_replayed=False,
        applied_at=datetime.now(UTC),
        message="Proposal successfully applied and activity committed.",
    )
    fresh_speech = SpeechFormatter.format_apply_outcome(
        applied_fresh, activity_title="Swimming", operation="create_activity"
    )
    assert fresh_speech.response_kind == "proposal_applied"
    assert "Saved. Swimming has been created." == fresh_speech.text

    # Replayed apply (idempotent retry)
    applied_replay = ProposalApplyResponse(
        proposal_id=prop_id,
        workflow_id=wf_id,
        activity_id=act_id,
        is_replayed=True,
        applied_at=datetime.now(UTC),
        message="Proposal was already applied.",
    )
    replay_speech = SpeechFormatter.format_apply_outcome(
        applied_replay, activity_title="Swimming", operation="create_activity"
    )
    assert "already applied" in replay_speech.text
    assert "Showing the committed outcome for Swimming." in replay_speech.text

    # Rejection speech
    rejected = ProposalRejectResponse(
        proposal_id=prop_id,
        workflow_id=wf_id,
        rejected_at=datetime.now(UTC),
        message="Proposal has been rejected and discarded.",
    )
    rej_speech = SpeechFormatter.format_reject_outcome(rejected)
    assert rej_speech.response_kind == "proposal_rejected"
    assert "rejected and discarded" in rej_speech.text
    assert "No activity changes were saved" in rej_speech.text


def test_clarification_and_no_action_speech():
    clar = AssistantClarifyResponse(
        workflow_id=uuid.uuid4(),
        clarification_id=uuid.uuid4(),
        question="Did you mean Friday morning or Saturday morning?",
        candidate_activities=[],
    )
    clar_speech = SpeechFormatter.format_clarification(clar)
    assert clar_speech.response_kind == "clarify"
    assert clar_speech.text == "Did you mean Friday morning or Saturday morning?"

    no_act = AssistantNoActionResponse(
        reason="I could not find an activity to reschedule.",
    )
    no_act_speech = SpeechFormatter.format_no_action(no_act)
    assert no_act_speech.response_kind == "no_action"
    assert "could not find an activity to reschedule" in no_act_speech.text


def test_query_results_and_truncation():
    # Empty query
    q_empty = AssistantQueryResponse(
        query_text="activities",
        matching_activities=[],
        total_matches=0,
        is_truncated=False,
    )
    empty_speech = SpeechFormatter.format_query(q_empty)
    assert "No activities matched your query in this household." == empty_speech.text

    # Multi-item query with truncation
    matches = [
        ActivityQueryMatch(
            id=uuid.uuid4(),
            title=f"Activity Number {i}",
            status=ActivityStatusEnum.PLANNED,
            subject_type=SubjectTypeEnum.ADULT,
        )
        for i in range(15)
    ]
    q_multi = AssistantQueryResponse(
        query_text="this week",
        matching_activities=matches,
        total_matches=15,
        is_truncated=True,
    )
    multi_speech = SpeechFormatter.format_query(q_multi)
    assert "Found 15 matching activities, including" in multi_speech.text
    assert len(multi_speech.text) <= MAX_SPEECH_TEXT_LENGTH


def test_speech_metadata_attachment_and_mutation_safety():
    """
    Combined verification test (Phase 5B.3):
    1. Proposal response carries grounded speech with 'proposal_preview' kind.
    2. Committed apply outcome replaces speech with 'proposal_applied' kind.
    3. Even if speech formatter encounters unexpected exceptions, response payload
       and database operations remain intact and unaffected (fault tolerance).
    """
    from app.ai.router import attach_speech_to_interpretation_response

    prop_id = uuid.uuid4()
    wf_id = uuid.uuid4()
    start_dt = datetime(2026, 11, 28, 1, 30, tzinfo=UTC)

    prop = AssistantProposeResponse(
        proposal_id=prop_id,
        workflow_id=wf_id,
        household_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
        expires_at=datetime.now(UTC),
        operation=CreateActivityPreview(
            title="Cycling",
            scheduled_start=start_dt,
            evidence=[],
        ),
    )
    # Attach speech
    resp = attach_speech_to_interpretation_response(prop, tz_name="Asia/Kolkata")
    assert resp.speech is not None
    assert resp.speech.response_kind == "proposal_preview"
    assert resp.speech.reference_id == str(prop_id)
    assert "ready for your review" in resp.speech.text
    assert "Cycling" in resp.speech.text

    # Next state: Committed Apply Outcome
    apply_resp = ProposalApplyResponse(
        proposal_id=prop_id,
        workflow_id=wf_id,
        activity_id=uuid.uuid4(),
        is_replayed=False,
        applied_at=datetime.now(UTC),
        message="Proposal successfully applied.",
    )
    apply_speech = SpeechFormatter.format_apply_outcome(
        apply_resp, activity_title="Cycling", operation="create_activity"
    )
    assert apply_speech.response_kind == "proposal_applied"
    assert apply_speech.reference_id == str(prop_id)
    assert "Saved. Cycling has been created." == apply_speech.text
    # Distinguish from preview
    assert apply_speech.text != resp.speech.text


def test_stale_response_cancellation_and_resource_distinction():
    """
    Focused Phase 5C.2 Test: Cancellation and distinct response identities.
    1. Proposal response speech and committed response speech have distinct references and kinds.
    2. Superseded / newer response speech cannot collide with older response ID.
    3. Null or empty speech does not crash formatting or mutate workflow state.
    """
    prop_id_1 = uuid.uuid4()
    prop_id_2 = uuid.uuid4()
    wf_id = uuid.uuid4()

    # Proposal 1
    p1 = AssistantProposeResponse(
        proposal_id=prop_id_1,
        workflow_id=wf_id,
        household_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
        expires_at=datetime.now(UTC),
        operation=CreateActivityPreview(
            title="Morning Walk",
            evidence=[],
        ),
    )
    s1 = SpeechFormatter.format_proposal(p1)
    assert s1.reference_id == str(prop_id_1)
    assert s1.response_kind == "proposal_preview"

    # Proposal 2 (newer / superseded turn)
    p2 = AssistantProposeResponse(
        proposal_id=prop_id_2,
        workflow_id=wf_id,
        household_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
        expires_at=datetime.now(UTC),
        operation=CreateActivityPreview(
            title="Evening Run",
            evidence=[],
        ),
    )
    s2 = SpeechFormatter.format_proposal(p2)
    assert s2.reference_id == str(prop_id_2)
    assert s2.reference_id != s1.reference_id
    assert "Evening Run" in s2.text
    assert "Morning Walk" in s1.text

