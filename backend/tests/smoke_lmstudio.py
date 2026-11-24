"""
Bounded live smoke evaluation script for LM Studio (Phase 2B.2).
Only executes if LM Studio is reachable and LMSTUDIO_API_KEY is configured.
"""

import asyncio
from datetime import datetime, timezone
import json
import os
import sys

from app.ai.adapter import LMStudioAdapter
from app.ai.schemas import InterpretationContextEnvelope
from app.ai.service import InterpretationService
from app.core.config import settings


TEST_CASES = [
    "Add a walk tomorrow at seven in the morning.",
    "Do not cancel my walk.",
    "What activities do I have tomorrow?",
    "I might go for a walk tomorrow.",
    "Move it to eight.",
]


async def run_live_smoke():
    print("--- BreatheWise Phase 2B.2 LM Studio Live Smoke Check ---")
    print(f"Provider URL: {settings.LMSTUDIO_BASE_URL}")
    print(f"Model ID: {settings.LMSTUDIO_MODEL}")
    
    api_key = settings.LMSTUDIO_API_KEY.get_secret_value()
    if not api_key:
        print("\n[BLOCKED] LMSTUDIO_API_KEY is not configured in backend/.env.")
        print("To enable live smoke evaluation, populate LMSTUDIO_API_KEY with your LM Studio server token.")
        sys.exit(2)

    service = InterpretationService()
    now = datetime(2026, 11, 24, 14, 30, 0, tzinfo=timezone.utc)
    tz = "Asia/Kolkata"

    for i, user_text in enumerate(TEST_CASES, 1):
        print(f"\nCase {i}: \"{user_text}\"")
        context = InterpretationContextEnvelope(
            user_text=user_text,
            timezone=tz,
            request_timestamp=now,
            candidates=[],
        )
        try:
            res = await service.interpret_text(context)
            print(f"  Valid: {res.is_valid}")
            print(f"  Error Code: {res.error_code}")
            print(f"  Duration: {res.diagnostics.duration_ms:.1f}ms")
            if res.outcome:
                print(f"  Decision: {res.outcome.decision}")
                print(f"  Outcome: {res.outcome.model_dump_json(exclude_none=True)}")
        except Exception as e:
            print(f"  Unexpected exception: {type(e).__name__}: {str(e)}")


if __name__ == "__main__":
    asyncio.run(run_live_smoke())
