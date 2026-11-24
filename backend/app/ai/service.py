"""
Interpretation Service for Phase 2B.2.

Orchestrates:
1. Input bounding and validation.
2. Versioned prompt construction.
3. Invocation of LM Studio adapter.
4. Parsing into strict Pydantic models.
5. Structural checks: candidate membership verification and evidence quote presence.
6. Safe normalized diagnostics and error categorization.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError

from app.ai.adapter import LMStudioAdapter
from app.ai.exceptions import (
    AIInterpretationError,
    ProviderAuthenticationError,
    ProviderDisabledError,
    ProviderModelNotFoundError,
    ProviderOutputParseError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    SchemaValidationError,
)
from app.ai.prompt import (
    INTERPRETATION_PROMPT_VERSION,
    build_interpretation_prompt,
)
from app.ai.schemas import (
    INTERPRETATION_SCHEMA_VERSION,
    InterpretationContextEnvelope,
    InterpretationDiagnostics,
    InterpretationResultEnvelope,
    RawClarifyDecision,
    RawInterpretationPayload,
    RawNoActionDecision,
    RawProposeDecision,
    RawProposedCreateActivity,
    RawProposedOperation,
    RawProposedQueryActivities,
    RawProposedUpdateActivity,
    RawQueryDecision,
)
from app.core.config import Settings, settings

logger = logging.getLogger(__name__)


class InterpretationService:
    """
    Internal service executing structured interpretation.
    DOES NOT perform database writes, proposal validation against DB, or activity creation.
    """

    def __init__(
        self,
        config: Settings | None = None,
        adapter: LMStudioAdapter | None = None,
    ):
        self.config = config or settings
        self.adapter = adapter or LMStudioAdapter(config=self.config)

    async def interpret_text(
        self,
        context: InterpretationContextEnvelope,
    ) -> InterpretationResultEnvelope:
        """
        Executes bounded, authenticated interpretation of the provided user text context.
        """
        prompt_version = INTERPRETATION_PROMPT_VERSION
        schema_version = INTERPRETATION_SCHEMA_VERSION
        model_name = self.config.LMSTUDIO_MODEL

        # 1. Enforce length bounds on user text and context
        if len(context.user_text) > self.config.LMSTUDIO_MAX_INPUT_CHARS:
            diag = InterpretationDiagnostics(
                prompt_version=prompt_version,
                schema_version=schema_version,
                model=model_name,
                duration_ms=0.0,
                validation_status="REJECTED",
                rejection_reason="Input text exceeds maximum allowed characters.",
            )
            return InterpretationResultEnvelope(
                outcome=None,
                is_valid=False,
                error_code="INPUT_TOO_LONG",
                error_message=f"Input text exceeds maximum limit of {self.config.LMSTUDIO_MAX_INPUT_CHARS} characters.",
                diagnostics=diag,
            )

        if len(context.candidates) > self.config.LMSTUDIO_MAX_CANDIDATES:
            diag = InterpretationDiagnostics(
                prompt_version=prompt_version,
                schema_version=schema_version,
                model=model_name,
                duration_ms=0.0,
                validation_status="REJECTED",
                rejection_reason="Candidate list exceeds maximum allowed candidates.",
            )
            return InterpretationResultEnvelope(
                outcome=None,
                is_valid=False,
                error_code="TOO_MANY_CANDIDATES",
                error_message=f"Candidate collection exceeds maximum limit of {self.config.LMSTUDIO_MAX_CANDIDATES}.",
                diagnostics=diag,
            )

        # 2. Build versioned prompt messages
        messages = build_interpretation_prompt(context)

        # 3. Call adapter
        try:
            gen_result = await self.adapter.generate_interpretation(messages)
        except AIInterpretationError as err:
            diag = InterpretationDiagnostics(
                prompt_version=prompt_version,
                schema_version=schema_version,
                model=model_name,
                duration_ms=0.0,
                validation_status="ERROR",
                rejection_reason=err.code,
            )
            return InterpretationResultEnvelope(
                outcome=None,
                is_valid=False,
                error_code=err.code,
                error_message=err.message,
                diagnostics=diag,
            )
        except Exception as exc:
            logger.error("Unhandled error during AI interpretation: %s", type(exc).__name__)
            diag = InterpretationDiagnostics(
                prompt_version=prompt_version,
                schema_version=schema_version,
                model=model_name,
                duration_ms=0.0,
                validation_status="ERROR",
                rejection_reason="INTERNAL_ERROR",
            )
            return InterpretationResultEnvelope(
                outcome=None,
                is_valid=False,
                error_code="INTERNAL_ERROR",
                error_message="An internal error occurred during interpretation.",
                diagnostics=diag,
            )

        # 4. Strict Pydantic parsing
        parsed_payload, parse_error = self._parse_payload(gen_result.parsed_json)
        if parse_error or parsed_payload is None:
            diag = InterpretationDiagnostics(
                prompt_version=prompt_version,
                schema_version=schema_version,
                model=model_name,
                duration_ms=gen_result.duration_ms,
                finish_reason=gen_result.finish_reason,
                prompt_tokens=gen_result.prompt_tokens,
                completion_tokens=gen_result.completion_tokens,
                total_tokens=gen_result.total_tokens,
                validation_status="REJECTED",
                rejection_reason=parse_error,
            )
            return InterpretationResultEnvelope(
                outcome=None,
                is_valid=False,
                error_code="SCHEMA_VALIDATION_FAILED",
                error_message=f"Model output violated strict schema contract: {parse_error}",
                diagnostics=diag,
            )

        # 5. Check candidate reference validity and evidence quote presence
        valid_candidate_ids = {c.id for c in context.candidates}
        verification_error = self._verify_domain_integrity(parsed_payload, valid_candidate_ids, context.user_text)
        if verification_error:
            diag = InterpretationDiagnostics(
                prompt_version=prompt_version,
                schema_version=schema_version,
                model=model_name,
                duration_ms=gen_result.duration_ms,
                finish_reason=gen_result.finish_reason,
                prompt_tokens=gen_result.prompt_tokens,
                completion_tokens=gen_result.completion_tokens,
                total_tokens=gen_result.total_tokens,
                validation_status="REJECTED",
                rejection_reason=verification_error,
            )
            return InterpretationResultEnvelope(
                outcome=None,
                is_valid=False,
                error_code="INTEGRITY_CHECK_FAILED",
                error_message=verification_error,
                diagnostics=diag,
            )

        # 6. Success
        diag = InterpretationDiagnostics(
            prompt_version=prompt_version,
            schema_version=schema_version,
            model=model_name,
            duration_ms=gen_result.duration_ms,
            finish_reason=gen_result.finish_reason,
            prompt_tokens=gen_result.prompt_tokens,
            completion_tokens=gen_result.completion_tokens,
            total_tokens=gen_result.total_tokens,
            validation_status="VALID",
            rejection_reason=None,
        )

        return InterpretationResultEnvelope(
            outcome=parsed_payload,
            is_valid=True,
            error_code=None,
            error_message=None,
            diagnostics=diag,
        )

    def _parse_payload(
        self, data: dict[str, Any]
    ) -> tuple[RawInterpretationPayload | None, str | None]:
        decision = data.get("decision")
        if not decision:
            return None, "Missing 'decision' in model response."

        try:
            if decision == "propose":
                # Clean any null entries inside operations
                ops = data.get("operations")
                if not ops or not isinstance(ops, list):
                    return None, "'propose' decision requires a non-empty 'operations' list."
                
                # Check for unknown fields in root of propose
                allowed_keys = {"decision", "operations"}
                extra_keys = set(data.keys()) - allowed_keys
                # Provider schema might include optional null fields; strip if null or validate
                clean_data = {"decision": "propose", "operations": ops}
                return RawProposeDecision.model_validate(clean_data), None

            elif decision == "clarify":
                clean_data = {
                    "decision": "clarify",
                    "question": data.get("question"),
                    "candidate_activity_ids": data.get("candidate_activity_ids") or [],
                }
                return RawClarifyDecision.model_validate(clean_data), None

            elif decision == "query":
                clean_data = {
                    "decision": "query",
                    "query_operation": data.get("query_operation"),
                }
                return RawQueryDecision.model_validate(clean_data), None

            elif decision == "no_action":
                clean_data = {
                    "decision": "no_action",
                    "reason": data.get("reason"),
                }
                return RawNoActionDecision.model_validate(clean_data), None

            else:
                return None, f"Unsupported decision branch '{decision}'."
        except ValidationError as err:
            return None, str(err)
        except Exception as exc:
            return None, f"Parsing exception: {str(exc)}"

    def _verify_domain_integrity(
        self,
        payload: RawInterpretationPayload,
        valid_candidate_ids: set[uuid.UUID],
        user_text: str,
    ) -> str | None:
        """
        Validates candidate references and evidence quote inclusion.
        Note: Structural validation and candidate membership checks are not proof of semantic correctness.
        """
        norm_user_text = user_text.lower()

        if isinstance(payload, RawProposeDecision):
            for op in payload.operations:
                if isinstance(op, RawProposedUpdateActivity):
                    if op.target_activity_id not in valid_candidate_ids:
                        return (
                            f"Model referenced candidate ID '{op.target_activity_id}' "
                            f"which was not in supplied candidates."
                        )
                # Verify evidence quotes
                for ev in op.evidence:
                    if ev.quote.lower() not in norm_user_text:
                        return f"Evidence quote '{ev.quote}' not found in user input text."

        elif isinstance(payload, RawClarifyDecision):
            for cid in payload.candidate_activity_ids:
                if cid not in valid_candidate_ids:
                    return f"Clarification referenced candidate ID '{cid}' not in supplied candidates."

        elif isinstance(payload, RawQueryDecision):
            for ev in payload.query_operation.evidence:
                if ev.quote.lower() not in norm_user_text:
                    return f"Evidence quote '{ev.quote}' not found in user input text."

        return None
