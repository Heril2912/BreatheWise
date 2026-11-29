"""
Process-local admission control, rate limiting, and daily budget guards for AI inference.

Note: Enforcement in this module is strictly process-local (in-memory within a single
backend worker process). Multi-worker or multi-instance deployments require shared
PostgreSQL atomic accounting before claiming a global cap.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from app.ai.exceptions import (
    ProviderBudgetExceededError,
    ProviderBusyError,
)
from app.core.config import Settings, settings

_OBVIOUS_PLACEHOLDERS = {
    "",
    "replace_privately_in_backend_only",
    "your_gemini_api_key_here",
    "your_lmstudio_api_token_here",
    "changeme",
    "replace_me",
    "placeholder",
    "none",
    "null",
    "test",
    "xxx",
}


def is_placeholder_secret(value: str | None) -> bool:
    """Returns True if a secret value is empty, whitespace, or an obvious placeholder."""
    if not value:
        return True
    cleaned = value.strip()
    if not cleaned:
        return True
    lowered = cleaned.lower()
    if lowered in _OBVIOUS_PLACEHOLDERS:
        return True
    return lowered.startswith(("replace_", "your_", "<your", "insert_"))


class AIAdmissionGuard:
    """
    Process-local admission guard enforcing:
    1. Duplicate in-flight turn/submission rejection.
    2. Authenticated per-user and per-household 60-second rate limits.
    3. Daily UTC application request and token budgets.
    4. Bounded concurrent provider calls via asyncio.Semaphore.
    """

    def __init__(self, config: Settings | None = None) -> None:
        self.config = config or settings
        self._semaphore = asyncio.Semaphore(max(1, self.config.AI_MAX_CONCURRENT_REQUESTS))
        self._inflight_keys: set[str] = set()
        self._user_windows: dict[str, deque[float]] = {}
        self._household_windows: dict[str, deque[float]] = {}
        self._budget_day: str = self._current_utc_day()
        self._daily_requests: int = 0
        self._daily_tokens: int = 0

    @staticmethod
    def _current_utc_day() -> str:
        return datetime.now(UTC).strftime("%Y-%m-%d")

    def _rollover_day_if_needed(self) -> None:
        today = self._current_utc_day()
        if today != self._budget_day:
            self._budget_day = today
            self._daily_requests = 0
            self._daily_tokens = 0

    @staticmethod
    def _prune_window(window: deque[float], now_mono: float) -> None:
        cutoff = now_mono - 60.0
        while window and window[0] < cutoff:
            window.popleft()

    def check_and_reserve(
        self,
        *,
        user_key: str | None = None,
        household_key: str | None = None,
        inflight_key: str | None = None,
    ) -> None:
        """
        Validates admission limits before starting provider inference.
        Must NOT be called while holding a database lock/transaction.
        """
        self._rollover_day_if_needed()

        if inflight_key and inflight_key in self._inflight_keys:
            raise ProviderBusyError(
                "A request for this turn is already in progress. Please wait a moment."
            )

        if self._daily_requests >= self.config.AI_DAILY_REQUEST_BUDGET:
            raise ProviderBudgetExceededError(
                "Daily AI request budget has been reached. You can continue using the manual planner."
            )
        if self._daily_tokens >= self.config.AI_DAILY_TOKEN_BUDGET:
            raise ProviderBudgetExceededError(
                "Daily AI token budget has been reached. You can continue using the manual planner."
            )

        now_mono = time.monotonic()

        if user_key:
            u_win = self._user_windows.setdefault(user_key, deque())
            self._prune_window(u_win, now_mono)
            if len(u_win) >= self.config.AI_USER_REQUESTS_PER_MINUTE:
                raise ProviderBudgetExceededError(
                    "Too many AI requests in a short time. Please wait a moment and try again."
                )

        if household_key:
            h_win = self._household_windows.setdefault(household_key, deque())
            self._prune_window(h_win, now_mono)
            if len(h_win) >= self.config.AI_HOUSEHOLD_REQUESTS_PER_MINUTE:
                raise ProviderBudgetExceededError(
                    "Household AI request rate limit reached. Please wait a moment and try again."
                )

        # Reserve slots
        self._daily_requests += 1
        if user_key:
            self._user_windows[user_key].append(now_mono)
        if household_key:
            self._household_windows[household_key].append(now_mono)
        if inflight_key:
            self._inflight_keys.add(inflight_key)

    def record_token_usage(self, total_tokens: int | None) -> None:
        """Records reported token usage against the process-local daily token budget."""
        if total_tokens is not None and total_tokens > 0:
            self._rollover_day_if_needed()
            self._daily_tokens += int(total_tokens)

    def release_inflight(self, inflight_key: str | None) -> None:
        if inflight_key:
            self._inflight_keys.discard(inflight_key)

    @asynccontextmanager
    async def acquire(
        self,
        *,
        user_key: str | None = None,
        household_key: str | None = None,
        inflight_key: str | None = None,
    ) -> AsyncIterator[None]:
        self.check_and_reserve(
            user_key=user_key,
            household_key=household_key,
            inflight_key=inflight_key,
        )
        acquired = False
        try:
            try:
                await asyncio.wait_for(
                    self._semaphore.acquire(),
                    timeout=self.config.AI_MAX_QUEUE_WAIT_SECONDS,
                )
                acquired = True
            except TimeoutError as exc:
                raise ProviderBusyError(
                    "AI assistant is currently at capacity. Please try again shortly."
                ) from exc
            yield
        finally:
            if acquired:
                self._semaphore.release()
            self.release_inflight(inflight_key)
