"""
Assistant Speech Formatting Service (Phase 5B.1).

Converts validated assistant responses and workflow outcomes into concise, speakable
text and structured metadata for the Kokoro TTS service.

Core Principles:
- Factual and Grounded: Only speaks validated domain facts, never raw model hallucinations.
- State-Accurate:
  - Before commit: States "ready for review" or "suggested". Never says "saved", "completed",
    "updated", or "cancelled" as an accomplished fact.
  - After commit: Only describes the actual committed domain operation.
  - Replayed applies: Mentions that the outcome was already applied.
  - Rejected: Explicitly states proposal was rejected and no changes were saved.
- Privacy & Safety: Never speaks internal IDs, UUIDs, DB versions, or sensitive data.
- Speakable Values:
  - Formats times with explicit AM/PM in the household timezone.
  - Unscheduled and date-only activities do not invent times.
  - Quantities formatted with singular/plural units.
  - Respects the 500-character synthesis limit safely (never cuts off words mid-sentence).
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field

from app.ai.schemas import (
    ActivityQueryMatch,
    AssistantClarifyResponse,
    AssistantErrorResponse,
    AssistantNoActionResponse,
    AssistantProposeResponse,
    AssistantQueryResponse,
    CancelActivityPreview,
    CompleteActivityPreview,
    CorrectProgressPreview,
    CreateActivityPreview,
    ProposalApplyResponse,
    ProposalPreviewResult,
    ProposalRejectResponse,
    ReopenActivityPreview,
    ReportProgressPreview,
    ScheduleTypeEnum,
    SpeechMetadata,
    UpdateActivityPreview,
    ValidatedPreviewOperation,
)

logger = logging.getLogger(__name__)

# Maximum characters allowed for Kokoro TTS synthesis request
MAX_SPEECH_TEXT_LENGTH = 500

# FormattedSpeech alias for SpeechMetadata
FormattedSpeech = SpeechMetadata


def sanitize_speech_text(text: str) -> str:
    """
    Sanitizes text for speech synthesis:
    - Removes markdown syntax (bold, italics, backticks, bullet symbols).
    - Replaces internal underscores or slashes.
    - Normalizes whitespace.
    """
    if not text:
        return ""
    # Strip markdown bold/italic asterisks and underscores
    s = re.sub(r"[*_~`#]", "", text)
    # Replace markdown bullet dashes at beginning of lines
    s = re.sub(r"^\s*[-+*]\s+", "", s, flags=re.MULTILINE)
    # Normalize multiple whitespace and newlines
    s = re.sub(r"\s+", " ", s).strip()
    return s


def truncate_safely(text: str, limit: int = MAX_SPEECH_TEXT_LENGTH) -> str:
    """
    Truncates text to limit characters without cutting off in the middle of a word or sentence.
    """
    text = text.strip()
    if len(text) <= limit:
        return text
    # Cut back to last space or punctuation before limit - 3
    truncated = text[: limit - 3]
    last_space = max(truncated.rfind(" "), truncated.rfind(". "), truncated.rfind(", "))
    if last_space > limit // 2:
        truncated = truncated[:last_space].rstrip(" ,.;:")
    return truncated + "..."


def get_tz(tz_name: str | None) -> ZoneInfo:
    """Safely retrieves a ZoneInfo instance or falls back to UTC."""
    if not tz_name:
        return ZoneInfo("UTC")
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def format_speakable_time(dt: datetime, tz_name: str | None = None) -> str:
    """
    Converts a datetime into speakable time with explicit AM/PM like '7:00 AM' or '3:30 PM'.
    If dt is naive (no tzinfo), it represents the local time in tz_name directly.
    """
    tz = get_tz(tz_name)
    local_dt = dt.astimezone(tz) if dt.tzinfo else dt.replace(tzinfo=tz)
    minute_str = f":{local_dt.minute:02d}"
    hour = local_dt.strftime("%I").lstrip("0") or "12"
    am_pm = local_dt.strftime("%p")
    return f"{hour}{minute_str} {am_pm}"


def format_speakable_date(d: date | datetime, tz_name: str | None = None) -> str:
    """
    Formats a date unambiguously into speakable format like 'Friday, November 28'.
    If d is a naive datetime, it represents the local time in tz_name directly.
    """
    if isinstance(d, datetime):
        tz = get_tz(tz_name)
        local_dt = d.astimezone(tz) if d.tzinfo else d.replace(tzinfo=tz)
        target_date = local_dt.date()
    else:
        target_date = d
    return target_date.strftime("%A, %B %-d")


def format_quantity(amount: float, unit: str) -> str:
    """
    Formats quantities with proper singular / plural units.
    """
    # Round clean floats
    amt_str = f"{amount:.2f}".rstrip("0").rstrip(".") if amount % 1 != 0 else str(int(amount))
    unit_lower = unit.lower().strip()

    if amt_str == "1":
        if unit_lower.endswith("s") and not unit_lower.endswith("ss"):
            unit_lower = unit_lower[:-1]
    else:
        if not unit_lower.endswith("s"):
            unit_lower = unit_lower + "s"
    return f"{amt_str} {unit_lower}"


class SpeechFormatter:
    """
    Deterministic factual formatter producing concise, speakable text from validated response objects.
    """

    @classmethod
    def format_proposal(
        cls,
        proposal: AssistantProposeResponse | ProposalPreviewResult,
        tz_name: str | None = None,
    ) -> FormattedSpeech | None:
        """
        Formats a pending proposal preview into speakable text.
        Guarantees: Always says 'ready for review' or 'suggested', NEVER 'saved' or 'completed'.
        """
        op: ValidatedPreviewOperation = proposal.operation
        speech_text = ""

        if isinstance(op, CreateActivityPreview):
            title = sanitize_speech_text(op.title)
            if op.scheduled_start:
                time_str = format_speakable_time(op.scheduled_start, tz_name)
                date_str = format_speakable_date(op.scheduled_start, tz_name)
                speech_text = f"Your new activity, {title}, is scheduled for {date_str} at {time_str}. It is ready for your review and has not been saved."
            elif op.scheduled_date:
                date_str = format_speakable_date(op.scheduled_date, tz_name)
                speech_text = f"Your new activity, {title}, is planned for {date_str}. It is ready for your review and has not been saved."
            else:
                speech_text = f"Your unscheduled activity, {title}, is ready for your review and has not been saved."

        elif isinstance(op, UpdateActivityPreview):
            # Inspect changes
            changes = op.proposed_changes or {}
            title = sanitize_speech_text(str(changes.get("title") or op.before_state.get("title") or "the activity"))
            details: list[str] = []

            if "scheduled_start" in changes and changes["scheduled_start"]:
                try:
                    dt = datetime.fromisoformat(changes["scheduled_start"])
                    details.append(f"to {format_speakable_date(dt, tz_name)} at {format_speakable_time(dt, tz_name)}")
                except Exception:
                    pass
            elif "scheduled_date" in changes and changes["scheduled_date"]:
                try:
                    d = date.fromisoformat(changes["scheduled_date"])
                    details.append(f"to {format_speakable_date(d, tz_name)}")
                except Exception:
                    pass

            if "title" in changes:
                details.append(f"with new title {title}")

            detail_clause = f" {' '.join(details)}" if details else ""
            speech_text = f"Proposed updates to {title}{detail_clause} are ready for review. No changes have been saved yet."

        env_review = getattr(proposal, "environmental_review", None)
        if env_review is not None and speech_text:
            status_val = getattr(env_review, "status", None)
            status_str = status_val.value if hasattr(status_val, "value") else str(status_val)
            if status_str != "not_needed":
                if getattr(env_review, "requires_explicit_review", False):
                    speech_text += " Air quality review is recommended before saving."
                elif status_str in ("invalid_or_missing_data", "insufficient_context"):
                    speech_text += " Air quality forecast is currently unavailable."

        elif isinstance(op, ReportProgressPreview):
            title = sanitize_speech_text(op.activity_title)
            qty = format_quantity(op.amount, op.unit.value if hasattr(op.unit, "value") else str(op.unit))
            speech_text = f"Reporting {qty} on {title} is ready for review. This progress entry has not been saved yet."

        elif isinstance(op, CorrectProgressPreview):
            title = sanitize_speech_text(op.activity_title)
            orig_qty = format_quantity(op.original_amount, op.unit.value if hasattr(op.unit, "value") else str(op.unit))
            new_qty = format_quantity(op.corrected_amount, op.unit.value if hasattr(op.unit, "value") else str(op.unit))
            speech_text = f"Correcting progress on {title} from {orig_qty} to {new_qty} is ready for review. It has not been saved yet."

        elif isinstance(op, CompleteActivityPreview):
            title = sanitize_speech_text(op.activity_title)
            speech_text = f"Marking {title} as completed is ready for your review. It has not been saved yet."

        elif isinstance(op, ReopenActivityPreview):
            title = sanitize_speech_text(op.activity_title)
            speech_text = f"Reopening {title} is ready for your review. It has not been saved yet."

        elif isinstance(op, CancelActivityPreview):
            title = sanitize_speech_text(op.activity_title)
            speech_text = f"Cancelling {title} is ready for your review. No changes have been saved yet."

        ref_id = str(proposal.proposal_id) if hasattr(proposal, "proposal_id") else None
        return FormattedSpeech(
            text=truncate_safely(speech_text),
            voice="af_heart",
            speed=1.0,
            response_kind="proposal_preview",
            reference_id=ref_id,
        )

    @classmethod
    def format_clarification(
        cls,
        clarification: AssistantClarifyResponse,
    ) -> FormattedSpeech:
        """
        Formats an assistant clarification question into speakable text.
        """
        question = sanitize_speech_text(clarification.question)
        ref_id = str(clarification.clarification_id) if clarification.clarification_id else (
            str(clarification.workflow_id) if clarification.workflow_id else None
        )
        return FormattedSpeech(
            text=truncate_safely(question),
            voice="af_heart",
            speed=1.0,
            response_kind="clarify",
            reference_id=ref_id,
        )

    @classmethod
    def format_query(
        cls,
        query: AssistantQueryResponse,
        tz_name: str | None = None,
    ) -> FormattedSpeech:
        """
        Formats read-only query results. Summarizes counts and speakable items concisely.
        """
        total = query.total_matches
        if total == 0:
            text = "No activities matched your query in this household."
        elif total == 1:
            match = query.matching_activities[0]
            title = sanitize_speech_text(match.title)
            if match.scheduled_start:
                when = f"at {format_speakable_time(match.scheduled_start, tz_name)} on {format_speakable_date(match.scheduled_start, tz_name)}"
            elif match.scheduled_date:
                when = f"on {format_speakable_date(match.scheduled_date, tz_name)}"
            else:
                when = "unscheduled"
            text = f"Found one matching activity: {title}, {when}."
        else:
            # Multi-match: speak count and mention first few titles
            titles = [sanitize_speech_text(m.title) for m in query.matching_activities[:3]]
            titles_str = ", ".join(titles)
            if total > 3:
                text = f"Found {total} matching activities, including {titles_str}."
            else:
                text = f"Found {total} matching activities: {titles_str}."

        return FormattedSpeech(
            text=truncate_safely(text),
            voice="af_heart",
            speed=1.0,
            response_kind="query_result",
            reference_id=None,
        )

    @classmethod
    def format_no_action(
        cls,
        no_action: AssistantNoActionResponse,
    ) -> FormattedSpeech:
        """
        Formats a no-action response or polite unsupported explanation.
        """
        msg = no_action.assistant_message or no_action.reason
        text = sanitize_speech_text(msg)
        if not text:
            text = "I took no action on that request."
        return FormattedSpeech(
            text=truncate_safely(text),
            voice="af_heart",
            speed=1.0,
            response_kind="no_action",
            reference_id=None,
        )

    @classmethod
    def format_error(
        cls,
        error: AssistantErrorResponse,
    ) -> FormattedSpeech:
        """
        Formats an error into safe user-facing speech.
        """
        text = sanitize_speech_text(error.message)
        return FormattedSpeech(
            text=truncate_safely(text),
            voice="af_heart",
            speed=1.0,
            response_kind="error",
            reference_id=None,
        )

    @classmethod
    def format_apply_outcome(
        cls,
        outcome: ProposalApplyResponse,
        activity_title: str | None = None,
        operation: str | None = None,
    ) -> FormattedSpeech:
        """
        Formats an authoritative committed apply outcome.
        Distinguishes replayed applies and specific committed operations.
        """
        title = sanitize_speech_text(activity_title) if activity_title else "your activity"

        if outcome.is_replayed:
            if outcome.is_purged:
                text = "This proposal was already applied previously, but the activity was purged under the retention policy."
            else:
                text = f"This proposal was already applied. Showing the committed outcome for {title}."
        else:
            op_name = (operation or "").lower()
            if "create" in op_name:
                text = f"Saved. {title} has been created."
            elif "report_progress" in op_name:
                text = f"Saved. Progress on {title} has been recorded."
            elif "correct_progress" in op_name:
                text = f"Saved. Progress on {title} has been corrected."
            elif "complete" in op_name:
                text = f"Saved. {title} has been marked complete."
            elif "reopen" in op_name:
                text = f"Saved. {title} has been reopened."
            elif "update" in op_name:
                text = f"Saved. {title} has been updated."
            elif "cancel" in op_name:
                text = f"Cancelled {title}."
            else:
                text = f"Proposal applied and saved for {title}."

        return FormattedSpeech(
            text=truncate_safely(text),
            voice="af_heart",
            speed=1.0,
            response_kind="proposal_applied",
            reference_id=str(outcome.proposal_id),
        )

    @classmethod
    def format_reject_outcome(
        cls,
        outcome: ProposalRejectResponse,
    ) -> FormattedSpeech:
        """
        Formats a proposal rejection outcome.
        """
        text = "The proposal was rejected and discarded. No activity changes were saved."
        return FormattedSpeech(
            text=truncate_safely(text),
            voice="af_heart",
            speed=1.0,
            response_kind="proposal_rejected",
            reference_id=str(outcome.proposal_id),
        )
