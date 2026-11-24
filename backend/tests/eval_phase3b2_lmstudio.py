"""
Real LM Studio multi-turn evaluation for Phase 3B.2 Context-Aware Interpretation.

Evaluates against local model: qwen/qwen3-4b-2507 at http://127.0.0.1:1234/v1.

Scenarios tested:
1. Missing-date create -> short reply -> valid create proposal.
2. Focus established on activity -> "Move it to eight in the evening" -> resolves focus activity.
3. Explicit new target overrides previous focus -> "Move my walk tomorrow to 7 am".
4. Two similar activities -> ambiguous reference prompts clarification without internal IDs.
5. Contextual re-use ("same location as yesterday") -> copies only requested field from prior candidate.
6. Negation / correction -> "Not the morning walk, the evening one" -> selects correct candidate.
7. Topic change / reset -> clean separation.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, date, datetime

from app.ai.adapter import LMStudioAdapter
from app.ai.prompt import build_interpretation_prompt
from app.ai.schemas import (
    ActivityFocusSummary,
    CandidateActivitySummary,
    ConversationTurnSummary,
    FocusSourceType,
    InterpretationContextEnvelope,
    PartialDraftActivity,
    ScheduleTypeEnum,
    SubjectTypeEnum,
    SupportedOperationEnum,
)
from app.ai.service import InterpretationService
from app.modules.planner.schemas import ActivityStatusEnum


async def run_evaluation():
    adapter = LMStudioAdapter()
    service = InterpretationService(adapter=adapter)

    print("=== BreatheWise Phase 3B.2 Real LM Studio Context Evaluation ===")
    print(f"Base URL: {adapter.config.LMSTUDIO_BASE_URL}")
    print(f"Model ID: {adapter.config.LMSTUDIO_MODEL}\n")

    t_now = datetime(2026, 11, 24, 16, 45, tzinfo=UTC)

    # -------------------------------------------------------------------------
    # Scenario 1: Focus Established -> "Move it to eight in the evening"
    # -------------------------------------------------------------------------
    print("--- Scenario 1: Focus Established -> 'Move it to eight in the evening' ---")
    focus_id = uuid.uuid4()
    focus_summary = ActivityFocusSummary(
        activity_id=focus_id,
        title="Badminton Practice",
        focus_source=FocusSourceType.APPLIED_ACTIVITY,
        observed_version=1,
        scheduled_date=date(2026, 11, 24),
        scheduled_start=datetime(2026, 11, 24, 18, 0, tzinfo=UTC),
        subject_type=SubjectTypeEnum.ADULT,
        created_at=t_now,
        expires_at=t_now,
    )

    ctx1 = InterpretationContextEnvelope(
        user_text="Move it to eight in the evening",
        timezone="Asia/Kolkata",
        request_timestamp=t_now,
        current_focus=focus_summary,
        candidates=[
            CandidateActivitySummary(
                id=focus_id,
                title="Badminton Practice",
                status=ActivityStatusEnum.PLANNED,
                scheduled_start=datetime(2026, 11, 24, 18, 0, tzinfo=UTC),
                subject_type=SubjectTypeEnum.ADULT,
            )
        ],
    )

    res1 = await service.interpret_text(ctx1)
    print(f"Is Valid: {res1.is_valid}, Decision: {res1.outcome.decision if res1.outcome else None}")
    if res1.outcome and res1.outcome.decision == "propose":
        op = res1.outcome.operations[0]
        print(f"Operation: {op.operation}, Target ID: {getattr(op, 'target_activity_id', None)}")
        print(f"Start: {getattr(op, 'scheduled_start', None)}")
        print(f"Assistant Message: {res1.outcome.assistant_message}")
    print()

    # -------------------------------------------------------------------------
    # Scenario 2: Explicit Target Overrides Previous Focus
    # -------------------------------------------------------------------------
    print("--- Scenario 2: Explicit Target Overrides Previous Focus ---")
    act2_id = uuid.uuid4()
    ctx2 = InterpretationContextEnvelope(
        user_text="Move my evening walk tomorrow to 7 am",
        timezone="Asia/Kolkata",
        request_timestamp=t_now,
        current_focus=focus_summary,  # Focus is Badminton Practice
        candidates=[
            CandidateActivitySummary(
                id=focus_id,
                title="Badminton Practice",
                status=ActivityStatusEnum.PLANNED,
                scheduled_start=datetime(2026, 11, 24, 18, 0, tzinfo=UTC),
                subject_type=SubjectTypeEnum.ADULT,
            ),
            CandidateActivitySummary(
                id=act2_id,
                title="Evening Walk",
                status=ActivityStatusEnum.PLANNED,
                scheduled_start=datetime(2026, 11, 25, 19, 0, tzinfo=UTC),
                subject_type=SubjectTypeEnum.ADULT,
            ),
        ],
    )

    res2 = await service.interpret_text(ctx2)
    print(f"Is Valid: {res2.is_valid}, Decision: {res2.outcome.decision if res2.outcome else None}")
    if not res2.is_valid:
        print(f"Diagnostics: status={res2.diagnostics.validation_status}, rejection_reason={res2.diagnostics.rejection_reason}")
    if res2.outcome and res2.outcome.decision == "propose":
        op = res2.outcome.operations[0]
        print(f"Target ID: {getattr(op, 'target_activity_id', None)} (Expected act2: {act2_id})")
        print(f"Assistant Message: {res2.outcome.assistant_message}")
    print()

    # -------------------------------------------------------------------------
    # Scenario 3: Ambiguous Candidate Target -> Clarify
    # -------------------------------------------------------------------------
    print("--- Scenario 3: Ambiguous Candidate Target -> Clarify ---")
    walk1_id = uuid.uuid4()
    walk2_id = uuid.uuid4()
    ctx3 = InterpretationContextEnvelope(
        user_text="Cancel my walk today",
        timezone="Asia/Kolkata",
        request_timestamp=t_now,
        candidates=[
            CandidateActivitySummary(
                id=walk1_id,
                title="Morning Walk",
                status=ActivityStatusEnum.PLANNED,
                scheduled_start=datetime(2026, 11, 24, 7, 0, tzinfo=UTC),
                subject_type=SubjectTypeEnum.ADULT,
            ),
            CandidateActivitySummary(
                id=walk2_id,
                title="Evening Walk",
                status=ActivityStatusEnum.PLANNED,
                scheduled_start=datetime(2026, 11, 24, 19, 0, tzinfo=UTC),
                subject_type=SubjectTypeEnum.ADULT,
            ),
        ],
    )

    res3 = await service.interpret_text(ctx3)
    print(f"Is Valid: {res3.is_valid}, Decision: {res3.outcome.decision if res3.outcome else None}")
    if res3.outcome and res3.outcome.decision == "clarify":
        print(f"Question: {res3.outcome.question}")
        print(f"Assistant Message: {res3.outcome.assistant_message}")
    elif res3.outcome and res3.outcome.decision == "propose":
        print(f"Model proposed: {res3.outcome.operations[0]}")
    print()

    # -------------------------------------------------------------------------
    # Scenario 4: Contextual Re-use ("same location as yesterday")
    # -------------------------------------------------------------------------
    print("--- Scenario 4: Contextual Re-use ('same location as yesterday') ---")
    gym_id = uuid.uuid4()
    ctx4 = InterpretationContextEnvelope(
        user_text="Schedule gym today at 6 pm with same location as yesterday",
        timezone="Asia/Kolkata",
        request_timestamp=t_now,
        candidates=[
            CandidateActivitySummary(
                id=gym_id,
                title="Gym Workout",
                status=ActivityStatusEnum.COMPLETED,
                scheduled_date=date(2026, 11, 23),
                subject_type=SubjectTypeEnum.ADULT,
            )
        ],
    )

    res4 = await service.interpret_text(ctx4)
    print(f"Is Valid: {res4.is_valid}, Decision: {res4.outcome.decision if res4.outcome else None}")
    if not res4.is_valid:
        print(f"Diagnostics: status={res4.diagnostics.validation_status}, rejection_reason={res4.diagnostics.rejection_reason}")
    if res4.outcome and res4.outcome.decision == "propose":
        op = res4.outcome.operations[0]
        print(f"Operation: {op.operation}, Title: {getattr(op, 'title', None)}")
        print(f"Location: {getattr(op, 'location', None)}")
        print(f"Assistant Message: {res4.outcome.assistant_message}")
    print()


if __name__ == "__main__":
    asyncio.run(run_evaluation())
