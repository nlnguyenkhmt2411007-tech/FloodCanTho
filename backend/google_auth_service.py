"""
FloodCanTho Google Authentication Service.

Version: 1.0

Responsibilities:
- Load Google authentication configuration.
- Verify Google OpenID Connect ID tokens.
- Validate trusted identity claims.
- Validate the authentication nonce.
- Return verified Google identity information.

This module does not create users or login sessions.
"""

import os
import re
import secrets

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values
from email_validator import validate_email, EmailNotValidError

from google.auth.exceptions import (
    GoogleAuthError,
    TransportError,
)

from google.auth.transport.requests import Request
from google.oauth2 import id_token


# ==================================================
# 1. PATH CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent

ENV_PATH = ROOT_DIR / ".env"


# ==================================================
# 2. EXCEPTIONS
# ==================================================

class GoogleAuthServiceError(Exception):
    """Base Google authentication exception."""


class GoogleAuthConfigurationError(GoogleAuthServiceError):
    """Invalid Google authentication configuration."""


class GoogleAuthDisabledError(GoogleAuthServiceError):
    """Google authentication is disabled."""


class InvalidGoogleCredentialError(GoogleAuthServiceError):
    """Google credential is invalid or expired."""


class GoogleEmailNotVerifiedError(GoogleAuthServiceError):
    """Google email has not been verified."""


class GoogleEmailNotAuthoritativeError(GoogleAuthServiceError):
    """Additional email ownership verification is required."""


class GoogleAuthUnavailableError(GoogleAuthServiceError):
    """Google authentication provider is unavailable."""


# ==================================================
# 3. SECURITY CONSTANTS
# ==================================================

CLIENT_ID_PATTERN = re.compile(
    r"[0-9]+-[A-Za-z0-9_-]+"
    r"\.apps\.googleusercontent\.com"
)

JWT_PATTERN = re.compile(
    r"[A-Za-z0-9_-]+\."
    r"[A-Za-z0-9_-]+\."
    r"[A-Za-z0-9_-]+"
)

NONCE_PATTERN = re.compile(
    r"[A-Za-z0-9_-]{43}"
)

GOOGLE_ISSUERS = frozenset({
    "accounts.google.com",
    "https://accounts.google.com",
})

MAX_CREDENTIAL_LENGTH = 16384

GOOGLE_REQUEST_TIMEOUT = 10


# ==================================================
# 4. DATA MODELS
# ==================================================

@dataclass(frozen=True)
class GoogleAuthSettings:

    enabled: bool
    client_id: str


@dataclass(frozen=True)
class GoogleIdentity:

    subject: str
    email: str
    full_name: str

    email_verified: bool

    avatar_url: str | None = None
    hosted_domain: str | None = None


# ==================================================
# 5. ENVIRONMENT CONFIGURATION
# ==================================================

def load_environment() -> dict:

    return {
        **dotenv_values(ENV_PATH),
        **os.environ,
    }


def parse_bool(value: str) -> bool:

    value = str(value).strip().lower()

    if value in {"true", "1", "yes"}:
        return True

    if value in {"false", "0", "no"}:
        return False

    raise GoogleAuthConfigurationError(
        "Invalid Google authentication configuration"
    )


def validate_google_settings(
    settings: GoogleAuthSettings,
) -> None:

    if not settings.enabled:

        raise GoogleAuthDisabledError(
            "Google authentication is disabled"
        )

    if (
        not isinstance(settings.client_id, str)
        or CLIENT_ID_PATTERN.fullmatch(
            settings.client_id
        ) is None
    ):

        raise GoogleAuthConfigurationError(
            "Invalid Google Client ID"
        )


def load_google_auth_settings() -> GoogleAuthSettings:

    config = load_environment()

    enabled = parse_bool(
        config.get("GOOGLE_AUTH_ENABLED") or "false"
    )

    client_id = str(
        config.get("GOOGLE_CLIENT_ID") or ""
    ).strip()

    settings = GoogleAuthSettings(
        enabled=enabled,
        client_id=client_id,
    )

    validate_google_settings(settings)

    return settings


# ==================================================
# 6. NONCE SECURITY
# ==================================================

def generate_google_nonce() -> str:
    """Generate a cryptographically secure nonce."""

    return secrets.token_urlsafe(32)


def validate_nonce(
    actual_nonce: str,
    expected_nonce: str,
) -> None:

    if (
        not isinstance(actual_nonce, str)
        or not isinstance(expected_nonce, str)
        or NONCE_PATTERN.fullmatch(actual_nonce) is None
        or NONCE_PATTERN.fullmatch(expected_nonce) is None
    ):

        raise InvalidGoogleCredentialError(
            "Invalid authentication nonce"
        )

    if not secrets.compare_digest(
        actual_nonce,
        expected_nonce,
    ):

        raise InvalidGoogleCredentialError(
            "Authentication nonce mismatch"
        )


# ==================================================
# 7. CREDENTIAL FORMAT VALIDATION
# ==================================================

def validate_credential_format(
    credential: str,
) -> None:

    if not isinstance(credential, str):

        raise InvalidGoogleCredentialError(
            "Invalid Google credential"
        )

    if (
        not credential
        or len(credential) > MAX_CREDENTIAL_LENGTH
        or JWT_PATTERN.fullmatch(credential) is None
    ):

        raise InvalidGoogleCredentialError(
            "Invalid Google credential format"
        )


# ==================================================
# 8. GOOGLE REQUEST TRANSPORT
# ==================================================

class GoogleVerificationRequest(Request):
    """Google HTTP transport with a bounded timeout."""

    def __call__(
        self,
        url,
        method="GET",
        body=None,
        headers=None,
        timeout=GOOGLE_REQUEST_TIMEOUT,
        **kwargs,
    ):

        return super().__call__(
            url=url,
            method=method,
            body=body,
            headers=headers,
            timeout=GOOGLE_REQUEST_TIMEOUT,
            **kwargs,
        )


# ==================================================
# 9. IDENTITY NORMALIZATION
# ==================================================

def normalize_google_email(value: str) -> str:

    if (
        not isinstance(value, str)
        or not value
        or len(value) > 254
    ):

        raise InvalidGoogleCredentialError(
            "Invalid Google email"
        )

    try:

        result = validate_email(
            value,
            check_deliverability=False,
            allow_smtputf8=False,
        )

        return result.ascii_email.casefold()

    except EmailNotValidError:

        raise InvalidGoogleCredentialError(
            "Invalid Google email"
        ) from None


def normalize_google_name(
    value: str,
    email: str,
) -> str:

    if not isinstance(value, str):
        value = ""

    value = "".join(
        character
        for character in value
        if ord(character) >= 32
        and ord(character) != 127
    )

    value = " ".join(value.split())

    if len(value) < 2:

        value = email.split("@", 1)[0]

    if len(value) < 2:

        value = "Google User"

    return value[:150]


def normalize_avatar_url(
    value: str | None,
) -> str | None:

    if not isinstance(value, str):

        return None

    if (
        not value
        or len(value) > 2048
        or "\\" in value
        or any(ord(c) <= 32 for c in value)
        or "\x7f" in value
    ):

        return None

    try:

        parsed = urlsplit(value)

        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port not in {None, 443}
        ):

            return None

        hostname = parsed.hostname.casefold()

        allowed = (
            hostname == "googleusercontent.com"
            or hostname.endswith(
                ".googleusercontent.com"
            )
        )

        if not allowed:

            return None

    except ValueError:

        return None

    return value


# ==================================================
# 10. GOOGLE IDENTITY CLAIMS
# ==================================================

def build_google_identity(
    claims: dict,
    settings: GoogleAuthSettings,
    expected_nonce: str,
) -> GoogleIdentity:

    if not isinstance(claims, dict):

        raise InvalidGoogleCredentialError(
            "Invalid Google identity claims"
        )

    if claims.get("iss") not in GOOGLE_ISSUERS:

        raise InvalidGoogleCredentialError(
            "Invalid Google token issuer"
        )

    if claims.get("aud") != settings.client_id:

        raise InvalidGoogleCredentialError(
            "Invalid Google token audience"
        )

    authorized_party = claims.get("azp")

    if (
        authorized_party is not None
        and authorized_party != settings.client_id
    ):

        raise InvalidGoogleCredentialError(
            "Invalid Google authorized party"
        )

    validate_nonce(
        claims.get("nonce"),
        expected_nonce,
    )

    subject = claims.get("sub")

    if (
        not isinstance(subject, str)
        or not subject
        or len(subject) > 255
        or any(
            ord(c) <= 32 or ord(c) >= 127
            for c in subject
        )
    ):

        raise InvalidGoogleCredentialError(
            "Invalid Google subject"
        )

    if claims.get("email_verified") is not True:

        raise GoogleEmailNotVerifiedError(
            "Google email is not verified"
        )

    email = normalize_google_email(
        claims.get("email")
    )

    full_name = normalize_google_name(
        claims.get("name", ""),
        email,
    )

    hosted_domain = claims.get("hd")

    if isinstance(hosted_domain, str):

        hosted_domain = (
            hosted_domain.strip().casefold()
        )

        if (
            not hosted_domain
            or len(hosted_domain) > 253
            or re.fullmatch(
                r"[a-z0-9.-]+",
                hosted_domain,
            ) is None
        ):

            hosted_domain = None

    else:

        hosted_domain = None

    # Google is authoritative for Gmail and
    # verified Google Workspace accounts.
    if (
        not email.endswith("@gmail.com")
        and hosted_domain is None
    ):

        raise GoogleEmailNotAuthoritativeError(
            "Additional email verification required"
        )

    avatar_url = normalize_avatar_url(
        claims.get("picture")
    )

    return GoogleIdentity(
        subject=subject,
        email=email,
        full_name=full_name,
        email_verified=True,
        avatar_url=avatar_url,
        hosted_domain=hosted_domain,
    )


# ==================================================
# 11. GOOGLE ID TOKEN VERIFICATION
# ==================================================

def verify_google_credential(
    credential: str,
    expected_nonce: str,
    settings: GoogleAuthSettings | None = None,
) -> GoogleIdentity:
    """
    Verify a Google ID token and return trusted identity.

    The expected nonce must originate from a server-side
    authentication challenge, not from an untrusted
    client-supplied value.
    """

    settings = (
        settings or load_google_auth_settings()
    )

    validate_google_settings(settings)

    validate_credential_format(credential)

    if (
        not isinstance(expected_nonce, str)
        or NONCE_PATTERN.fullmatch(
            expected_nonce
        ) is None
    ):

        raise InvalidGoogleCredentialError(
            "Invalid expected authentication nonce"
        )

    try:

        claims = id_token.verify_oauth2_token(
            credential,
            GoogleVerificationRequest(),
            audience=settings.client_id,
            clock_skew_in_seconds=0,
        )

    except TransportError:

        raise GoogleAuthUnavailableError(
            "Google authentication is unavailable"
        ) from None

    except (
        ValueError,
        TypeError,
        GoogleAuthError,
    ):

        raise InvalidGoogleCredentialError(
            "Invalid or expired Google credential"
        ) from None

    return build_google_identity(
        claims,
        settings,
        expected_nonce,
    )
