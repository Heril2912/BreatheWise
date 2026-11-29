"""
Bounded synthetic live smoke check for Gemini Developer API integration.
Only executes when GEMINI_API_KEY is privately configured in backend/.env.
Never prints or logs API keys.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from app.ai.guardrails import is_placeholder_secret
from app.ai.schemas import InterpretationContextEnvelope
from app.ai.service import InterpretationService
from app.core.config import settings


async def main() -> int:
    print(f"Configured provider: {settings.LLM_PROVIDER}")
    print(f"Configured model: {settings.GEMINI_MODEL}")
    print(f"Configured thinking_level: {settings.GEMINI_THINKING_LEVEL}")

    api_key = settings.GEMINI_API_KEY.get_secret_value()
    if is_placeholder_secret(api_key):
        print(
            "\n[PENDING] GEMINI_API_KEY is not configured in backend/.env.\n"
            "Add your private Google AI Studio key to backend/.env and re-run."
        )
        return 2

    service = InterpretationService()
    try:
        ctx = InterpretationContextEnvelope(
            user_text="Schedule an outdoor morning walk tomorrow at 8 am",
            timezone="Asia/Kolkata",
            request_timestamp=datetime.now(UTC),
            candidates=[],
        )
        res = await service.interpret_text(ctx)
        print(
            f"Valid: {res.is_valid} | Error: {res.error_code} | "
            f"Duration: {res.diagnostics.duration_ms:.1f}ms | "
            f"Attempts: {res.diagnostics.attempt_count} | "
            f"Tokens (prompt/out/thoughts/total): "
            f"{res.diagnostics.prompt_tokens}/{res.diagnostics.completion_tokens}/"
            f"{res.diagnostics.thoughts_tokens}/{res.diagnostics.total_tokens}"
        )
        if res.outcome is not None:
            print(f"Decision: {res.outcome.decision}")
        return 0 if res.is_valid else 1
    finally:
        await service.aclose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
