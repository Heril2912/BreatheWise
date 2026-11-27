"""
Focused regression tests for:
1. Greeting / invalid query-fallback rejection & provider schema alignment.
2. Frozen Nov 27 Asia/Kolkata relative-date grounding ("tomorrow" -> Nov 28).
3. Create vs update intent guards (no silent overwrite on "add", no silent create on "move").
4. Adversarial ambiguous target selection, bound clarification follow-up, privacy/lifecycle scoping,
   cross-day time collisions, and non-UUID target rejection.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.ai.models import AssistantClarificationState, AssistantWorkflowState
from app.ai.prompt import LMSTUDIO_RESPONSE_SCHEMA, build_interpretation_prompt
from app.ai.proposal_validator import ProposalValidationService
from app.ai.schemas import (
    ActivityStatusEnum,
    AssistantClarifyResponse,
    AssistantNoActionResponse,
    CandidateActivitySummary,
    InterpretationContextEnvelope,
    ProposalPreviewResult,
    RawNoActionDecision,
    RawProposeDecision,
    RawProposedCreateActivity,
    RawProposedUpdateActivity,
    ScheduleTypeEnum,
)
from app.ai.service import InterpretationService, _apply_authoritative_relative_date
from app.ai.workflow_service import WorkflowService
from app.modules.households.models import Household, Membership, PrivacyPreference
from app.modules.identity.models import User
from app.modules.planner.models import Activity, ActivityStatus, SubjectType


def _seed_household_with_two_members(db: Session):
    owner_email = f"owner_{uuid.uuid4().hex[:8]}@example.com"
    other_email = f"other_{uuid.uuid4().hex[:8]}@example.com"
    owner = User(
        email=owner_email,
        normalized_email=owner_email.lower(),
        password_hash="x",
        display_name="Owner",
    )
    other = User(
        email=other_email,
        normalized_email=other_email.lower(),
        password_hash="x",
        display_name="Other",
    )
    db.add_all([owner, other])
    db.flush()

    hh = Household(name="TestHH", timezone="Asia/Kolkata")
    db.add(hh)
    db.flush()

    db.add_all(
        [
            Membership(
                household_id=hh.id,
                user_id=owner.id,
                role="administrator",
                status="active",
            ),
            Membership(
                household_id=hh.id,
                user_id=other.id,
                role="member",
                status="active",
            ),
            PrivacyPreference(
                household_id=hh.id,
                user_id=other.id,
                detail_visibility="private",
            ),
        ]
    )
    db.flush()
    return hh, owner, other


def test_provider_schema_limits_match_internal_contracts():
    schema = LMSTUDIO_RESPONSE_SCHEMA["schema"]
    op_props = schema["properties"]["operations"]["items"]["properties"]
    q_props = schema["properties"]["query_operation"]["properties"]
    assert op_props["query_text"]["maxLength"] == 200
    assert q_props["query_text"]["maxLength"] == 200
    assert op_props["title"]["maxLength"] == 200
    assert op_props["description"]["maxLength"] == 2000
    assert schema["properties"]["operations"]["maxItems"] == 1


def test_query_without_payload_does_not_fabricate_search_from_reason():
    svc = InterpretationService.__new__(InterpretationService)
    raw = {
        "decision": "query",
        "assistant_message": "Hello! How can I help?",
        "reason": "The user's message is a greeting and not an activity command.",
        "query_operation": None,
        "operations": [],
    }
    parsed, err = svc._parse_payload(raw)
    assert parsed is None
    assert err is not None
    assert "query_operation" in err


def test_no_action_greeting_returns_no_action_without_mutation(db_session: Session):
    hh, owner, _ = _seed_household_with_two_members(db_session)
    raw = RawNoActionDecision(
        decision="no_action",
        reason="Conversational greeting",
        assistant_message="Hello! How can I help with your schedule today?",
    )
    res = ProposalValidationService.validate_and_build_preview(
        db=db_session,
        household_id=hh.id,
        actor=owner,
        outcome=raw,
        candidate_versions={},
        request_date=datetime(2026, 11, 27, tzinfo=UTC).date(),
        user_text="hello, how are you?",
        timezone="Asia/Kolkata",
    )
    assert isinstance(res, AssistantNoActionResponse)
    assert "Hello!" in res.assistant_message


def test_non_uuid_target_id_rejected_never_guesses():
    svc = InterpretationService.__new__(InterpretationService)
    for op_name in ("cancel_activity", "update_activity", "complete_activity", "report_progress"):
        raw = {
            "decision": "propose",
            "operations": [
                {
                    "operation": op_name,
                    "target_activity_id": "YogaDup",
                    "amount": 10 if op_name == "report_progress" else None,
                    "unit": "minutes" if op_name == "report_progress" else None,
                    "evidence": [{"quote": "YogaDup"}],
                }
            ],
        }
        parsed, err = svc._parse_payload(raw)
        assert parsed is None
        assert err is not None and "non-UUID" in err


def test_frozen_nov27_ist_relative_date_grounding_and_explicit_date_preservation():
    # Frozen Nov 27, 2026 17:06 IST (11:36 UTC)
    frozen_utc = datetime(2026, 11, 27, 11, 36, 0, tzinfo=UTC)
    cand_id = uuid.uuid4()
    ctx = InterpretationContextEnvelope(
        user_text="add YogaDup tomorrow at 9 am",
        timezone="Asia/Kolkata",
        request_timestamp=frozen_utc,
        candidates=[
            CandidateActivitySummary(
                id=cand_id,
                version=1,
                title="YogaDup",
                status=ActivityStatusEnum.PLANNED,
                schedule_type=ScheduleTypeEnum.EXACT_TIME,
                scheduled_start=datetime(2026, 11, 28, 3, 30, tzinfo=UTC),
            )
        ],
    )
    messages = build_interpretation_prompt(ctx)
    assert "CURRENT LOCAL DATE (today): 2026-11-27" in messages[1]["content"]
    assert "TOMORROW LOCAL DATE (tomorrow): 2026-11-28" in messages[1]["content"]

    # Model hallucinates Nov 29 because of Nov 28 candidate -> backend grounds "tomorrow" to Nov 28
    payload = RawProposeDecision(
        decision="propose",
        operations=[
            RawProposedCreateActivity(
                title="YogaDup",
                schedule_type=ScheduleTypeEnum.EXACT_TIME,
                scheduled_start=datetime(2026, 11, 29, 9, 0, 0),
                raw_time_expression="tomorrow at 9 am",
                evidence=[],
            )
        ],
    )
    _apply_authoritative_relative_date(payload, ctx.user_text, frozen_utc, "Asia/Kolkata")
    assert payload.operations[0].scheduled_start == datetime(2026, 11, 28, 9, 0, 0)

    # Explicit calendar date Nov 29 must NOT be overwritten
    explicit_payload = RawProposeDecision(
        decision="propose",
        operations=[
            RawProposedCreateActivity(
                title="YogaDup",
                schedule_type=ScheduleTypeEnum.EXACT_TIME,
                scheduled_start=datetime(2026, 11, 29, 9, 0, 0),
                evidence=[],
            )
        ],
    )
    _apply_authoritative_relative_date(
        explicit_payload, "add YogaDup on Nov 29 at 9 am", frozen_utc, "Asia/Kolkata"
    )
    assert explicit_payload.operations[0].scheduled_start == datetime(2026, 11, 29, 9, 0, 0)


def test_create_update_intent_guards_prevent_silent_overwrite_and_silent_create(db_session: Session):
    hh, owner, _ = _seed_household_with_two_members(db_session)
    act = Activity(
        household_id=hh.id,
        creator_user_id=owner.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=owner.id,
        title="YogaDup",
        status=ActivityStatus.PLANNED.value,
        scheduled_start=datetime(2026, 11, 28, 3, 30, tzinfo=UTC),
        version=1,
    )
    db_session.add(act)
    db_session.flush()

    # Adversarial model turns "add YogaDup tomorrow at 5 pm" into update_activity -> blocked
    bad_update = RawProposeDecision(
        decision="propose",
        operations=[
            RawProposedUpdateActivity(
                target_activity_id=act.id,
                scheduled_start=datetime(2026, 11, 28, 17, 0, 0),
                evidence=[],
            )
        ],
    )
    res1 = ProposalValidationService.validate_and_build_preview(
        db=db_session,
        household_id=hh.id,
        actor=owner,
        outcome=bad_update,
        candidate_versions={act.id: 1},
        request_date=datetime(2026, 11, 27, tzinfo=UTC).date(),
        user_text="add YogaDup tomorrow at 5 pm",
        timezone="Asia/Kolkata",
    )
    assert isinstance(res1, AssistantClarifyResponse)
    assert [c.id for c in res1.candidate_activities] == [act.id]

    # Adversarial model turns "move YogaDup to 10 am" into create_activity -> blocked
    bad_create = RawProposeDecision(
        decision="propose",
        operations=[
            RawProposedCreateActivity(
                title="YogaDup",
                schedule_type=ScheduleTypeEnum.EXACT_TIME,
                scheduled_start=datetime(2026, 11, 28, 10, 0, 0),
                evidence=[],
            )
        ],
    )
    res2 = ProposalValidationService.validate_and_build_preview(
        db=db_session,
        household_id=hh.id,
        actor=owner,
        outcome=bad_create,
        candidate_versions={act.id: 1},
        request_date=datetime(2026, 11, 27, tzinfo=UTC).date(),
        user_text="move YogaDup to 10 am",
        timezone="Asia/Kolkata",
    )
    assert isinstance(res2, AssistantClarifyResponse)
    assert [c.id for c in res2.candidate_activities] == [act.id]


def test_ambiguous_target_adversarial_guard_privacy_lifecycle_and_followup(db_session: Session):
    hh, owner, other = _seed_household_with_two_members(db_session)
    act_9am = Activity(
        household_id=hh.id,
        creator_user_id=owner.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=owner.id,
        title="YogaDup",
        status=ActivityStatus.PLANNED.value,
        scheduled_start=datetime(2026, 11, 28, 3, 30, tzinfo=UTC),  # 09:00 IST
        version=1,
    )
    act_5pm = Activity(
        household_id=hh.id,
        creator_user_id=owner.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=owner.id,
        title="YogaDup",
        status=ActivityStatus.PLANNED.value,
        scheduled_start=datetime(2026, 11, 28, 11, 30, tzinfo=UTC),  # 17:00 IST
        version=1,
    )
    act_completed = Activity(
        household_id=hh.id,
        creator_user_id=owner.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=owner.id,
        title="Meditation",
        status=ActivityStatus.COMPLETED.value,
        scheduled_start=datetime(2026, 11, 27, 3, 30, tzinfo=UTC),
        version=1,
    )
    act_med_active = Activity(
        household_id=hh.id,
        creator_user_id=owner.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=owner.id,
        title="Meditation",
        status=ActivityStatus.PLANNED.value,
        scheduled_start=datetime(2026, 11, 28, 3, 30, tzinfo=UTC),
        version=1,
    )
    # Private activity of another member with same title must be invisible
    act_other_private = Activity(
        household_id=hh.id,
        creator_user_id=other.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=other.id,
        title="Meditation",
        status=ActivityStatus.PLANNED.value,
        scheduled_start=datetime(2026, 11, 28, 12, 30, tzinfo=UTC),
        version=1,
    )
    db_session.add_all([act_9am, act_5pm, act_completed, act_med_active, act_other_private])
    db_session.flush()

    versions = {act_9am.id: 1, act_5pm.id: 1, act_med_active.id: 1}

    # A. Adversarial model confidently picks act_9am for "cancel YogaDup" -> blocked & bound clarification persisted
    adv_cancel = RawProposeDecision(
        decision="propose",
        operations=[
            RawProposedUpdateActivity(
                target_activity_id=act_9am.id,
                status=ActivityStatusEnum.CANCELLED,
                evidence=[],
            )
        ],
    )
    clar = ProposalValidationService.validate_and_build_preview(
        db=db_session,
        household_id=hh.id,
        actor=owner,
        outcome=adv_cancel,
        candidate_versions=versions,
        request_date=datetime(2026, 11, 27, tzinfo=UTC).date(),
        user_text="cancel YogaDup",
        timezone="Asia/Kolkata",
        current_focus_id=act_9am.id,  # Focus cannot silence explicit ambiguous title
    )
    assert isinstance(clar, AssistantClarifyResponse)
    assert {c.id for c in clar.candidate_activities} == {act_9am.id, act_5pm.id}

    persisted_clar = WorkflowService.persist_clarification(
        db=db_session,
        household_id=hh.id,
        actor=owner,
        initial_text="cancel YogaDup",
        timezone="Asia/Kolkata",
        reference_timestamp=datetime(2026, 11, 27, 11, 36, tzinfo=UTC),
        question=clar.question,
        candidate_activities=clar.candidate_activities,
    )
    assert persisted_clar.clarification_id is not None

    # B. Bound follow-up "the 5 pm one" resolves to ONLY act_5pm
    adv_followup = RawProposeDecision(
        decision="propose",
        operations=[
            RawProposedUpdateActivity(
                target_activity_id=act_5pm.id,
                status=ActivityStatusEnum.CANCELLED,
                evidence=[],
            )
        ],
    )
    resolved = ProposalValidationService.validate_and_build_preview(
        db=db_session,
        household_id=hh.id,
        actor=owner,
        outcome=adv_followup,
        candidate_versions=versions,
        request_date=datetime(2026, 11, 27, tzinfo=UTC).date(),
        user_text="the 5 pm one",
        timezone="Asia/Kolkata",
        bound_candidate_ids={act_9am.id, act_5pm.id},
        is_clarification_reply=True,
    )
    assert isinstance(resolved, ProposalPreviewResult)
    assert resolved.operation.target_activity_id == act_5pm.id

    # C. Completed + other-member private "Meditation" must NOT cause ambiguity on "cancel Meditation"
    cancel_med = RawProposeDecision(
        decision="propose",
        operations=[
            RawProposedUpdateActivity(
                target_activity_id=act_med_active.id,
                status=ActivityStatusEnum.CANCELLED,
                evidence=[],
            )
        ],
    )
    med_res = ProposalValidationService.validate_and_build_preview(
        db=db_session,
        household_id=hh.id,
        actor=owner,
        outcome=cancel_med,
        candidate_versions=versions,
        request_date=datetime(2026, 11, 27, tzinfo=UTC).date(),
        user_text="cancel Meditation",
        timezone="Asia/Kolkata",
    )
    assert isinstance(med_res, ProposalPreviewResult)
    assert med_res.operation.target_activity_id == act_med_active.id

    # D. Legitimate pronoun follow-up "cancel it" with valid focus still resolves
    pronoun_res = ProposalValidationService.validate_and_build_preview(
        db=db_session,
        household_id=hh.id,
        actor=owner,
        outcome=adv_cancel,
        candidate_versions=versions,
        request_date=datetime(2026, 11, 27, tzinfo=UTC).date(),
        user_text="cancel it",
        timezone="Asia/Kolkata",
        current_focus_id=act_9am.id,
    )
    assert isinstance(pronoun_res, ProposalPreviewResult)
    assert pronoun_res.operation.target_activity_id == act_9am.id


def test_cross_day_same_time_requires_date_clarification(db_session: Session):
    hh, owner, _ = _seed_household_with_two_members(db_session)
    act_day1 = Activity(
        household_id=hh.id,
        creator_user_id=owner.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=owner.id,
        title="Pilates",
        status=ActivityStatus.PLANNED.value,
        scheduled_start=datetime(2026, 11, 28, 11, 30, tzinfo=UTC),  # Nov 28 17:00 IST
        version=1,
    )
    act_day2 = Activity(
        household_id=hh.id,
        creator_user_id=owner.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=owner.id,
        title="Pilates",
        status=ActivityStatus.PLANNED.value,
        scheduled_start=datetime(2026, 11, 29, 11, 30, tzinfo=UTC),  # Nov 29 17:00 IST
        version=1,
    )
    db_session.add_all([act_day1, act_day2])
    db_session.flush()

    adv = RawProposeDecision(
        decision="propose",
        operations=[
            RawProposedUpdateActivity(
                target_activity_id=act_day1.id,
                status=ActivityStatusEnum.CANCELLED,
                evidence=[],
            )
        ],
    )
    res = ProposalValidationService.validate_and_build_preview(
        db=db_session,
        household_id=hh.id,
        actor=owner,
        outcome=adv,
        candidate_versions={act_day1.id: 1, act_day2.id: 1},
        request_date=datetime(2026, 11, 27, tzinfo=UTC).date(),
        user_text="cancel the 5 pm Pilates",
        timezone="Asia/Kolkata",
    )
    assert isinstance(res, AssistantClarifyResponse)
    assert {c.id for c in res.candidate_activities} == {act_day1.id, act_day2.id}


def test_contaminated_cancellation_preserves_schedule_location_description_and_single_event(
    db_session: Session,
):
    from app.ai.schemas import CancelActivityPreview, RawProposedCancelActivity
    from app.modules.journeys.models import ActivityTravelConsent
    from app.modules.journeys.travel_consent import SharingConsentStatus
    from app.modules.planner.models import ActivityEvent
    from app.modules.planner.schemas import ActivityListQuery
    from app.modules.planner.service import ActivityService

    hh, owner, _ = _seed_household_with_two_members(db_session)
    orig_start = datetime(2026, 11, 28, 3, 30, tzinfo=UTC)
    orig_end = datetime(2026, 11, 28, 4, 30, tzinfo=UTC)
    act = Activity(
        household_id=hh.id,
        creator_user_id=owner.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=owner.id,
        title="YogaLive",
        location="Studio A",
        description="Morning vinyasa flow",
        status=ActivityStatus.PLANNED.value,
        scheduled_start=orig_start,
        scheduled_end=orig_end,
        version=1,
    )
    db_session.add(act)
    db_session.flush()

    consent = ActivityTravelConsent(
        activity_id=act.id,
        household_id=hh.id,
        consent_status=SharingConsentStatus.GRANTED.value,
        consent_actor_id=owner.id,
    )
    db_session.add(consent)
    db_session.flush()

    # Exact contaminated provider payload with clear_fields and completion_time
    contaminated_raw = {
        "decision": "propose",
        "operations": [
            {
                "operation": "cancel_activity",
                "target_activity_id": str(act.id),
                "clear_fields": ["scheduled_start", "scheduled_end", "location", "description"],
                "completion_time": "2026-11-28T03:30:00+00:00",
                "evidence": [{"quote": "cancel YogaLive"}],
            }
        ],
        "reason": "Cancelled YogaLive.",
    }
    svc = InterpretationService.__new__(InterpretationService)
    parsed, err = svc._parse_payload(contaminated_raw)
    assert err is None
    assert parsed is not None
    assert isinstance(parsed.operations[0], RawProposedCancelActivity)

    preview = ProposalValidationService.validate_and_build_preview(
        db=db_session,
        household_id=hh.id,
        actor=owner,
        outcome=parsed,
        candidate_versions={act.id: 1},
        request_date=datetime(2026, 11, 27, tzinfo=UTC).date(),
        user_text="cancel YogaLive",
        timezone="Asia/Kolkata",
    )
    assert isinstance(preview, ProposalPreviewResult)
    assert isinstance(preview.operation, CancelActivityPreview)

    persisted = WorkflowService.persist_proposal(
        db=db_session,
        household_id=hh.id,
        actor=owner,
        initial_text="cancel YogaLive",
        timezone="Asia/Kolkata",
        reference_timestamp=datetime(2026, 11, 27, 11, 36, tzinfo=UTC),
        operation=preview.operation,
    )
    apply1 = WorkflowService.apply_proposal(
        db=db_session,
        household_id=hh.id,
        proposal_id=persisted.proposal_id,
        actor=owner,
        expected_revision=persisted.workflow_revision,
    )
    # Retry same apply (idempotent replay)
    apply2 = WorkflowService.apply_proposal(
        db=db_session,
        household_id=hh.id,
        proposal_id=persisted.proposal_id,
        actor=owner,
        expected_revision=persisted.workflow_revision,
    )
    assert apply1.activity_id == act.id
    assert apply2.activity_id == act.id
    assert apply2.is_replayed is True

    db_session.expire_all()
    refreshed = db_session.get(Activity, act.id)
    assert refreshed is not None
    assert refreshed.id == act.id
    assert refreshed.status == ActivityStatus.CANCELLED.value
    assert refreshed.scheduled_start.replace(tzinfo=UTC) == orig_start
    assert refreshed.scheduled_end.replace(tzinfo=UTC) == orig_end
    assert refreshed.location == "Studio A"
    assert refreshed.description == "Morning vinyasa flow"
    assert refreshed.completed_at is None

    refreshed_consent = db_session.get(ActivityTravelConsent, consent.id)
    assert refreshed_consent is not None
    assert refreshed_consent.consent_status == SharingConsentStatus.REVOKED.value

    events = (
        db_session.query(ActivityEvent)
        .filter(ActivityEvent.activity_id == act.id)
        .all()
    )
    assert len(events) == 1
    assert events[0].event_type == "activity_updated"
    assert '"cancelled"' in events[0].payload
    assert "location" not in events[0].payload
    assert "scheduled_start" not in events[0].payload

    active_items, _ = ActivityService.list_activities(
        db_session, hh.id, owner.id, ActivityListQuery()
    )
    assert all(a.id != act.id for a in active_items)
    cancelled_items, _ = ActivityService.list_activities(
        db_session, hh.id, owner.id, ActivityListQuery(status=ActivityStatusEnum.CANCELLED)
    )
    assert any(
        a.id == act.id and a.location == "Studio A" and a.description == "Morning vinyasa flow"
        for a in cancelled_items
    )

    # Contradictory update_activity with status=cancelled + clear_fields must be rejected
    contradictory = {
        "decision": "propose",
        "operations": [
            {
                "operation": "update_activity",
                "target_activity_id": str(act.id),
                "status": "cancelled",
                "clear_fields": ["location"],
                "evidence": [{"quote": "cancel"}],
            }
        ],
    }
    bad_parsed, bad_err = svc._parse_payload(contradictory)
    assert bad_parsed is None and bad_err is not None


def test_wrong_destination_time_replay_blocked_and_clarified(db_session: Session):
    hh, owner, _ = _seed_household_with_two_members(db_session)
    act_9am = Activity(
        household_id=hh.id,
        creator_user_id=owner.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=owner.id,
        title="YogaLive_54ef5d",
        status=ActivityStatus.PLANNED.value,
        scheduled_start=datetime(2026, 11, 28, 3, 30, tzinfo=UTC),  # 09:00 IST
        version=1,
    )
    act_5pm = Activity(
        household_id=hh.id,
        creator_user_id=owner.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=owner.id,
        title="YogaLive_54ef5d",
        status=ActivityStatus.PLANNED.value,
        scheduled_start=datetime(2026, 11, 28, 11, 30, tzinfo=UTC),  # 17:00 IST
        version=1,
    )
    db_session.add_all([act_9am, act_5pm])
    db_session.flush()

    versions = {act_9am.id: 1, act_5pm.id: 1}

    # Replay exact wrong-destination-time model output (09:00 instead of requested 10:00)
    wrong_time_outcome = RawProposeDecision(
        decision="propose",
        operations=[
            RawProposedUpdateActivity(
                target_activity_id=act_9am.id,
                scheduled_start=datetime(2026, 11, 28, 9, 0, 0),
                evidence=[],
            )
        ],
    )
    for phrase in (
        "move the 9 am YogaLive_54ef5d to 10 am",
        "reschedule the 9 am YogaLive_54ef5d to 10:00 am",
    ):
        res = ProposalValidationService.validate_and_build_preview(
            db=db_session,
            household_id=hh.id,
            actor=owner,
            outcome=wrong_time_outcome,
            candidate_versions=versions,
            request_date=datetime(2026, 11, 27, tzinfo=UTC).date(),
            user_text=phrase,
            timezone="Asia/Kolkata",
        )
        assert isinstance(res, AssistantClarifyResponse), f"Expected clarify for {phrase!r}, got {res}"
        assert "10:00 AM" in res.question

    # Confirm records unchanged
    db_session.expire_all()
    assert db_session.get(Activity, act_9am.id).scheduled_start.replace(tzinfo=UTC) == datetime(2026, 11, 28, 3, 30, tzinfo=UTC)
    assert db_session.get(Activity, act_5pm.id).scheduled_start.replace(tzinfo=UTC) == datetime(2026, 11, 28, 11, 30, tzinfo=UTC)

    # Correct destination time 10:00 AM applies cleanly to act_9am only
    correct_outcome = RawProposeDecision(
        decision="propose",
        operations=[
            RawProposedUpdateActivity(
                target_activity_id=act_9am.id,
                scheduled_start=datetime(2026, 11, 28, 10, 0, 0),
                evidence=[],
            )
        ],
    )
    ok_preview = ProposalValidationService.validate_and_build_preview(
        db=db_session,
        household_id=hh.id,
        actor=owner,
        outcome=correct_outcome,
        candidate_versions=versions,
        request_date=datetime(2026, 11, 27, tzinfo=UTC).date(),
        user_text="move the 9 am YogaLive_54ef5d to 10 am",
        timezone="Asia/Kolkata",
    )
    assert isinstance(ok_preview, ProposalPreviewResult)
    persisted = WorkflowService.persist_proposal(
        db=db_session,
        household_id=hh.id,
        actor=owner,
        initial_text="move the 9 am YogaLive_54ef5d to 10 am",
        timezone="Asia/Kolkata",
        reference_timestamp=datetime(2026, 11, 27, 11, 36, tzinfo=UTC),
        operation=ok_preview.operation,
    )
    applied = WorkflowService.apply_proposal(
        db=db_session,
        household_id=hh.id,
        proposal_id=persisted.proposal_id,
        actor=owner,
        expected_revision=persisted.workflow_revision,
    )
    assert applied.activity_id == act_9am.id
    db_session.expire_all()
    assert db_session.get(Activity, act_9am.id).scheduled_start.replace(tzinfo=UTC) == datetime(2026, 11, 28, 4, 30, tzinfo=UTC)
    assert db_session.get(Activity, act_5pm.id).scheduled_start.replace(tzinfo=UTC) == datetime(2026, 11, 28, 11, 30, tzinfo=UTC)


def test_greeting_missing_assistant_message_uses_safe_fallback_no_meta_leak():
    from app.ai.schemas import AssistantNoActionResponse

    svc = InterpretationService.__new__(InterpretationService)
    raw = {
        "decision": "no_action",
        "assistant_message": None,
        "reason": "The user sent a greeting; a warm response is provided in assistant_message field.",
    }
    parsed, err = svc._parse_payload(raw)
    assert err is None
    assert isinstance(parsed, RawNoActionDecision)
    assert parsed.assistant_message is None

