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
    RawProposedCompleteActivity,
    RawProposedCorrectProgress,
    RawProposedCreateActivity,
    RawProposedOperation,
    RawProposedQueryActivities,
    RawProposedReopenActivity,
    RawProposedReportProgress,
    RawProposedUpdateActivity,
    RawQueryDecision,
)
from app.core.config import Settings, settings

logger = logging.getLogger(__name__)


def _is_time_only(val: Any) -> bool:
    if not val or val == "none":
        return False
    s = str(val).strip()
    if ":" in s and "T" not in s and " " not in s:
        parts = s.split(":")
        return len(parts) in (2, 3)
    return False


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
        full_evidence_corpus = context.user_text
        if context.original_request_text:
            full_evidence_corpus += f" {context.original_request_text}"
        if context.pending_question:
            full_evidence_corpus += f" {context.pending_question}"
        if context.recent_turns:
            for t in context.recent_turns:
                full_evidence_corpus += f" {t.text}"
        verification_error = self._verify_domain_integrity(parsed_payload, valid_candidate_ids, full_evidence_corpus)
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
                ops = data.get("operations")
                if not ops or not isinstance(ops, list):
                    return None, "'propose' decision requires a non-empty 'operations' list."
                
                # Sanitize operations objects from provider schema
                cleaned_ops = []
                for raw_op in ops:
                    if not isinstance(raw_op, dict):
                        continue
                    op_type = raw_op.get("operation")
                    if op_type == "create_activity":
                        # In Phase 3A.1, target_activity_id MUST NOT be passed or accepted in create
                        # Reject placeholder/hallucinated IDs or clear placeholder string values
                        t_id = raw_op.get("target_activity_id")
                        if t_id is not None:
                            s_tid = str(t_id).strip().lower()
                            # Recognized placeholder values emitted by LLMs for "no ID" in JSON schemas:
                            known_placeholders = {
                                "",
                                "none",
                                "null",
                                "nil",
                                "new",
                                "undefined",
                                "n/a",
                                "00000000-0000-0000-0000-000000000000",
                                "new_activity",
                                "new-activity",
                            }
                            if s_tid not in known_placeholders:
                                return None, "Operation 'create_activity' cannot include a 'target_activity_id'."

                        title = raw_op.get("title")
                        # Do not supply misleading defaults like 'Activity' or 'Unscheduled'.
                        # If title is missing or empty, RawProposedCreateActivity validation will reject it.

                        # Handle time-only (HH:MM or HH:MM:SS) vs full ISO datetime for scheduled_start/end
                        s_start = raw_op.get("scheduled_start")
                        s_date = raw_op.get("scheduled_date")
                        raw_time = raw_op.get("raw_time_expression")

                        if _is_time_only(s_start):
                            raw_time = raw_time or str(s_start)
                            s_start = None

                        raw_end = raw_op.get("scheduled_end")
                        if _is_time_only(raw_end):
                            raw_end = None

                        # Reconcile schedule mutual exclusivity in create:
                        sched_type = raw_op.get("schedule_type")
                        cleaned_date = s_date if s_date and s_date != "none" else None
                        cleaned_start = s_start if s_start and s_start != "none" else None
                        cleaned_end = raw_end if raw_end and raw_end != "none" else None

                        if cleaned_start is not None:
                            sched_type = "exact_time"
                            cleaned_date = None
                        elif cleaned_date is not None:
                            sched_type = "date_only"
                        elif sched_type is None:
                            sched_type = "unscheduled"

                        cleaned_op = {
                            "operation": "create_activity",
                            "title": title,
                            "description": raw_op.get("description"),
                            "location": raw_op.get("location"),
                            "subject_type": raw_op.get("subject_type") or "adult",
                            "schedule_type": sched_type,
                            "scheduled_date": cleaned_date,
                            "scheduled_start": cleaned_start,
                            "scheduled_end": cleaned_end,
                            "duration_minutes": raw_op.get("duration_minutes"),
                            "unresolved_constraints": raw_op.get("unresolved_constraints") or [],
                            "raw_time_expression": raw_time,
                            "evidence": raw_op.get("evidence") or [],
                        }
                        cleaned_ops.append(cleaned_op)
                    elif op_type in ("update_activity", "cancel_activity"):
                        t_id = raw_op.get("target_activity_id")
                        if t_id is None or str(t_id).strip().lower() in ("", "none", "null"):
                            return None, f"Operation '{op_type}' requires a valid 'target_activity_id'."
                        if op_type == "update_activity" and (
                            raw_op.get("target_status") is not None or raw_op.get("target_date") is not None
                        ):
                            return None, "Operation 'update_activity' does not accept 'target_status' or 'target_date'."

                        raw_time = raw_op.get("raw_time_expression")
                        s_start = raw_op.get("scheduled_start")
                        s_date = raw_op.get("scheduled_date")
                        if _is_time_only(s_start):
                            raw_time = raw_time or str(s_start)
                            s_start = None

                        raw_end = raw_op.get("scheduled_end")
                        if _is_time_only(raw_end):
                            raw_end = None

                        cleaned_date = s_date if s_date and s_date != "none" else None
                        cleaned_start = s_start if s_start and s_start != "none" else None
                        cleaned_end = raw_end if raw_end and raw_end != "none" else None

                        sched_type = raw_op.get("schedule_type")
                        if cleaned_start is not None:
                            sched_type = "exact_time"
                            cleaned_date = None
                        elif cleaned_date is not None:
                            sched_type = "date_only"

                        cleaned_op = {
                            "operation": "update_activity",
                            "target_activity_id": t_id,
                            "title": raw_op.get("title"),
                            "description": raw_op.get("description"),
                            "location": raw_op.get("location"),
                            "status": raw_op.get("status") or ("cancelled" if op_type == "cancel_activity" else None),
                            "schedule_type": sched_type,
                            "scheduled_date": cleaned_date,
                            "scheduled_start": cleaned_start,
                            "scheduled_end": cleaned_end,
                            "duration_minutes": raw_op.get("duration_minutes"),
                            "unresolved_constraints": raw_op.get("unresolved_constraints") or [],
                            "raw_time_expression": raw_time,
                            "clear_fields": raw_op.get("clear_fields") or [],
                            "evidence": raw_op.get("evidence") or [],
                        }
                        cleaned_ops.append(cleaned_op)
                    elif op_type == "report_progress":
                        t_id = raw_op.get("target_activity_id")
                        if t_id is None or str(t_id).strip().lower() in ("", "none", "null"):
                            return None, "Operation 'report_progress' requires a valid 'target_activity_id'."
                        amount = raw_op.get("amount")
                        if amount is None:
                            return None, "Operation 'report_progress' requires 'amount'."
                        unit = raw_op.get("unit")
                        if not unit:
                            return None, "Operation 'report_progress' requires 'unit'."
                        p_kind = raw_op.get("progress_kind")
                        if not p_kind:
                            # Infer kind from unit
                            if str(unit).lower() in ("minutes", "hours"):
                                p_kind = "duration"
                            else:
                                p_kind = "count"
                        cleaned_op = {
                            "operation": "report_progress",
                            "target_activity_id": t_id,
                            "progress_kind": p_kind,
                            "amount": float(amount),
                            "unit": unit,
                            "occurrence_time": raw_op.get("occurrence_time"),
                            "note": raw_op.get("note"),
                            "evidence": raw_op.get("evidence") or [],
                        }
                        cleaned_ops.append(cleaned_op)
                    elif op_type == "correct_progress":
                        t_id = raw_op.get("target_activity_id")
                        if t_id is None or str(t_id).strip().lower() in ("", "none", "null"):
                            return None, "Operation 'correct_progress' requires a valid 'target_activity_id'."
                        amount = raw_op.get("amount")
                        if amount is None:
                            return None, "Operation 'correct_progress' requires 'amount'."
                        unit = raw_op.get("unit")
                        if not unit:
                            return None, "Operation 'correct_progress' requires 'unit'."
                        cleaned_op = {
                            "operation": "correct_progress",
                            "target_activity_id": t_id,
                            "target_report_id": raw_op.get("target_report_id"),
                            "amount": float(amount),
                            "unit": unit,
                            "occurrence_time": raw_op.get("occurrence_time"),
                            "note": raw_op.get("note"),
                            "correction_reason": raw_op.get("correction_reason"),
                            "evidence": raw_op.get("evidence") or [],
                        }
                        cleaned_ops.append(cleaned_op)
                    elif op_type == "complete_activity":
                        t_id = raw_op.get("target_activity_id")
                        if t_id is None or str(t_id).strip().lower() in ("", "none", "null"):
                            return None, "Operation 'complete_activity' requires a valid 'target_activity_id'."
                        cleaned_op = {
                            "operation": "complete_activity",
                            "target_activity_id": t_id,
                            "completion_time": raw_op.get("completion_time"),
                            "evidence": raw_op.get("evidence") or [],
                        }
                        cleaned_ops.append(cleaned_op)
                    elif op_type == "reopen_activity":
                        t_id = raw_op.get("target_activity_id")
                        if t_id is None or str(t_id).strip().lower() in ("", "none", "null"):
                            return None, "Operation 'reopen_activity' requires a valid 'target_activity_id'."
                        cleaned_op = {
                            "operation": "reopen_activity",
                            "target_activity_id": t_id,
                            "target_status": raw_op.get("target_status") or "planned",
                            "evidence": raw_op.get("evidence") or [],
                        }
                        cleaned_ops.append(cleaned_op)
                    else:
                        cleaned_ops.append(raw_op)

                clean_data = {
                    "decision": "propose",
                    "assistant_message": data.get("assistant_message"),
                    "operations": cleaned_ops,
                }
                return RawProposeDecision.model_validate(clean_data), None

            elif decision == "clarify":
                question = data.get("question") or data.get("reason") or data.get("assistant_message")
                assistant_msg = data.get("assistant_message") or data.get("question") or data.get("reason")
                clean_data = {
                    "decision": "clarify",
                    "assistant_message": assistant_msg,
                    "question": question,
                    "candidate_activity_ids": data.get("candidate_activity_ids") or [],
                }
                return RawClarifyDecision.model_validate(clean_data), None

            elif decision == "query":
                # Provider schema may put query fields directly in root or operations
                q_op = data.get("query_operation")
                if not q_op and data.get("operations"):
                    for op in data["operations"]:
                        if isinstance(op, dict) and op.get("operation") == "query_activities":
                            q_op = op
                            break
                if not q_op:
                    q_op = {
                        "operation": "query_activities",
                        "query_text": data.get("reason") or "activities",
                        "evidence": [{"quote": "activities"}],
                    }
                else:
                    if not q_op.get("evidence"):
                        q_op["evidence"] = [{"quote": q_op.get("query_text") or "activities"}]
                clean_data = {
                    "decision": "query",
                    "assistant_message": data.get("assistant_message"),
                    "query_operation": q_op,
                }
                return RawQueryDecision.model_validate(clean_data), None

            elif decision == "no_action":
                reason = data.get("reason") or data.get("assistant_message") or "No action required for this request."
                assistant_msg = data.get("assistant_message") or reason
                clean_data = {
                    "decision": "no_action",
                    "assistant_message": assistant_msg,
                    "reason": reason,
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
                if isinstance(op, (RawProposedUpdateActivity, RawProposedReportProgress, RawProposedCorrectProgress, RawProposedCompleteActivity, RawProposedReopenActivity)):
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
            payload.query_operation.evidence = [
                ev for ev in payload.query_operation.evidence if ev.quote.lower() in norm_user_text
            ]

        return None
