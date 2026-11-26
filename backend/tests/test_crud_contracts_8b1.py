"""
Focused tests for Phase 8B.1: Four strict CRUD contract families.
"""

from __future__ import annotations

import uuid
import pytest
from pydantic import TypeAdapter, ValidationError

from app.ai.schemas import (
    CrudFamilyEnum,
    RawClarifyDecision,
    RawNoActionDecision,
    RawProposedOperation,
    RawProposedQueryActivities,
)

_OP_ADAPTER = TypeAdapter(RawProposedOperation)
_SAMPLE_ID = str(uuid.uuid4())


@pytest.mark.parametrize(
    "payload,expected_family,expected_op",
    [
        (
            {
                "crud_family": "create",
                "operation": "create_activity",
                "title": "Morning walk",
            },
            CrudFamilyEnum.CREATE,
            "create_activity",
        ),
        (
            {
                "crud_family": "read",
                "operation": "query_activities",
                "query_text": "walk",
            },
            CrudFamilyEnum.READ,
            "query_activities",
        ),
        (
            {
                "crud_family": "update",
                "operation": "update_activity",
                "target_activity_id": _SAMPLE_ID,
                "title": "Evening walk",
            },
            CrudFamilyEnum.UPDATE,
            "update_activity",
        ),
        (
            {
                "crud_family": "update",
                "operation": "complete_activity",
                "target_activity_id": _SAMPLE_ID,
            },
            CrudFamilyEnum.UPDATE,
            "complete_activity",
        ),
        (
            {
                "crud_family": "update",
                "operation": "reopen_activity",
                "target_activity_id": _SAMPLE_ID,
            },
            CrudFamilyEnum.UPDATE,
            "reopen_activity",
        ),
        (
            {
                "crud_family": "update",
                "operation": "report_progress",
                "target_activity_id": _SAMPLE_ID,
                "progress_kind": "duration",
                "amount": 30.0,
                "unit": "minutes",
            },
            CrudFamilyEnum.UPDATE,
            "report_progress",
        ),
        (
            {
                "crud_family": "update",
                "operation": "correct_progress",
                "target_activity_id": _SAMPLE_ID,
                "amount": 3.0,
                "unit": "km",
            },
            CrudFamilyEnum.UPDATE,
            "correct_progress",
        ),
        (
            {
                "crud_family": "delete",
                "operation": "cancel_activity",
                "target_activity_id": _SAMPLE_ID,
            },
            CrudFamilyEnum.DELETE,
            "cancel_activity",
        ),
    ],
)
def test_valid_crud_family_operations(payload, expected_family, expected_op):
    parsed = _OP_ADAPTER.validate_python(payload)
    assert parsed.crud_family == expected_family
    assert parsed.operation == expected_op


def test_mismatched_family_operation_rejected():
    with pytest.raises(ValidationError):
        _OP_ADAPTER.validate_python(
            {
                "crud_family": "delete",
                "operation": "create_activity",
                "title": "Walk",
            }
        )


def test_unknown_field_rejected():
    with pytest.raises(ValidationError):
        _OP_ADAPTER.validate_python(
            {
                "crud_family": "read",
                "operation": "query_activities",
                "unexpected_field": "nope",
            }
        )


def test_contradictory_update_fields_rejected():
    with pytest.raises(ValidationError):
        _OP_ADAPTER.validate_python(
            {
                "crud_family": "update",
                "operation": "update_activity",
                "target_activity_id": _SAMPLE_ID,
                "location": "Park",
                "clear_fields": ["location"],
            }
        )


def test_non_crud_decisions_require_no_mutation():
    clarify = RawClarifyDecision(
        decision="clarify",
        assistant_message="Which walk did you mean?",
        question="Which walk?",
    )
    no_action = RawNoActionDecision(
        decision="no_action",
        assistant_message="Okay, I won't cancel your walk.",
        reason="User negated cancellation.",
    )
    assert clarify.decision == "clarify"
    assert no_action.decision == "no_action"


def test_query_text_limit_matches_domain_q_limit():
    too_long = "a" * 201
    with pytest.raises(ValidationError):
        RawProposedQueryActivities(query_text=too_long)
