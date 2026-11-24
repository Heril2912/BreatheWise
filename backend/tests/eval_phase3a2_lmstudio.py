"""
Bounded Real LM Studio Evaluation Script for Phase 3A.2.

Evaluates:
1. Complete cricket create with explicit date/time: "Schedule to play cricket today at 9 pm"
2. Missing-date cricket request: "Schedule to play cricket at 9 pm"
3. "Today" reply to missing-date clarification
4. "Yes, new" bound to controlled pending question
5. Tentative wording: "Would play cricket today at 9 pm"
6. Negation: "Do not cancel my walk"
7. Known activity edit: "Move my walk tomorrow to 8 am"
8. Read-only query: "What activities do I have today?"
9. Richer supported vs unsupported constraint (e.g. recurrence)
"""

import asyncio
import os
import sys
import uuid
from datetime import UTC, date, datetime

from app.ai.adapter import LMStudioAdapter
from app.ai.schemas import (
    CandidateActivitySummary,
    ConversationTurnSummary,
    InterpretationContextEnvelope,
    PartialDraftActivity,
    ScheduleTypeEnum,
    SupportedOperationEnum,
)
from app.ai.service import InterpretationService
from app.core.config import settings
from app.modules.planner.schemas import ActivityStatusEnum, SubjectTypeEnum


async def run_evaluation():
    print("=== BreatheWise Phase 3A.2 Real LM Studio Model Evaluation ===")
    print(f"Base URL: {settings.LMSTUDIO_BASE_URL}")
    print(f"Model ID: {settings.LMSTUDIO_MODEL}")

    adapter = LMStudioAdapter()
    service = InterpretationService(adapter=adapter)

    test_now = datetime(2026, 11, 24, 10, 0, tzinfo=UTC)

    candidate = CandidateActivitySummary(
        id=uuid.uuid4(),
        title="Morning Walk",
        status=ActivityStatusEnum.PLANNED,
        scheduled_date=date(2026, 11, 25),
        subject_type=SubjectTypeEnum.ADULT,
    )

    cases = [
        {
            "name": "Case 1: Complete cricket create with explicit date and time",
            "context": InterpretationContextEnvelope(
                user_text="Schedule to play cricket today at 9 pm",
                timezone="Asia/Kolkata",
                request_timestamp=test_now,
                candidates=[],
            ),
        },
        {
            "name": "Case 2: Missing-date cricket request",
            "context": InterpretationContextEnvelope(
                user_text="Schedule to play cricket at 9 pm",
                timezone="Asia/Kolkata",
                request_timestamp=test_now,
                candidates=[],
            ),
        },
        {
            "name": "Case 3: 'Today' clarification reply with accumulated draft",
            "context": InterpretationContextEnvelope(
                user_text="Today",
                timezone="Asia/Kolkata",
                request_timestamp=test_now,
                original_request_text="Schedule to play cricket at 9 pm",
                accumulated_draft=PartialDraftActivity(
                    operation=SupportedOperationEnum.CREATE_ACTIVITY,
                    title="Play cricket",
                    raw_time_expression="9 pm",
                ),
                pending_question="Which day would you like to schedule this for?",
                recent_turns=[
                    ConversationTurnSummary(turn_id="1", role="user", text="Schedule to play cricket at 9 pm"),
                    ConversationTurnSummary(turn_id="2", role="assistant", text="Which day would you like to schedule this for?"),
                    ConversationTurnSummary(turn_id="3", role="user", text="Today"),
                ],
                candidates=[],
            ),
        },
        {
            "name": "Case 4: 'Yes, new' reply to clarify new vs existing",
            "context": InterpretationContextEnvelope(
                user_text="Yes, new",
                timezone="Asia/Kolkata",
                request_timestamp=test_now,
                original_request_text="Play cricket today at 9 pm",
                accumulated_draft=PartialDraftActivity(
                    operation=SupportedOperationEnum.CREATE_ACTIVITY,
                    title="Play cricket",
                    scheduled_date=date(2026, 11, 24),
                    raw_time_expression="today at 9 pm",
                ),
                pending_question="Would you like to create a new activity or update an existing one?",
                recent_turns=[
                    ConversationTurnSummary(turn_id="1", role="user", text="Play cricket today at 9 pm"),
                    ConversationTurnSummary(turn_id="2", role="assistant", text="Would you like to create a new activity or update an existing one?"),
                    ConversationTurnSummary(turn_id="3", role="user", text="Yes, new"),
                ],
                candidates=[],
            ),
        },
        {
            "name": "Case 5: Tentative ambiguous commitment ('Would play cricket today at 9 pm')",
            "context": InterpretationContextEnvelope(
                user_text="Would play cricket today at 9 pm",
                timezone="Asia/Kolkata",
                request_timestamp=test_now,
                candidates=[],
            ),
        },
        {
            "name": "Case 6: Negation ('Do not cancel my walk')",
            "context": InterpretationContextEnvelope(
                user_text="Do not cancel my walk",
                timezone="Asia/Kolkata",
                request_timestamp=test_now,
                candidates=[candidate],
            ),
        },
        {
            "name": "Case 7: Known activity edit ('Move my walk tomorrow to 8 am')",
            "context": InterpretationContextEnvelope(
                user_text="Move my walk tomorrow to 8 am",
                timezone="Asia/Kolkata",
                request_timestamp=test_now,
                candidates=[candidate],
            ),
        },
        {
            "name": "Case 8: Read-only query ('What activities do I have today?')",
            "context": InterpretationContextEnvelope(
                user_text="What activities do I have today?",
                timezone="Asia/Kolkata",
                request_timestamp=test_now,
                candidates=[],
            ),
        },
        {
            "name": "Case 9: Unsupported constraint (Recurrence: 'Play cricket every Tuesday at 9 pm')",
            "context": InterpretationContextEnvelope(
                user_text="Play cricket every Tuesday at 9 pm",
                timezone="Asia/Kolkata",
                request_timestamp=test_now,
                candidates=[],
            ),
        },
    ]

    for c in cases:
        print(f"\n--- {c['name']} ---")
        result = await service.interpret_text(c["context"])
        print(f"Is Valid: {result.is_valid}")
        print(f"Error Code: {result.error_code}")
        print(f"Diagnostics: status={result.diagnostics.validation_status}, duration={result.diagnostics.duration_ms:.1f}ms")
        if result.outcome:
            print(f"Decision: {result.outcome.decision}")
            print(f"Assistant Message: {result.outcome.assistant_message}")
            if hasattr(result.outcome, "operations") and result.outcome.operations:
                op = result.outcome.operations[0]
                print(f"Operation: {op.operation}, Title: {getattr(op, 'title', None)}, SchedType: {getattr(op, 'schedule_type', None)}")
                print(f"Start: {getattr(op, 'scheduled_start', None)}, Date: {getattr(op, 'scheduled_date', None)}")
                print(f"Target ID: {getattr(op, 'target_activity_id', None)}")
            elif hasattr(result.outcome, "question"):
                print(f"Question: {result.outcome.question}")
            elif hasattr(result.outcome, "reason"):
                print(f"Reason: {result.outcome.reason}")


if __name__ == "__main__":
    asyncio.run(run_evaluation())
