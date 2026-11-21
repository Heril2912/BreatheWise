import time
from collections import defaultdict
from threading import Lock


class RateLimiter:
    """Thread-safe sliding window in-memory rate limiter."""

    def __init__(self, max_requests: int = 10, window_seconds: int = 300):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._records: dict[str, list[float]] = defaultdict(list)
        self._lock = Lock()

    def is_allowed(self, key: str) -> bool:
        now = time.time()
        cutoff = now - self.window_seconds
        with self._lock:
            timestamps = self._records[key]
            # Prune old timestamps
            self._records[key] = [t for t in timestamps if t > cutoff]
            if len(self._records[key]) >= self.max_requests:
                return False
            self._records[key].append(now)
            return True

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._records.clear()
            else:
                self._records.pop(key, None)


# Default rate limiters for auth endpoints
auth_rate_limiter = RateLimiter(max_requests=10, window_seconds=60)
recovery_rate_limiter = RateLimiter(max_requests=5, window_seconds=300)
