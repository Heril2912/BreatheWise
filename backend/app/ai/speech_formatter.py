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
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.ai.schemas import (
    AssistantClarifyResponse,
    AssistantEnvironmentalReadResponse,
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


_ENV_CATEGORY_TEMPLATES: dict[str, str] = {
    "good": "Air quality {prep} {subject} is forecast to be good.",
    "moderate": "Air quality {prep} {subject} is forecast to be moderate.",
    "unhealthy_for_sensitive_groups": (
        "Air quality {prep} {subject} may be unhealthy for sensitive groups. "
        "If you're sensitive to air pollution, consider an indoor activity."
    ),
    "unhealthy": (
        "Air quality {prep} {subject} is forecast to be unhealthy. "
        "Consider moving your activity indoors."
    ),
    "very_unhealthy": (
        "Air quality {prep} {subject} is forecast to be very unhealthy. "
        "Avoid outdoor exercise and consider an indoor alternative."
    ),
    "hazardous": (
        "Air quality {prep} {subject} is forecast to be hazardous. "
        "Avoid going outside if possible."
    ),
}


def _build_activity_time_subject(
    *,
    activity_title: str | None = None,
    scheduled_start: datetime | None = None,
    scheduled_date: date | None = None,
    tz_name: str | None = None,
    now: datetime | None = None,
) -> str:
    """Build a concise, bounded activity + relative date/time phrase in tz_name."""
    title = sanitize_speech_text(activity_title) if activity_title else "activity"
    base = f"your {title.lower()}" if not title.lower().startswith("your ") else title.lower()
    try:
        tz = ZoneInfo(tz_name) if tz_name else UTC
    except (ZoneInfoNotFoundError, ValueError):
        tz = UTC

    ref_now = (now or datetime.now(UTC)).astimezone(tz)
    today = ref_now.date()
    tomorrow = today + timedelta(days=1)

    if scheduled_start is not None:
        local_dt = scheduled_start.replace(tzinfo=tz) if scheduled_start.tzinfo is None else scheduled_start.astimezone(tz)
        d = local_dt.date()
        hr = local_dt.hour
        tod = "morning" if hr < 12 else ("afternoon" if hr < 17 else ("evening" if hr < 20 else "tonight"))
        if d == today:
            return f"{base} tonight" if tod == "tonight" else f"{base} this {tod}"
        if d == tomorrow:
            return f"{base} tomorrow {tod}" if tod != "tonight" else f"{base} tomorrow night"
        return f"{base} on {local_dt.strftime('%B')} {local_dt.day}"

    if scheduled_date is not None:
        if scheduled_date == today:
            return f"{base} today"
        if scheduled_date == tomorrow:
            return f"{base} tomorrow"
        return f"{base} on {scheduled_date.strftime('%B')} {scheduled_date.day}"

    return base


class SpeechFormatter:
    """
    Deterministic factual formatter producing concise, speakable text from validated response objects.
    """

    @classmethod
    def format_environmental_speech_summary(
        cls,
        env_review: object,
        *,
        activity_title: str | None = None,
        scheduled_start: datetime | None = None,
        scheduled_date: date | None = None,
        tz_name: str | None = None,
        now: datetime | None = None,
    ) -> str | None:
        """Deterministically map a validated environmental result to concise speech."""
        if env_review is None:
            return None
        status_val = getattr(env_review, "status", None)
        status_str = status_val.value if hasattr(status_val, "value") else str(status_val or "")
        if status_str == "not_needed":
            return None

        subject = _build_activity_time_subject(
            activity_title=activity_title,
            scheduled_start=scheduled_start,
            scheduled_date=scheduled_date,
            tz_name=tz_name,
            now=now,
        )
        if status_str in ("invalid_or_missing_data", "insufficient_context", "stale"):
            return f"I couldn't check the air quality for {subject}."

        cat_val = getattr(env_review, "official_category", None)
        cat_str = cat_val.value if hasattr(cat_val, "value") else (str(cat_val) if cat_val else "")
        template = _ENV_CATEGORY_TEMPLATES.get(cat_str)
        if not template:
            return None

        offset = getattr(env_review, "sample_offset_minutes", None)
        tp_val = getattr(env_review, "time_precision", None)
        tp_str = tp_val.value if hasattr(tp_val, "value") else str(tp_val or "")
        prep = "during" if (tp_str == "known_interval" and not offset) else "around"
        return template.format(prep=prep, subject=subject)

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

            if changes.get("scheduled_start"):
                try:
                    dt = datetime.fromisoformat(changes["scheduled_start"])
                    details.append(f"to {format_speakable_date(dt, tz_name)} at {format_speakable_time(dt, tz_name)}")
                except Exception:
                    pass
            elif changes.get("scheduled_date"):
                try:
                    d = date.fromisoformat(changes["scheduled_date"])
                    details.append(f"to {format_speakable_date(d, tz_name)}")
                except Exception:
                    pass

            if "title" in changes:
                details.append(f"with new title {title}")

            detail_clause = f" {' '.join(details)}" if details else ""
            speech_text = f"Proposed updates to {title}{detail_clause} are ready for review. No changes have been saved yet."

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

        env_review = getattr(proposal, "environmental_review", None)
        if env_review is not None and speech_text:
            status_val = getattr(env_review, "status", None)
            status_str = status_val.value if hasattr(status_val, "value") else str(status_val)
            if status_str != "not_needed" and getattr(env_review, "requires_explicit_review", False):
                s_title = getattr(op, "title", None) or getattr(op, "activity_title", None)
                s_start = getattr(op, "scheduled_start", None)
                s_date = getattr(op, "scheduled_date", None)
                summary = cls.format_environmental_speech_summary(
                    env_review,
                    activity_title=s_title,
                    scheduled_start=s_start,
                    scheduled_date=s_date,
                    tz_name=tz_name,
                )
                if summary:
                    speech_text = f"{summary} Keep the original plan?"
                else:
                    speech_text += " Air quality review is recommended before saving."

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
    def format_environmental_read(
        cls,
        env_read: AssistantEnvironmentalReadResponse,
    ) -> FormattedSpeech:
        """Concise, honest spoken summary for read-only environmental questions."""
        if not env_read.aqi_available and not env_read.weather_available:
            text = "I couldn't check the air quality forecast right now."
        elif env_read.aqi_available and env_read.official_category:
            cat = env_read.official_category.lower()
            if cat == "hazardous":
                text = "Forecast air quality is hazardous. Avoid going outside."
            elif cat == "very_unhealthy":
                text = "Forecast air quality could be very unhealthy. Consider moving activities indoors."
            elif cat == "unhealthy":
                text = "Forecast air quality could be unhealthy."
            elif cat == "unhealthy_for_sensitive_groups":
                text = "Forecast air quality may be unhealthy for sensitive groups."
            elif cat == "moderate":
                text = "Forecast air quality is moderate."
            elif cat == "good":
                text = "Forecast air quality is good."
            else:
                text = sanitize_speech_text(env_read.assistant_message)
        else:
            text = sanitize_speech_text(env_read.assistant_message)

        return FormattedSpeech(
            text=truncate_safely(text),
            voice="af_heart",
            speed=1.0,
            response_kind="environmental_read",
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
        env_review: object | None = None,
        tz_name: str | None = None,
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

            if env_review is not None and getattr(env_review, "requires_explicit_review", False):
                summary = cls.format_environmental_speech_summary(
                    env_review,
                    activity_title=activity_title,
                    tz_name=tz_name,
                )
                if summary:
                    text = f"{text} {summary}"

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
