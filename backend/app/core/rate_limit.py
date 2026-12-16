"""Process-local sliding-window rate limiter & proxy-aware client IP extraction.

Important operational limitation:
Rate limit buckets are stored in process memory per ASGI worker process. In multi-worker
or multi-instance deployments, enforce global rate limits at the reverse proxy, API
gateway, or via a shared Redis store.
"""

from __future__ import annotations

import ipaddress
import time
from collections import defaultdict, deque

from fastapi import Request

from app.core.exceptions import RateLimitError


def extract_client_ip(request: Request, *, trust_proxy_headers: bool) -> str:
    """Resolve caller IP safely, trusting X-Forwarded-For only behind a trusted proxy."""
    if trust_proxy_headers:
        forwarded = request.headers.get("X-Forwarded-For") or request.headers.get("X-Real-IP")
        if forwarded:
            candidate = forwarded.split(",")[0].strip()[:64]
            try:
                ipaddress.ip_address(candidate)
                return candidate
            except ValueError:
                pass
    if request.client and request.client.host:
        return request.client.host[:64]
    return "unknown"


class SlidingWindowRateLimiter:
    """Thread/async-loop-safe process-local sliding-window limiter keyed by `(scope, client_ip)`."""

    def __init__(self, *, window_seconds: float = 60.0) -> None:
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(
        self,
        *,
        scope: str,
        client_key: str,
        max_attempts: int,
        detail: str = "Too many authentication requests. Please wait and try again.",
    ) -> None:
        """Enforce max attempts within sliding window without revealing account state."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket_key = f"{scope}:{client_key}"
        bucket = self._buckets[bucket_key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= max_attempts:
            oldest = bucket[0]
            retry_after = max(1, int((oldest + self.window_seconds) - now) + 1)
            raise RateLimitError(detail=detail, retry_after=retry_after)

        bucket.append(now)
