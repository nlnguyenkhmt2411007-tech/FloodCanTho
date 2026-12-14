"""
FloodCanTho Community Account Rate Limiting.

Responsibilities:
- Authenticate sessions before account rate limiting.
- Apply rate limits using authenticated account IDs.
- Share account quotas across sessions and IP addresses.
- Preserve transaction-level authorization in services.
"""

from typing import Annotated

from fastapi import (
    Depends,
    HTTPException,
    Request,
)

from backend.auth_service import (
    authenticate_session,
    InvalidSessionError,
)

from backend.auth_cookies import (
    get_session_cookie,
)

from backend.auth_dependencies import (
    authentication_required,
)

from backend.auth_rate_limit import (
    RateLimitPolicy,
    auth_rate_limiter,
)

from backend.community_security import (
    validate_id,
    ROLE_LEVELS,
)


# ==================================================
# 01. ACCOUNT RATE LIMIT POLICIES
# ==================================================

ACCOUNT_READ_POLICY = RateLimitPolicy(
    120,
    60,
)

ACCOUNT_WRITE_POLICY = RateLimitPolicy(
    20,
    60,
)

ACCOUNT_REPORT_POLICY = RateLimitPolicy(
    5,
    300,
)

ACCOUNT_UPLOAD_POLICY = RateLimitPolicy(
    3,
    300,
)

POLICIES = {
    "read": (
        "community_account_read",
        ACCOUNT_READ_POLICY,
    ),

    "write": (
        "community_account_write",
        ACCOUNT_WRITE_POLICY,
    ),

    "report": (
        "community_account_report",
        ACCOUNT_REPORT_POLICY,
    ),

    "upload": (
        "community_account_upload",
        ACCOUNT_UPLOAD_POLICY,
    ),
}


# ==================================================
# 02. AUTHENTICATED ACCOUNT RESOLUTION
# ==================================================

def resolve_authenticated_account(
    session_token: str,
) -> int:

    try:

        user = authenticate_session(
            session_token
        )

    except InvalidSessionError:

        raise authentication_required() from None

    if (
        not user.is_active
        or not user.email_verified
        or user.role not in ROLE_LEVELS
    ):

        raise authentication_required()

    return validate_id(user.id)


# ==================================================
# 03. ACCOUNT RATE LIMIT ENFORCEMENT
# ==================================================

def enforce_account_limit(
    account_id: int,
    operation: str,
) -> None:

    account_id = validate_id(
        account_id
    )

    if operation not in POLICIES:

        raise RuntimeError(
            "Unsupported community rate limit operation."
        )

    action, policy = POLICIES[
        operation
    ]

    result = auth_rate_limiter.check(
        action,
        f"actor:{account_id}",
        policy,
    )

    if not result.allowed:

        raise HTTPException(
            status_code=429,
            detail=(
                "Account request limit exceeded. "
                "Try again later."
            ),
            headers={
                "Retry-After": str(
                    result.retry_after
                ),
                "Cache-Control": "no-store, private",
            },
        )


# ==================================================
# 04. REQUEST OPERATION CLASSIFICATION
# ==================================================

def classify_request(
    request: Request,
) -> str:

    method = request.method.upper()

    path = request.url.path.rstrip("/")

    if method in (
        "GET",
        "HEAD",
    ):

        return "read"

    if (
        method == "POST"
        and path == (
            "/api/community/reports/with-images"
        )
    ):

        return "upload"

    if (
        method == "POST"
        and path == "/api/community/reports"
    ):

        return "report"

    if method in (
        "POST",
        "PATCH",
        "PUT",
        "DELETE",
    ):

        return "write"

    raise HTTPException(
        status_code=405,
        detail="Unsupported community operation.",
    )


# ==================================================
# 05. AUTHENTICATION AND ACCOUNT RATE LIMIT
# ==================================================

def require_rate_limited_session(
    request: Request,
) -> str:

    token = get_session_cookie(
        request
    )

    if token is None:

        raise authentication_required()

    account_id = resolve_authenticated_account(
        token
    )

    operation = classify_request(
        request
    )

    enforce_account_limit(
        account_id,
        operation,
    )

    return token


# ==================================================
# 06. REUSABLE DEPENDENCY
# ==================================================

RateLimitedSession = Annotated[
    str,
    Depends(require_rate_limited_session),
]
