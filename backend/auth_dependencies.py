"""
FloodCanTho Authentication API Dependencies.

Version: 1.0

Responsibilities:
- Authenticate users through HttpOnly session cookies.
- Support optional authentication.
- Enforce role-based access control.
- Validate trusted request origins.
- Protect state-changing API endpoints.

Role hierarchy:
    member < moderator < super_admin

All account permissions are retrieved from the
database through Authentication Service.
"""

from typing import Annotated

from fastapi import (
    Depends,
    HTTPException,
    Request,
    status,
)

from backend.auth_config import (
    load_auth_api_settings,
    is_trusted_origin,
)

from backend.auth_cookies import (
    get_session_cookie,
)

from backend.auth_schemas import UserResponse

from backend.auth_service import (
    authenticate_session,
    InvalidSessionError,
)


# ==================================================
# 01. ROLE CONFIGURATION
# ==================================================

ROLE_LEVELS = {
    "member": 1,
    "moderator": 2,
    "super_admin": 3,
}

AUTH_ERROR_HEADERS = {
    "Cache-Control": "no-store, private",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


# ==================================================
# 02. STANDARD AUTHENTICATION ERRORS
# ==================================================

def authentication_required() -> HTTPException:

    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required.",
        headers=dict(AUTH_ERROR_HEADERS),
    )


def permission_denied() -> HTTPException:

    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Insufficient permissions.",
        headers=dict(AUTH_ERROR_HEADERS),
    )


# ==================================================
# 03. OPTIONAL AUTHENTICATION
# ==================================================

def get_optional_user(
    request: Request,
) -> UserResponse | None:
    """
    Return the authenticated user if a valid session
    exists. Otherwise return None.

    Unexpected database or infrastructure errors
    must not be silently treated as anonymous access.
    """

    settings = load_auth_api_settings()

    token = get_session_cookie(
        request,
        settings,
    )

    if token is None:

        return None

    try:

        user = authenticate_session(token)

    except InvalidSessionError:

        return None

    if (
        not user.is_active
        or not user.email_verified
        or user.role not in ROLE_LEVELS
    ):

        return None

    return user


# ==================================================
# 04. REQUIRED AUTHENTICATION
# ==================================================

def get_current_user(
    request: Request,
) -> UserResponse:
    """
    Require an active and verified account
    with a valid, non-expired session.
    """

    user = get_optional_user(request)

    if user is None:

        raise authentication_required()

    return user


# ==================================================
# 05. ROLE VALIDATION
# ==================================================

def has_minimum_role(
    actual_role: str,
    required_role: str,
) -> bool:

    if (
        actual_role not in ROLE_LEVELS
        or required_role not in ROLE_LEVELS
    ):

        return False

    return (
        ROLE_LEVELS[actual_role]
        >= ROLE_LEVELS[required_role]
    )


def enforce_role(
    user: UserResponse,
    required_role: str,
) -> UserResponse:

    if (
        not user.is_active
        or not user.email_verified
    ):

        raise authentication_required()

    if not has_minimum_role(
        user.role,
        required_role,
    ):

        raise permission_denied()

    return user


# ==================================================
# 06. MEMBER ACCESS
# ==================================================

def require_member(
    user: Annotated[
        UserResponse,
        Depends(get_current_user),
    ],
) -> UserResponse:

    return enforce_role(
        user,
        "member",
    )


# ==================================================
# 07. MODERATOR ACCESS
# ==================================================

def require_moderator(
    user: Annotated[
        UserResponse,
        Depends(get_current_user),
    ],
) -> UserResponse:

    return enforce_role(
        user,
        "moderator",
    )


# ==================================================
# 08. SUPER ADMIN ACCESS
# ==================================================

def require_super_admin(
    user: Annotated[
        UserResponse,
        Depends(get_current_user),
    ],
) -> UserResponse:

    return enforce_role(
        user,
        "super_admin",
    )


# ==================================================
# 09. TRUSTED ORIGIN / CSRF PROTECTION
# ==================================================

def require_trusted_origin(
    request: Request,
) -> None:
    """
    Require exactly one trusted Origin header.

    Apply this dependency to state-changing endpoints,
    including login, logout, registration, password
    changes and community moderation.

    CORS alone does not prevent CSRF attacks.
    """

    settings = load_auth_api_settings()

    origins = request.headers.getlist(
        "origin"
    )

    if (
        len(origins) != 1
        or not is_trusted_origin(
            origins[0],
            settings,
        )
    ):

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Untrusted request origin.",
            headers=dict(AUTH_ERROR_HEADERS),
        )


# ==================================================
# 10. REUSABLE DEPENDENCY TYPES
# ==================================================

CurrentUser = Annotated[
    UserResponse,
    Depends(get_current_user),
]

OptionalUser = Annotated[
    UserResponse | None,
    Depends(get_optional_user),
]

MemberUser = Annotated[
    UserResponse,
    Depends(require_member),
]

ModeratorUser = Annotated[
    UserResponse,
    Depends(require_moderator),
]

SuperAdminUser = Annotated[
    UserResponse,
    Depends(require_super_admin),
]
