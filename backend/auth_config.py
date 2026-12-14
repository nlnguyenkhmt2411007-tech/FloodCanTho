"""
FloodCanTho Authentication API Configuration.

Version: 1.0

Responsibilities:
- Load authentication API configuration.
- Validate trusted frontend and backend origins.
- Enforce HTTPS in production.
- Configure session and Google challenge cookies.
- Provide explicit CORS origins.

This module does not access the database,
create sessions or send external requests.
"""

import os

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values


# ==================================================
# 01. PROJECT CONFIGURATION
# ==================================================

ROOT_DIR = Path(__file__).resolve().parents[1]

ENV_PATH = ROOT_DIR / ".env"

LOCAL_HOSTS = frozenset({
    "localhost",
    "127.0.0.1",
    "::1",
})

ALLOWED_ENVIRONMENTS = frozenset({
    "development",
    "production",
})


# ==================================================
# 02. COOKIE CONFIGURATION
# ==================================================

SESSION_COOKIE_NAME = "floodcantho_session"

GOOGLE_CHALLENGE_COOKIE_NAME = (
    "floodcantho_google_binding"
)

SESSION_COOKIE_PATH = "/"

GOOGLE_CHALLENGE_COOKIE_PATH = (
    "/api/auth/google"
)

COOKIE_SAMESITE = "lax"

COOKIE_HTTP_ONLY = True


# ==================================================
# 03. CONFIGURATION EXCEPTION
# ==================================================

class AuthConfigurationError(Exception):
    """Invalid authentication API configuration."""


# ==================================================
# 04. AUTHENTICATION SETTINGS
# ==================================================

@dataclass(frozen=True)
class AuthAPISettings:

    environment: str

    frontend_origin: str

    backend_origin: str

    cookie_secure: bool

    cookie_samesite: str = COOKIE_SAMESITE

    cookie_http_only: bool = COOKIE_HTTP_ONLY

    session_cookie_name: str = SESSION_COOKIE_NAME

    google_challenge_cookie_name: str = (
        GOOGLE_CHALLENGE_COOKIE_NAME
    )

    @property
    def is_production(self) -> bool:

        return self.environment == "production"

    @property
    def allowed_origins(self) -> tuple[str, ...]:

        return tuple(dict.fromkeys((
            self.frontend_origin,
            self.backend_origin,
        )))


# ==================================================
# 05. ENVIRONMENT LOADER
# ==================================================

def load_environment() -> dict:

    values = dotenv_values(ENV_PATH)

    return {
        **values,
        **os.environ,
    }


# ==================================================
# 06. ORIGIN VALIDATION
# ==================================================

def normalize_origin(
    value: str,
    environment: str,
) -> str:
    """
    Validate and normalize an HTTP(S) origin.

    An origin must not contain credentials,
    query parameters, fragments or resource paths.
    """

    if environment not in ALLOWED_ENVIRONMENTS:

        raise AuthConfigurationError(
            "Invalid application environment."
        )

    if (
        not isinstance(value, str)
        or not value
        or len(value) > 2048
        or not value.isascii()
        or any(
            character.isspace()
            or ord(character) < 32
            or ord(character) == 127
            for character in value
        )
        or "\\" in value
        or "%" in value
        or "?" in value
        or "#" in value
    ):

        raise AuthConfigurationError(
            "Invalid origin."
        )

    try:

        parsed = urlsplit(value)

        scheme = parsed.scheme.lower()

        hostname = parsed.hostname

        port = parsed.port

    except ValueError:

        raise AuthConfigurationError(
            "Invalid origin."
        ) from None

    if (
        scheme not in ("http", "https")
        or not hostname
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or "*" in hostname
        or parsed.netloc.endswith(":")
    ):

        raise AuthConfigurationError(
            "Invalid origin."
        )

    hostname = hostname.lower()

    if hostname.endswith("."):

        raise AuthConfigurationError(
            "Trailing hostname dot is not permitted."
        )

    if port is not None and not 1 <= port <= 65535:

        raise AuthConfigurationError(
            "Invalid origin port."
        )

    if environment == "production":

        if scheme != "https":

            raise AuthConfigurationError(
                "Production origins require HTTPS."
            )

        if hostname in LOCAL_HOSTS:

            raise AuthConfigurationError(
                "Production origins cannot use localhost."
            )

    elif (
        scheme == "http"
        and hostname not in LOCAL_HOSTS
    ):

        raise AuthConfigurationError(
            "Insecure HTTP is permitted only for local development."
        )

    # IPv6 origins require square brackets.

    host = (
        f"[{hostname}]"
        if ":" in hostname
        else hostname
    )

    default_port = (
        443 if scheme == "https" else 80
    )

    port_suffix = (
        f":{port}"
        if port is not None
        and port != default_port
        else ""
    )

    return (
        f"{scheme}://{host}{port_suffix}"
    )


# ==================================================
# 07. LOAD AUTHENTICATION SETTINGS
# ==================================================

def load_auth_api_settings() -> AuthAPISettings:

    environment = load_environment()

    app_env = str(
        environment.get(
            "APP_ENV",
            "development",
        )
    ).strip().lower()

    if app_env not in ALLOWED_ENVIRONMENTS:

        raise AuthConfigurationError(
            "Unsupported application environment."
        )

    if app_env == "production":

        frontend_url = environment.get(
            "FRONTEND_BASE_URL"
        )

        backend_url = environment.get(
            "BACKEND_BASE_URL"
        )

    else:

        frontend_url = environment.get(
            "FRONTEND_BASE_URL",
            "http://localhost:3000",
        )

        backend_url = environment.get(
            "BACKEND_BASE_URL",
            "http://127.0.0.1:8000",
        )

    frontend_origin = normalize_origin(
        frontend_url,
        app_env,
    )

    backend_origin = normalize_origin(
        backend_url,
        app_env,
    )

    cookie_secure = (
        app_env == "production"
        or backend_origin.startswith("https://")
    )

    return AuthAPISettings(
        environment=app_env,
        frontend_origin=frontend_origin,
        backend_origin=backend_origin,
        cookie_secure=cookie_secure,
    )


# ==================================================
# 08. TRUSTED ORIGIN VALIDATION
# ==================================================

def is_trusted_origin(
    origin: str | None,
    settings: AuthAPISettings | None = None,
) -> bool:
    """
    Compare a browser-supplied Origin header against
    the exact configured origin allowlist.

    Missing, null and malformed origins are rejected.
    """

    if not isinstance(origin, str):

        return False

    if not origin or origin == "null":

        return False

    if settings is None:

        settings = load_auth_api_settings()

    return origin in settings.allowed_origins


# ==================================================
# 09. CONFIGURATION INSPECTION
# ==================================================

def inspect_auth_api_settings() -> None:

    settings = load_auth_api_settings()

    print("===== AUTHENTICATION API CONFIGURATION =====")

    print(
        "Environment:",
        settings.environment,
    )

    print(
        "Frontend origin:",
        settings.frontend_origin,
    )

    print(
        "Backend origin:",
        settings.backend_origin,
    )

    print(
        "Secure cookies:",
        settings.cookie_secure,
    )

    print(
        "HttpOnly cookies:",
        settings.cookie_http_only,
    )

    print(
        "SameSite:",
        settings.cookie_samesite,
    )

    print(
        "Session cookie:",
        settings.session_cookie_name,
    )

    print(
        "Google challenge cookie:",
        settings.google_challenge_cookie_name,
    )

    print("\n===== ALLOWED ORIGINS =====")

    for origin in settings.allowed_origins:

        print(origin)

    print("\n===== FINAL RESULT =====")

    print("[PASS] Authentication API configuration ready")


if __name__ == "__main__":

    inspect_auth_api_settings()
