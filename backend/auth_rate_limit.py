"""
FloodCanTho Authentication API Rate Limiting.

Version: 1.0

Responsibilities:
- Limit authentication requests by client IP.
- Apply endpoint-specific rate limit policies.
- Use a sliding time window.
- Protect shared state against concurrent access.
- Bound memory usage.
- Return HTTP 429 with Retry-After.

Deployment limitation:
This in-memory limiter is process-local.
A shared rate-limit store is required when deploying
multiple backend workers or replicas.
"""

import math
import time

from collections import deque
from dataclasses import dataclass
from threading import Lock
from ipaddress import ip_address
from typing import Callable

from fastapi import (
    Request,
    HTTPException,
    status,
)

from backend.auth_dependencies import (
    AUTH_ERROR_HEADERS,
)


# ==================================================
# 01. RATE LIMIT CONFIGURATION
# ==================================================

MAX_TRACKED_KEYS = 20000

CLEANUP_INTERVAL_SECONDS = 60


@dataclass(frozen=True)
class RateLimitPolicy:

    max_requests: int

    window_seconds: int

    def __post_init__(self):

        if (
            type(self.max_requests) is not int
            or self.max_requests <= 0
        ):

            raise ValueError(
                "Invalid maximum request count."
            )

        if (
            type(self.window_seconds) is not int
            or self.window_seconds <= 0
        ):

            raise ValueError(
                "Invalid rate limit window."
            )


AUTH_RATE_LIMIT_POLICIES = {

    "register": RateLimitPolicy(5, 900),

    "login": RateLimitPolicy(10, 300),

    "verify_email": RateLimitPolicy(10, 300),

    "resend_verification": RateLimitPolicy(3, 900),

    "forgot_password": RateLimitPolicy(3, 900),

    "reset_password": RateLimitPolicy(5, 900),

    "change_password": RateLimitPolicy(5, 900),

    "google_challenge": RateLimitPolicy(20, 300),

    "google_login": RateLimitPolicy(10, 300),

}


# ==================================================
# 02. RATE LIMIT RESULTS
# ==================================================

@dataclass(frozen=True)
class RateLimitResult:

    allowed: bool

    limit: int

    remaining: int

    retry_after: int


@dataclass
class RateLimitBucket:

    timestamps: deque[float]

    policy: RateLimitPolicy


# ==================================================
# 03. SLIDING WINDOW RATE LIMITER
# ==================================================

class SlidingWindowRateLimiter:

    def __init__(
        self,
        max_keys: int = MAX_TRACKED_KEYS,
        clock: Callable[[], float] = time.monotonic,
    ):

        if type(max_keys) is not int or max_keys <= 0:

            raise ValueError(
                "Invalid maximum tracked keys."
            )

        self._max_keys = max_keys

        self._clock = clock

        self._lock = Lock()

        self._buckets: dict[
            tuple[str, str],
            RateLimitBucket
        ] = {}

        self._last_cleanup = self._clock()


    # ==============================================
    # 04. REMOVE EXPIRED TIMESTAMPS
    # ==============================================

    @staticmethod
    def _prune_bucket(
        bucket: RateLimitBucket,
        now: float,
    ) -> None:

        cutoff = (
            now - bucket.policy.window_seconds
        )

        while (
            bucket.timestamps
            and bucket.timestamps[0] <= cutoff
        ):

            bucket.timestamps.popleft()


    # ==============================================
    # 05. REMOVE EXPIRED BUCKETS
    # ==============================================

    def _cleanup_locked(
        self,
        now: float,
    ) -> int:

        expired_keys = []

        for key, bucket in self._buckets.items():

            self._prune_bucket(
                bucket,
                now,
            )

            if not bucket.timestamps:

                expired_keys.append(key)

        for key in expired_keys:

            del self._buckets[key]

        self._last_cleanup = now

        return len(expired_keys)


    def cleanup(self) -> int:

        with self._lock:

            return self._cleanup_locked(
                self._clock()
            )


    # ==============================================
    # 06. CHECK AND CONSUME REQUEST
    # ==============================================

    def check(
        self,
        action: str,
        client_key: str,
        policy: RateLimitPolicy,
    ) -> RateLimitResult:

        if (
            not isinstance(action, str)
            or not action
            or len(action) > 64
        ):

            raise ValueError(
                "Invalid rate limit action."
            )

        if (
            not isinstance(client_key, str)
            or not client_key
            or len(client_key) > 128
        ):

            raise ValueError(
                "Invalid rate limit client key."
            )

        if not isinstance(policy, RateLimitPolicy):

            raise TypeError(
                "Invalid rate limit policy."
            )

        key = (
            action,
            client_key,
        )

        with self._lock:

            now = self._clock()

            if (
                now - self._last_cleanup
                >= CLEANUP_INTERVAL_SECONDS
            ):

                self._cleanup_locked(now)

            bucket = self._buckets.get(key)

            if bucket is None:

                if (
                    len(self._buckets)
                    >= self._max_keys
                ):

                    self._cleanup_locked(now)

                # Do not evict active buckets,
                # which could bypass rate limits.

                if (
                    len(self._buckets)
                    >= self._max_keys
                ):

                    return RateLimitResult(
                        allowed=False,
                        limit=policy.max_requests,
                        remaining=0,
                        retry_after=60,
                    )

                bucket = RateLimitBucket(
                    timestamps=deque(),
                    policy=policy,
                )

                self._buckets[key] = bucket

            elif bucket.policy != policy:

                raise ValueError(
                    "Rate limit policy changed "
                    "for an existing bucket."
                )

            self._prune_bucket(
                bucket,
                now,
            )

            if (
                len(bucket.timestamps)
                >= policy.max_requests
            ):

                retry_after = max(
                    1,
                    math.ceil(
                        bucket.timestamps[0]
                        + policy.window_seconds
                        - now
                    ),
                )

                return RateLimitResult(
                    allowed=False,
                    limit=policy.max_requests,
                    remaining=0,
                    retry_after=retry_after,
                )

            bucket.timestamps.append(now)

            remaining = (
                policy.max_requests
                - len(bucket.timestamps)
            )

            return RateLimitResult(
                allowed=True,
                limit=policy.max_requests,
                remaining=remaining,
                retry_after=0,
            )


    # ==============================================
    # 07. INSPECT TRACKED BUCKETS
    # ==============================================

    def tracked_keys(self) -> int:

        with self._lock:

            return len(self._buckets)


# ==================================================
# 08. CLIENT IP IDENTIFICATION
# ==================================================

def get_client_key(
    request: Request,
) -> str:
    """
    Use the client address supplied by the ASGI server.

    Do not directly trust X-Forwarded-For,
    X-Real-IP or arbitrary request headers.

    Configure trusted reverse proxies at the
    deployment layer.
    """

    if request.client is None:

        return "unknown-client"

    try:

        address = ip_address(
            request.client.host
        )

        mapped = getattr(
            address,
            "ipv4_mapped",
            None,
        )

        if mapped is not None:

            address = mapped

        return str(address)

    except (ValueError, TypeError):

        return "unknown-client"


# ==================================================
# 09. SHARED PROCESS-LOCAL LIMITER
# ==================================================

auth_rate_limiter = SlidingWindowRateLimiter()


# ==================================================
# 10. FASTAPI RATE LIMIT ENFORCEMENT
# ==================================================

def enforce_rate_limit(
    request: Request,
    action: str,
) -> RateLimitResult:

    policy = AUTH_RATE_LIMIT_POLICIES.get(
        action
    )

    if policy is None:

        raise ValueError(
            "Unknown authentication rate limit action."
        )

    client_key = get_client_key(request)

    result = auth_rate_limiter.check(
        action=action,
        client_key=client_key,
        policy=policy,
    )

    if not result.allowed:

        headers = dict(AUTH_ERROR_HEADERS)

        headers["Retry-After"] = str(
            result.retry_after
        )

        raise HTTPException(
            status_code=(
                status.HTTP_429_TOO_MANY_REQUESTS
            ),
            detail=(
                "Too many requests. "
                "Please try again later."
            ),
            headers=headers,
        )

    return result


# ==================================================
# 11. REUSABLE FASTAPI DEPENDENCY FACTORY
# ==================================================

def rate_limit_dependency(
    action: str,
):

    if action not in AUTH_RATE_LIMIT_POLICIES:

        raise ValueError(
            "Unknown authentication rate limit action."
        )

    def dependency(
        request: Request,
    ) -> None:

        enforce_rate_limit(
            request,
            action,
        )

    dependency.__name__ = (
        f"rate_limit_{action}"
    )

    return dependency
