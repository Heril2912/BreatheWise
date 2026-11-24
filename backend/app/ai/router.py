"""
Assistant Interpretation HTTP API Router (Phase 2B.3).

Exposes POST /api/v1/households/{household_id}/assistant/interpret

Contract:
- Authenticated via session cookie or bearer token.
- CSRF guarded and origin validated.
- Scoped to household; requires active household membership.
- Retrieves permitted candidate activities using strict authorization rules.
- Invokes interpretation service with stable request timestamp and timezone.
- Validates model output against domain state and returns unpersisted preview.
- DOES NOT save or mutate activities, events, or proposals.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.ai.candidate_retrieval import CandidateRetrievalService
from app.ai.proposal_validator import ProposalValidationService
from app.ai.schemas import (
    AssistantErrorResponse,
    AssistantInterpretationResponse,
    InterpretationContextEnvelope,
    InterpretationRequestPayload,
)
from app.ai.service import InterpretationService
from app.core.database import get_db
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.identity.router import get_current_user_and_session, verify_csrf
from app.modules.planner.service import ActivityService

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/households/{household_id}/assistant",
    tags=["assistant-interpretations"],
)

# Global or module-level interpretation service instance
_interpretation_service: InterpretationService | None = None


def get_interpretation_service() -> InterpretationService:
    global _interpretation_service
    if _interpretation_service is None:
        _interpretation_service = InterpretationService()
    return _interpretation_service


@router.post(
    "/interpret",
    response_model=AssistantInterpretationResponse,
    status_code=status.HTTP_200_OK,
)
async def interpret_user_request(
    household_id: uuid.UUID,
    payload: InterpretationRequestPayload,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
    service: InterpretationService = Depends(get_interpretation_service),
) -> AssistantInterpretationResponse:
    """
    Interpret typed English text, validate against domain state, and return a
    structured proposal preview, clarification, query result, or no-action response.
    No domain mutations are performed.
    """
    actor, _ = auth

    # 1. Authorize household membership
    ActivityService.verify_active_membership(db, household_id, actor.id)

    # 2. Capture immutable request timestamp and validate timezone
    request_timestamp = datetime.now(UTC)

    # Validate timezone
    try:
        ZoneInfo(payload.timezone)
        tz_name = payload.timezone
    except (ZoneInfoNotFoundError, ValueError):
        # Fall back to UTC if invalid timezone supplied
        tz_name = "UTC"

    # Compute request local date in caller's timezone for relative date resolution
    caller_tz = ZoneInfo(tz_name)
    request_local_date = request_timestamp.astimezone(caller_tz).date()

    # 3. Retrieve authorized candidate activities
    retrieval_result = CandidateRetrievalService.retrieve_permitted_candidates(
        db=db,
        household_id=household_id,
        actor_id=actor.id,
        user_text=payload.text,
        request_date=request_local_date,
        limit=10,
    )

    # 4. Prepare context envelope
    context = InterpretationContextEnvelope(
        user_text=payload.text,
        timezone=tz_name,
        request_timestamp=request_timestamp,
        candidates=retrieval_result.candidates,
        pending_context=None,
    )

    # 5. Invoke internal interpretation service (LM Studio provider)
    interp_envelope = await service.interpret_text(context)

    if not interp_envelope.is_valid or interp_envelope.outcome is None:
        return AssistantErrorResponse(
            error_code=interp_envelope.error_code or "INTERPRETATION_FAILED",
            message=interp_envelope.error_message or "AI interpretation failed.",
        )

    # 6. Validate model interpretation against domain state and construct proposal preview
    response = ProposalValidationService.validate_and_build_preview(
        db=db,
        household_id=household_id,
        actor=actor,
        outcome=interp_envelope.outcome,
        candidate_versions=retrieval_result.candidate_versions,
        request_date=request_local_date,
        is_capped=retrieval_result.is_capped,
    )

    return response
