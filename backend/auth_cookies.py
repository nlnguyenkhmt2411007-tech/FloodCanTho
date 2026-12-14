"""
FloodCanTho Authentication Cookie Service.

Version: 1.0

Responsibilities:
- Set and remove secure authentication cookies.
- Manage persistent and browser-session cookies.
- Protect Google challenge browser bindings.
- Extract validated authentication cookie values.
- Prevent caching of authentication responses.

This module does not create database sessions
or authenticate users directly.
"""

import math
import re

from datetime import datetime, timezone

from fastapi import Request, Response

from backend.auth_config import (
    AuthAPISettings,
    load_auth_api_settings,
    SESSION_COOKIE_PATH,
    GOOGLE_CHALLENGE_COOKIE_PATH,
)

from backend.auth_security import (
    is_valid_token_format,
)

from backend.database_migrations_v2 import (
    CHALLENGE_EXPIRATION_SECONDS,
)


# ==================================================
# 01. COOKIE CONFIGURATION
# ==================================================

GOOGLE_BINDING_PATTERN = re.compile(
    r"[A-Za-z0-9_-]{43}"
)

MAX_SESSION_AGE_SECONDS = 30 * 24 * 60 * 60


# ==================================================
# 02. COOKIE EXCEPTIONS
# ==================================================

class AuthCookieError(Exception):
    """Invalid authentication cookie operation."""


# ==================================================
# 03. SECURITY RESPONSE HEADERS
# ==================================================

def apply_auth_response_headers(
    response: Response,
) -> None:

    response.headers["Cache-Control"] = (
        "no-store, private"
    )

    response.headers["Pragma"] = "no-cache"

    response.headers["Expires"] = "0"

    response.headers["X-Content-Type-Options"] = (
        "nosniff"
    )

    response.headers["Referrer-Policy"] = (
        "no-referrer"
    )


# ==================================================
# 04. SESSION EXPIRATION VALIDATION
# ==================================================

def remaining_session_seconds(
    expires_at: str,
    now: datetime | None = None,
) -> int:

    if not isinstance(expires_at, str):

        raise AuthCookieError(
            "Invalid session expiration."
        )

    try:

        expiration = datetime.strptime(
            expires_at,
            "%Y-%m-%dT%H:%M:%SZ",
        ).replace(tzinfo=timezone.utc)

        if expiration.strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ) != expires_at:

            raise ValueError(
                "Invalid timestamp format."
            )

    except (ValueError, TypeError, OverflowError):

        raise AuthCookieError(
            "Invalid session expiration."
        ) from None

    if now is None:

        now = datetime.now(timezone.utc)

    if now.utcoffset() is None:

        raise AuthCookieError(
            "Timezone-aware datetime required."
        )

    remaining = math.floor(
        (expiration - now).total_seconds()
    )

    if remaining <= 0:

        raise AuthCookieError(
            "Session is expired."
        )

    if remaining > MAX_SESSION_AGE_SECONDS:

        raise AuthCookieError(
            "Session expiration exceeds maximum duration."
        )

    return remaining


# ==================================================
# 05. SET SESSION COOKIE
# ==================================================

def set_session_cookie(
    response: Response,
    session_token: str,
    expires_at: str,
    *,
    remember_me: bool = False,
    settings: AuthAPISettings | None = None,
) -> None:

    if not is_valid_token_format(session_token):

        raise AuthCookieError(
            "Invalid session token."
        )

    if type(remember_me) is not bool:

        raise AuthCookieError(
            "Invalid remember-me option."
        )

    if settings is None:

        settings = load_auth_api_settings()

    remaining = remaining_session_seconds(
        expires_at
    )

    # Non-persistent cookies normally expire when
    # the browser session ends. Server-side expiration
    # remains authoritative in all cases.

    max_age = (
        remaining
        if remember_me
        else None
    )

    response.set_cookie(
        key=settings.session_cookie_name,
        value=session_token,
        max_age=max_age,
        path=SESSION_COOKIE_PATH,
        domain=None,
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )

    apply_auth_response_headers(response)


# ==================================================
# 06. CLEAR SESSION COOKIE
# ==================================================

def clear_session_cookie(
    response: Response,
    settings: AuthAPISettings | None = None,
) -> None:

    if settings is None:

        settings = load_auth_api_settings()

    response.delete_cookie(
        key=settings.session_cookie_name,
        path=SESSION_COOKIE_PATH,
        domain=None,
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )

    apply_auth_response_headers(response)


# ==================================================
# 07. GOOGLE BROWSER BINDING VALIDATION
# ==================================================

def is_valid_google_binding(
    value: str,
) -> bool:

    return (
        isinstance(value, str)
        and GOOGLE_BINDING_PATTERN.fullmatch(
            value
        ) is not None
    )


# ==================================================
# 08. SET GOOGLE CHALLENGE COOKIE
# ==================================================

def set_google_challenge_cookie(
    response: Response,
    browser_binding: str,
    settings: AuthAPISettings | None = None,
) -> None:

    if not is_valid_google_binding(
        browser_binding
    ):

        raise AuthCookieError(
            "Invalid Google browser binding."
        )

    if settings is None:

        settings = load_auth_api_settings()

    response.set_cookie(
        key=settings.google_challenge_cookie_name,
        value=browser_binding,
        max_age=CHALLENGE_EXPIRATION_SECONDS,
        path=GOOGLE_CHALLENGE_COOKIE_PATH,
        domain=None,
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )

    apply_auth_response_headers(response)


# ==================================================
# 09. CLEAR GOOGLE CHALLENGE COOKIE
# ==================================================

def clear_google_challenge_cookie(
    response: Response,
    settings: AuthAPISettings | None = None,
) -> None:

    if settings is None:

        settings = load_auth_api_settings()

    response.delete_cookie(
        key=settings.google_challenge_cookie_name,
        path=GOOGLE_CHALLENGE_COOKIE_PATH,
        domain=None,
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )

    apply_auth_response_headers(response)


# ==================================================
# 10. READ SESSION COOKIE
# ==================================================

def get_session_cookie(
    request: Request,
    settings: AuthAPISettings | None = None,
) -> str | None:

    if settings is None:

        settings = load_auth_api_settings()

    token = request.cookies.get(
        settings.session_cookie_name
    )

    if not is_valid_token_format(token):

        return None

    return token


# ==================================================
# 11. READ GOOGLE CHALLENGE COOKIE
# ==================================================

def get_google_challenge_cookie(
    request: Request,
    settings: AuthAPISettings | None = None,
) -> str | None:

    if settings is None:

        settings = load_auth_api_settings()

    binding = request.cookies.get(
        settings.google_challenge_cookie_name
    )

    if not is_valid_google_binding(binding):

        return None

    return binding
