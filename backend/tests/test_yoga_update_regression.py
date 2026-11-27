"""
Regression test for the live Yoga update failure:
LLM emitted `update_activity` with `target_date` and `note` from the broad
provider schema alongside `scheduled_start="2026-11-27T10:00:00"`.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.ai.schemas import (
    ActivityStatusEnum,
    CandidateActivitySummary,
    CrudFamilyEnum,
    InterpretationContextEnvelope,
    ScheduleTypeEnum,
)
from app.ai.service import InterpretationService


def test_yoga_update_payload_with_target_date_and_note_parses_cleanly():
    target_id = uuid.UUID("64c7ead0-5fd5-4ac6-9ad2-d82396343d05")
    ctx = InterpretationContextEnvelope(
        user_text="Set yoga tomorrow at 10 am",
        timezone="Asia/Kolkata",
        request_timestamp=datetime(2026, 11, 26, 10, 50, tzinfo=UTC),
        candidates=[
            CandidateActivitySummary(
                id=target_id,
                version=1,
                title="Yoga",
                status=ActivityStatusEnum.PLANNED,
                schedule_type=ScheduleTypeEnum.EXACT_TIME,
                scheduled_start=datetime(2026, 11, 27, 3, 30, tzinfo=UTC),
            )
        ],
    )
    raw = {
        "decision": "propose",
        "operations": [
            {
                "operation": "update_activity",
                "target_activity_id": str(target_id),
                "scheduled_start": "2026-11-27T10:00:00",
                "scheduled_end": None,
                "note": "User updated the timing of the existing 'Yoga' activity from 9 a.m. to 10 a.m. on tomorrow, November 27, 2026.",
                "target_date": "2026-11-27",
                "evidence": [{"quote": "Set yoga tomorrow at 10 am"}],
            }
        ],
        "reason": "User requested a time update for the existing Yoga activity.",
    }

    svc = InterpretationService.__new__(InterpretationService)
    parsed, err = svc._parse_payload(raw)
    assert err is None, f"Unexpected parse error: {err}"
    assert parsed is not None
    assert parsed.decision == "propose"
    op = parsed.operations[0]
    assert op.crud_family == CrudFamilyEnum.UPDATE
    assert op.operation == "update_activity"
    assert op.target_activity_id == target_id
    assert op.schedule_type == ScheduleTypeEnum.EXACT_TIME
    assert op.scheduled_start == datetime(2026, 11, 27, 10, 0, 0)


def test_invented_target_id_on_cancel_rejected_as_invalid_provider_output():
    raw = {
        "decision": "propose",
        "operations": [
            {
                "operation": "cancel_activity",
                "target_activity_id": "yoga_tomorrow",
                "target_date": "2026-11-27",
                "evidence": [{"quote": "Cancel yoga for tomorrow."}],
            }
        ],
        "reason": "User explicitly requested cancellation.",
    }
    svc = InterpretationService.__new__(InterpretationService)
    parsed, err = svc._parse_payload(raw)
    assert parsed is None
    assert err is not None
    assert "non-UUID" in err
