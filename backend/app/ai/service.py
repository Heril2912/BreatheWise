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
import re
import uuid
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import ValidationError

from app.ai.adapter import (
    InterpretationAdapter,
    create_interpretation_adapter,
)
from app.ai.exceptions import (
    AIInterpretationError,
)
from app.ai.guardrails import AIAdmissionGuard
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
    RawProposedCancelActivity,
    RawProposedCompleteActivity,
    RawProposedCorrectProgress,
    RawProposedCreateActivity,
    RawProposeDecision,
    RawProposedReopenActivity,
    RawProposedReportProgress,
    RawProposedUpdateActivity,
    RawQueryDecision,
)
from app.core.config import Settings, settings

logger = logging.getLogger(__name__)


def _combine_date_and_time_only(
    date_val: Any, time_val: Any, tz_name: str
) -> str | None:
    """Combines a YYYY-MM-DD date and HH:MM[:SS] time-only string in tz_name."""
    if not date_val or str(date_val).strip().lower() in ("", "none", "null"):
        return None
    if not _is_time_only(time_val):
        return None
    try:
        tz = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        tz = ZoneInfo("UTC")
    try:
        d = date.fromisoformat(str(date_val).strip()[:10])
        parts = [int(p) for p in str(time_val).strip().split(":")]
        hh, mm = parts[0], parts[1]
        ss = parts[2] if len(parts) > 2 else 0
        return datetime(d.year, d.month, d.day, hh, mm, ss, tzinfo=tz).isoformat()
    except (ValueError, IndexError):
        return None


def _is_time_only(val: Any) -> bool:
    if not val or val == "none":
        return False
    s = str(val).strip()
    if ":" in s and "T" not in s and " " not in s:
        parts = s.split(":")
        return len(parts) in (2, 3)
    return False


_EXPLICIT_CALENDAR_DATE_RE = re.compile(
    r"\b(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\s+\d{1,2}|"
    r"\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*|"
    r"\d{1,2}(?:st|nd|rd|th))\b",
    re.IGNORECASE,
)
_AMBIGUOUS_RELATIVE_DATE_RE = re.compile(
    r"\b(?:next\s+week|this\s+weekend|sometime|later|soon|next\s+(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*)\b",
    re.IGNORECASE,
)


def resolve_relative_date_if_unambiguous(user_text: str, request_local_date: date) -> date | None:
    """
    Resolve supported unambiguous relative date expressions strictly from request_local_date.
    Returns None when no unambiguous relative expression is present or an explicit/ambiguous date appears.
    """
    if not user_text:
        return None
    text = user_text.lower()
    if _EXPLICIT_CALENDAR_DATE_RE.search(text) or _AMBIGUOUS_RELATIVE_DATE_RE.search(text):
        return None

    has_day_after = bool(re.search(r"\bday\s+after\s+tomorrow\b", text))
    # Strip 'day after tomorrow' before checking 'tomorrow'
    text_no_dat = re.sub(r"\bday\s+after\s+tomorrow\b", " ", text)
    has_tomorrow = bool(re.search(r"\btomorrow\b", text_no_dat))
    has_today = bool(re.search(r"\b(?:today|tonight)\b", text_no_dat))

    matches: list[date] = []
    if has_day_after:
        matches.append(request_local_date + timedelta(days=2))
    if has_tomorrow:
        matches.append(request_local_date + timedelta(days=1))
    if has_today:
        matches.append(request_local_date)

    if len(matches) == 1:
        return matches[0]
    return None


def _apply_authoritative_relative_date(
    payload: RawInterpretationPayload,
    user_text: str,
    request_timestamp: datetime,
    tz_name: str,
) -> None:
    """Ground unambiguous relative dates in request-local date without altering explicit dates."""
    try:
        tz = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        tz = ZoneInfo("UTC")
    request_local_date = request_timestamp.astimezone(tz).date()
    auth_date = resolve_relative_date_if_unambiguous(user_text, request_local_date)
    if auth_date is None:
        return

    def _retarget_dt(dt: datetime, target_day: date) -> datetime:
        local_dt = dt.replace(tzinfo=tz) if dt.tzinfo is None else dt.astimezone(tz)
        if local_dt.date() == target_day:
            return dt
        corrected_local = local_dt.replace(year=target_day.year, month=target_day.month, day=target_day.day)
        return corrected_local.replace(tzinfo=None) if dt.tzinfo is None else corrected_local

    if isinstance(payload, RawProposeDecision):
        for op in payload.operations:
            if isinstance(op, (RawProposedCreateActivity, RawProposedUpdateActivity)):
                if op.scheduled_start is not None:
                    local_start = (
                        op.scheduled_start.replace(tzinfo=tz)
                        if op.scheduled_start.tzinfo is None
                        else op.scheduled_start.astimezone(tz)
                    )
                    day_delta = auth_date - local_start.date()
                    if day_delta != timedelta(0):
                        op.scheduled_start = _retarget_dt(op.scheduled_start, auth_date)
                        if op.scheduled_end is not None:
                            op.scheduled_end = op.scheduled_end + day_delta
                if op.scheduled_date is not None and op.scheduled_date != auth_date:
                    op.scheduled_date = auth_date
    elif (
        isinstance(payload, RawQueryDecision)
        and payload.query_operation.target_date is not None
        and payload.query_operation.target_date != auth_date
    ):
        payload.query_operation.target_date = auth_date


class InterpretationService:
    """
    Internal service executing structured interpretation.
    DOES NOT perform database writes, proposal validation against DB, or activity creation.
    """

    def __init__(
        self,
        config: Settings | None = None,
        adapter: InterpretationAdapter | None = None,
        admission_guard: AIAdmissionGuard | None = None,
    ):
        self.config = config or settings
        self.adapter = adapter or create_interpretation_adapter(config=self.config)
        self.admission_guard = admission_guard or AIAdmissionGuard(config=self.config)

    async def aclose(self) -> None:
        await self.adapter.aclose()

    def _active_provider_limits(self) -> tuple[str, str, int, int]:
        provider = self.config.LLM_PROVIDER
        if provider == "gemini":
            return (
                "gemini",
                self.config.GEMINI_MODEL,
                self.config.GEMINI_MAX_INPUT_CHARS,
                self.config.GEMINI_MAX_CANDIDATES,
            )
        return (
            "lmstudio",
            self.config.LMSTUDIO_MODEL,
            self.config.LMSTUDIO_MAX_INPUT_CHARS,
            self.config.LMSTUDIO_MAX_CANDIDATES,
        )

    async def interpret_text(
        self,
        context: InterpretationContextEnvelope,
        *,
        user_id: str | None = None,
        household_id: str | None = None,
        inflight_key: str | None = None,
    ) -> InterpretationResultEnvelope:
        """
        Executes bounded, authenticated interpretation of the provided user text context.
        """
        prompt_version = INTERPRETATION_PROMPT_VERSION
        schema_version = INTERPRETATION_SCHEMA_VERSION
        provider_name, model_name, max_input_chars, max_candidates = (
            self._active_provider_limits()
        )
        correlation_id = uuid.uuid4().hex[:12]

        logger.info(
            "interpret_text start: corr=%s provider=%s model=%s prompt=%s schema=%s candidates=%d truncated=%s",
            correlation_id,
            provider_name,
            model_name,
            prompt_version,
            schema_version,
            len(context.candidates),
            context.retrieval_scope.truncated if context.retrieval_scope else None,
        )

        # 1. Enforce length bounds on user text and context
        if len(context.user_text) > max_input_chars:
            diag = InterpretationDiagnostics(
                provider=provider_name,
                prompt_version=prompt_version,
                schema_version=schema_version,
                model=model_name,
                duration_ms=0.0,
                correlation_id=correlation_id,
                validation_status="REJECTED",
                rejection_reason="Input text exceeds maximum allowed characters.",
            )
            return InterpretationResultEnvelope(
                outcome=None,
                is_valid=False,
                error_code="INPUT_TOO_LONG",
                error_message=f"Input text exceeds maximum limit of {max_input_chars} characters.",
                diagnostics=diag,
            )

        if len(context.candidates) > max_candidates:
            diag = InterpretationDiagnostics(
                provider=provider_name,
                prompt_version=prompt_version,
                schema_version=schema_version,
                model=model_name,
                duration_ms=0.0,
                correlation_id=correlation_id,
                validation_status="REJECTED",
                rejection_reason="Candidate list exceeds maximum allowed candidates.",
            )
            return InterpretationResultEnvelope(
                outcome=None,
                is_valid=False,
                error_code="TOO_MANY_CANDIDATES",
                error_message=f"Candidate collection exceeds maximum limit of {max_candidates} items.",
                diagnostics=diag,
            )

        # 2. Build versioned prompt messages
        messages = build_interpretation_prompt(context)

        # 3. Call adapter behind process-local admission guard
        try:
            async with self.admission_guard.acquire(
                user_key=user_id,
                household_key=household_id,
                inflight_key=inflight_key,
            ):
                gen_result = await self.adapter.generate_interpretation(messages)
            self.admission_guard.record_token_usage(gen_result.total_tokens)
        except AIInterpretationError as err:
            logger.warning(
                "interpret_text error: corr=%s provider=%s model=%s code=%s",
                correlation_id,
                provider_name,
                model_name,
                err.code,
            )
            diag = InterpretationDiagnostics(
                provider=provider_name,
                prompt_version=prompt_version,
                schema_version=schema_version,
                model=model_name,
                duration_ms=0.0,
                correlation_id=correlation_id,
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
            logger.error(
                "Unhandled error during AI interpretation: corr=%s type=%s",
                correlation_id,
                type(exc).__name__,
            )
            diag = InterpretationDiagnostics(
                provider=provider_name,
                prompt_version=prompt_version,
                schema_version=schema_version,
                model=model_name,
                duration_ms=0.0,
                correlation_id=correlation_id,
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
        try:
            _tz_check = ZoneInfo(context.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            _tz_check = ZoneInfo("UTC")
        _req_day = context.request_timestamp.astimezone(_tz_check).date()
        relative_source = context.user_text
        _auth_fallback_date = resolve_relative_date_if_unambiguous(relative_source, _req_day)
        if _auth_fallback_date is None and context.original_request_text:
            relative_source = context.original_request_text
            _auth_fallback_date = resolve_relative_date_if_unambiguous(relative_source, _req_day)

        parsed_payload, parse_error = self._parse_payload(
            gen_result.parsed_json,
            tz_name=context.timezone,
            fallback_date=_auth_fallback_date,
        )
        if parse_error or parsed_payload is None:
            logger.warning(
                "interpret_text rejected_schema: corr=%s provider=%s model=%s attempt=%d duration_ms=%.1f",
                correlation_id,
                provider_name,
                model_name,
                gen_result.attempt_count,
                gen_result.duration_ms,
            )
            diag = InterpretationDiagnostics(
                provider=provider_name,
                prompt_version=prompt_version,
                schema_version=schema_version,
                model=model_name,
                duration_ms=gen_result.duration_ms,
                attempt_count=gen_result.attempt_count,
                correlation_id=correlation_id,
                finish_reason=gen_result.finish_reason,
                prompt_tokens=gen_result.prompt_tokens,
                completion_tokens=gen_result.completion_tokens,
                thoughts_tokens=gen_result.thoughts_tokens,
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

        # 4b. Ground unambiguous relative dates authoritatively in request-local date
        _apply_authoritative_relative_date(
            parsed_payload,
            relative_source,
            context.request_timestamp,
            context.timezone,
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
            logger.warning(
                "interpret_text rejected_integrity: corr=%s provider=%s model=%s attempt=%d duration_ms=%.1f",
                correlation_id,
                provider_name,
                model_name,
                gen_result.attempt_count,
                gen_result.duration_ms,
            )
            diag = InterpretationDiagnostics(
                provider=provider_name,
                prompt_version=prompt_version,
                schema_version=schema_version,
                model=model_name,
                duration_ms=gen_result.duration_ms,
                attempt_count=gen_result.attempt_count,
                correlation_id=correlation_id,
                finish_reason=gen_result.finish_reason,
                prompt_tokens=gen_result.prompt_tokens,
                completion_tokens=gen_result.completion_tokens,
                thoughts_tokens=gen_result.thoughts_tokens,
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
        logger.info(
            "interpret_text ok: corr=%s provider=%s model=%s schema=%s attempt=%d duration_ms=%.1f "
            "prompt_tokens=%s completion_tokens=%s thoughts_tokens=%s total_tokens=%s",
            correlation_id,
            provider_name,
            model_name,
            schema_version,
            gen_result.attempt_count,
            gen_result.duration_ms,
            gen_result.prompt_tokens,
            gen_result.completion_tokens,
            gen_result.thoughts_tokens,
            gen_result.total_tokens,
        )
        diag = InterpretationDiagnostics(
            provider=provider_name,
            prompt_version=prompt_version,
            schema_version=schema_version,
            model=model_name,
            duration_ms=gen_result.duration_ms,
            attempt_count=gen_result.attempt_count,
            correlation_id=correlation_id,
            finish_reason=gen_result.finish_reason,
            prompt_tokens=gen_result.prompt_tokens,
            completion_tokens=gen_result.completion_tokens,
            thoughts_tokens=gen_result.thoughts_tokens,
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
        self,
        data: dict[str, Any],
        tz_name: str = "UTC",
        fallback_date: date | None = None,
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
                            date_for_combine = (
                                s_date
                                if s_date and str(s_date).strip().lower() not in ("", "none", "null")
                                else (fallback_date.isoformat() if fallback_date else None)
                            )
                            combined_start = _combine_date_and_time_only(
                                date_for_combine, s_start, tz_name
                            )
                            s_start = combined_start

                        raw_end = raw_op.get("scheduled_end")
                        if _is_time_only(raw_end):
                            date_for_combine = (
                                s_date
                                if s_date and str(s_date).strip().lower() not in ("", "none", "null")
                                else (fallback_date.isoformat() if fallback_date else None)
                            )
                            raw_end = _combine_date_and_time_only(
                                date_for_combine, raw_end, tz_name
                            )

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
                    elif op_type == "cancel_activity":
                        t_id = raw_op.get("target_activity_id")
                        if t_id is None or str(t_id).strip().lower() in ("", "none", "null"):
                            return None, "Operation 'cancel_activity' requires a valid 'target_activity_id'."
                        try:
                            uuid.UUID(str(t_id).strip())
                        except ValueError:
                            return None, "Operation 'cancel_activity' received invalid non-UUID 'target_activity_id' from provider."
                        # Reject explicit completion contradiction; otherwise flat provider schema
                        # irrelevant fields (clear_fields, completion_time, target_status, schedule/metadata)
                        # are explicitly dropped so cancellation never clears fields or marks completion.
                        raw_status = raw_op.get("status")
                        if raw_status is not None and str(raw_status).strip().lower() == "completed":
                            return None, "Operation 'cancel_activity' cannot specify contradictory status 'completed'."
                        cleaned_ops.append({
                            "operation": "cancel_activity",
                            "target_activity_id": t_id,
                            "reason": raw_op.get("reason") or raw_op.get("note"),
                            "evidence": raw_op.get("evidence") or [],
                        })
                    elif op_type == "update_activity":
                        t_id = raw_op.get("target_activity_id")
                        if t_id is None or str(t_id).strip().lower() in ("", "none", "null"):
                            return None, "Operation 'update_activity' requires a valid 'target_activity_id'."
                        try:
                            uuid.UUID(str(t_id).strip())
                        except ValueError:
                            return None, "Operation 'update_activity' received invalid non-UUID 'target_activity_id' from provider."
                        if raw_op.get("target_status") is not None:
                            return None, "Operation 'update_activity' does not accept 'target_status'."

                        raw_time = raw_op.get("raw_time_expression")
                        s_start = raw_op.get("scheduled_start")
                        s_date = raw_op.get("scheduled_date")
                        if _is_time_only(s_start):
                            raw_time = raw_time or str(s_start)
                            date_for_combine = (
                                s_date
                                if s_date and str(s_date).strip().lower() not in ("", "none", "null")
                                else (fallback_date.isoformat() if fallback_date else None)
                            )
                            combined_start = _combine_date_and_time_only(
                                date_for_combine, s_start, tz_name
                            )
                            s_start = combined_start

                        raw_end = raw_op.get("scheduled_end")
                        if _is_time_only(raw_end):
                            date_for_combine = (
                                s_date
                                if s_date and str(s_date).strip().lower() not in ("", "none", "null")
                                else (fallback_date.isoformat() if fallback_date else None)
                            )
                            raw_end = _combine_date_and_time_only(
                                date_for_combine, raw_end, tz_name
                            )

                        cleaned_date = s_date if s_date and s_date != "none" else None
                        cleaned_start = s_start if s_start and s_start != "none" else None
                        cleaned_end = raw_end if raw_end and raw_end != "none" else None

                        # Reject contradictory cancellation + field edits/clears in update_activity
                        if raw_op.get("status") == "cancelled":
                            has_contradictory_edits = any(
                                [
                                    bool(raw_op.get("clear_fields")),
                                    raw_op.get("title") is not None,
                                    raw_op.get("description") is not None,
                                    raw_op.get("location") is not None,
                                    cleaned_date is not None,
                                    cleaned_start is not None,
                                    cleaned_end is not None,
                                ]
                            )
                            if has_contradictory_edits:
                                return None, "Contradictory 'update_activity' payload: cannot combine status='cancelled' with field edits or clear_fields."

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
                            "status": raw_op.get("status"),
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
                    elif op_type in ("report_progress", "correct_progress", "complete_activity", "reopen_activity"):
                        t_id = raw_op.get("target_activity_id")
                        if t_id is None or str(t_id).strip().lower() in ("", "none", "null"):
                            return None, f"Operation '{op_type}' requires a valid 'target_activity_id'."
                        try:
                            uuid.UUID(str(t_id).strip())
                        except ValueError:
                            return None, f"Operation '{op_type}' received invalid non-UUID 'target_activity_id' from provider."
                        if op_type == "report_progress":
                            amount = raw_op.get("amount")
                            if amount is None:
                                return None, "Operation 'report_progress' requires 'amount'."
                            unit = raw_op.get("unit")
                            if not unit:
                                return None, "Operation 'report_progress' requires 'unit'."
                            p_kind = raw_op.get("progress_kind")
                            if not p_kind:
                                p_kind = "duration" if str(unit).lower() in ("minutes", "hours") else "count"
                            cleaned_ops.append({
                                "operation": "report_progress",
                                "target_activity_id": t_id,
                                "progress_kind": p_kind,
                                "amount": float(amount),
                                "unit": unit,
                                "occurrence_time": raw_op.get("occurrence_time"),
                                "note": raw_op.get("note"),
                                "evidence": raw_op.get("evidence") or [],
                            })
                        elif op_type == "correct_progress":
                            amount = raw_op.get("amount")
                            if amount is None:
                                return None, "Operation 'correct_progress' requires 'amount'."
                            unit = raw_op.get("unit")
                            if not unit:
                                return None, "Operation 'correct_progress' requires 'unit'."
                            cleaned_ops.append({
                                "operation": "correct_progress",
                                "target_activity_id": t_id,
                                "target_report_id": raw_op.get("target_report_id"),
                                "amount": float(amount),
                                "unit": unit,
                                "occurrence_time": raw_op.get("occurrence_time"),
                                "note": raw_op.get("note"),
                                "correction_reason": raw_op.get("correction_reason"),
                                "evidence": raw_op.get("evidence") or [],
                            })
                        elif op_type == "complete_activity":
                            cleaned_ops.append({
                                "operation": "complete_activity",
                                "target_activity_id": t_id,
                                "completion_time": raw_op.get("completion_time"),
                                "evidence": raw_op.get("evidence") or [],
                            })
                        else:
                            cleaned_ops.append({
                                "operation": "reopen_activity",
                                "target_activity_id": t_id,
                                "target_status": raw_op.get("target_status") or "planned",
                                "evidence": raw_op.get("evidence") or [],
                            })
                    else:
                        cleaned_ops.append(raw_op)

                first_raw_op = data["operations"][0] if data.get("operations") and isinstance(data["operations"][0], dict) else {}
                clean_data = {
                    "decision": "propose",
                    "assistant_message": data.get("assistant_message"),
                    "operations": cleaned_ops,
                    "activity_setting": data.get("activity_setting") or first_raw_op.get("activity_setting"),
                    "activity_category": data.get("activity_category") or first_raw_op.get("activity_category"),
                    "activity_setting_evidence": data.get("activity_setting_evidence") or first_raw_op.get("activity_setting_evidence"),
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
                # Provider schema may put query fields in query_operation or operations
                q_op = data.get("query_operation")
                if not q_op and data.get("operations"):
                    for op in data["operations"]:
                        if isinstance(op, dict) and op.get("operation") == "query_activities":
                            q_op = {
                                "operation": "query_activities",
                                "query_text": op.get("query_text"),
                                "status": op.get("status"),
                                "target_date": op.get("target_date"),
                                "unscheduled_only": bool(op.get("unscheduled_only", False)),
                                "evidence": op.get("evidence") or [],
                            }
                            break
                if not isinstance(q_op, dict):
                    return None, "'query' decision requires a valid 'query_operation' payload."
                if q_op.get("evidence") is None:
                    q_op = {**q_op, "evidence": []}
                clean_data = {
                    "decision": "query",
                    "assistant_message": data.get("assistant_message"),
                    "query_operation": q_op,
                }
                return RawQueryDecision.model_validate(clean_data), None

            elif decision == "no_action":
                reason = data.get("reason") or data.get("assistant_message") or "No action required for this request."
                raw_msg = (data.get("assistant_message") or "").strip()
                assistant_msg = raw_msg or None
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
            return None, f"Parsing exception: {exc!s}"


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
        norm_user_text = " ".join(user_text.lower().split()).rstrip(".,!?;:")

        def _quote_in_text(quote: str) -> bool:
            q = " ".join(quote.lower().split()).rstrip(".,!?;:")
            return bool(q) and q in norm_user_text

        if isinstance(payload, RawProposeDecision):
            for op in payload.operations:
                if (
                    isinstance(
                        op,
                        (
                            RawProposedUpdateActivity,
                            RawProposedCancelActivity,
                            RawProposedReportProgress,
                            RawProposedCorrectProgress,
                            RawProposedCompleteActivity,
                            RawProposedReopenActivity,
                        ),
                    )
                    and op.target_activity_id not in valid_candidate_ids
                ):
                    return (
                        f"Model referenced candidate ID '{op.target_activity_id}' "
                        f"which was not in supplied candidates."
                    )
                # Verify evidence quotes
                for ev in op.evidence:
                    if not _quote_in_text(ev.quote):
                        return f"Evidence quote '{ev.quote}' not found in user input text."

        elif isinstance(payload, RawClarifyDecision):
            for cid in payload.candidate_activity_ids:
                if cid not in valid_candidate_ids:
                    return f"Clarification referenced candidate ID '{cid}' not in supplied candidates."

        elif isinstance(payload, RawQueryDecision):
            payload.query_operation.evidence = [
                ev for ev in payload.query_operation.evidence if _quote_in_text(ev.quote)
            ]

        return None
