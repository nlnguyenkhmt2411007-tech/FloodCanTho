"""
FloodCanTho Google Challenge Service.

Version: 1.0

Responsibilities:
- Generate secure Google authentication challenges.
- Store SHA-256 hashes instead of raw secrets.
- Bind challenges to a browser.
- Enforce challenge expiration.
- Prevent challenge reuse.
- Verify Google credentials.
- Remove expired challenges.
"""

import re
import secrets
import hashlib

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from backend.database import database_session

from backend.google_auth_service import (
    GoogleIdentity,
    generate_google_nonce,
    verify_google_credential,
    load_google_auth_settings,
)

from backend.database_migrations_v2 import (
    CHALLENGE_EXPIRATION_SECONDS,
)


# ==================================================
# 01. SECURITY CONSTANTS
# ==================================================

NONCE_PATTERN = re.compile(
    r"[A-Za-z0-9_-]{43}"
)

BROWSER_BINDING_PATTERN = re.compile(
    r"[A-Za-z0-9_-]{43}"
)

UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


# ==================================================
# 02. EXCEPTIONS
# ==================================================

class GoogleChallengeError(Exception):
    """Base Google challenge exception."""


class InvalidGoogleChallengeError(
    GoogleChallengeError
):
    """Invalid or unknown authentication challenge."""


class ExpiredGoogleChallengeError(
    InvalidGoogleChallengeError
):
    """Authentication challenge has expired."""


class UsedGoogleChallengeError(
    InvalidGoogleChallengeError
):
    """Authentication challenge has already been used."""


class GoogleBrowserBindingError(
    InvalidGoogleChallengeError
):
    """Authentication challenge browser binding mismatch."""


# ==================================================
# 03. DATA MODELS
# ==================================================

@dataclass(frozen=True)
class GoogleChallenge:

    nonce: str = field(repr=False)

    browser_binding: str = field(repr=False)

    created_at: str

    expires_at: str


@dataclass(frozen=True)
class GoogleChallengeState:

    challenge_id: int

    created_at: str

    expires_at: str


# ==================================================
# 04. TIME UTILITIES
# ==================================================

def utc_now() -> datetime:

    return datetime.now(
        timezone.utc
    ).replace(microsecond=0)


def format_utc(value: datetime) -> str:

    if value.tzinfo is None:

        raise ValueError(
            "Timezone-aware datetime required"
        )

    return value.astimezone(
        timezone.utc
    ).strftime(UTC_FORMAT)


def parse_utc(value: str) -> datetime:

    try:

        if not isinstance(value, str):
            raise ValueError

        parsed = datetime.strptime(
            value,
            UTC_FORMAT,
        ).replace(
            tzinfo=timezone.utc
        )

        if format_utc(parsed) != value:
            raise ValueError

        return parsed

    except (ValueError, TypeError):

        raise InvalidGoogleChallengeError(
            "Invalid authentication challenge timestamp"
        ) from None


# ==================================================
# 05. TOKEN GENERATION AND VALIDATION
# ==================================================

def generate_browser_binding() -> str:

    return secrets.token_urlsafe(32)


def validate_nonce_format(
    nonce: str,
) -> None:

    if (
        not isinstance(nonce, str)
        or NONCE_PATTERN.fullmatch(nonce) is None
    ):

        raise InvalidGoogleChallengeError(
            "Invalid authentication nonce"
        )


def validate_browser_binding_format(
    browser_binding: str,
) -> None:

    if (
        not isinstance(browser_binding, str)
        or BROWSER_BINDING_PATTERN.fullmatch(
            browser_binding
        ) is None
    ):

        raise GoogleBrowserBindingError(
            "Invalid browser binding"
        )


def hash_challenge_value(value: str) -> str:

    if (
        not isinstance(value, str)
        or NONCE_PATTERN.fullmatch(value) is None
    ):

        raise InvalidGoogleChallengeError(
            "Invalid challenge value"
        )

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


# ==================================================
# 06. CREATE AUTHENTICATION CHALLENGE
# ==================================================

def create_google_challenge() -> GoogleChallenge:

    # Ensure Google authentication is enabled
    # and properly configured.

    load_google_auth_settings()

    nonce = generate_google_nonce()

    browser_binding = generate_browser_binding()

    nonce_hash = hash_challenge_value(
        nonce
    )

    browser_binding_hash = hash_challenge_value(
        browser_binding
    )

    with database_session() as connection:

        connection.execute(
            "BEGIN IMMEDIATE"
        )

        created_at = utc_now()

        expires_at = (
            created_at
            + timedelta(
                seconds=CHALLENGE_EXPIRATION_SECONDS
            )
        )

        created_at_text = format_utc(
            created_at
        )

        expires_at_text = format_utc(
            expires_at
        )

        connection.execute("""
            INSERT INTO google_auth_challenges (
                nonce_hash,
                browser_binding_hash,
                created_at,
                expires_at
            )
            VALUES (?, ?, ?, ?)
        """, (
            nonce_hash,
            browser_binding_hash,
            created_at_text,
            expires_at_text,
        ))

    return GoogleChallenge(
        nonce=nonce,
        browser_binding=browser_binding,
        created_at=created_at_text,
        expires_at=expires_at_text,
    )


# ==================================================
# 07. INTERNAL CHALLENGE LOOKUP
# ==================================================

def _get_challenge(
    connection,
    nonce_hash: str,
):

    row = connection.execute("""
        SELECT
            id,
            nonce_hash,
            browser_binding_hash,
            created_at,
            expires_at,
            used_at
        FROM google_auth_challenges
        WHERE nonce_hash = ?
    """, (
        nonce_hash,
    )).fetchone()

    if row is None:

        raise InvalidGoogleChallengeError(
            "Unknown authentication challenge"
        )

    return row


# ==================================================
# 08. INTERNAL CHALLENGE VALIDATION
# ==================================================

def _validate_challenge_row(
    row,
    browser_binding_hash: str,
    now: datetime,
) -> GoogleChallengeState:

    stored_binding_hash = row[
        "browser_binding_hash"
    ]

    if (
        not isinstance(
            stored_binding_hash,
            str,
        )
        or re.fullmatch(
            r"[0-9a-f]{64}",
            stored_binding_hash,
        ) is None
    ):

        raise InvalidGoogleChallengeError(
            "Invalid stored browser binding"
        )

    if not secrets.compare_digest(
        stored_binding_hash,
        browser_binding_hash,
    ):

        raise GoogleBrowserBindingError(
            "Browser binding mismatch"
        )

    created_at = parse_utc(
        row["created_at"]
    )

    expires_at = parse_utc(
        row["expires_at"]
    )

    expected_expiration = (
        created_at
        + timedelta(
            seconds=CHALLENGE_EXPIRATION_SECONDS
        )
    )

    if expires_at != expected_expiration:

        raise InvalidGoogleChallengeError(
            "Invalid challenge expiration"
        )

    if now < created_at:

        raise InvalidGoogleChallengeError(
            "Challenge creation timestamp is invalid"
        )

    if row["used_at"] is not None:

        raise UsedGoogleChallengeError(
            "Authentication challenge already used"
        )

    if now >= expires_at:

        raise ExpiredGoogleChallengeError(
            "Authentication challenge expired"
        )

    return GoogleChallengeState(
        challenge_id=row["id"],
        created_at=row["created_at"],
        expires_at=row["expires_at"],
    )


# ==================================================
# 09. VALIDATE AUTHENTICATION CHALLENGE
# ==================================================

def validate_google_challenge(
    nonce: str,
    browser_binding: str,
) -> GoogleChallengeState:

    validate_nonce_format(
        nonce
    )

    validate_browser_binding_format(
        browser_binding
    )

    nonce_hash = hash_challenge_value(
        nonce
    )

    browser_binding_hash = hash_challenge_value(
        browser_binding
    )

    with database_session() as connection:

        row = _get_challenge(
            connection,
            nonce_hash,
        )

        return _validate_challenge_row(
            row=row,
            browser_binding_hash=browser_binding_hash,
            now=utc_now(),
        )


# ==================================================
# 10. ATOMIC CHALLENGE CONSUMPTION
# ==================================================

def consume_google_challenge(
    nonce: str,
    browser_binding: str,
) -> GoogleChallengeState:
    """
    Consume an authentication challenge exactly once.

    BEGIN IMMEDIATE prevents concurrent SQLite writers
    from consuming the same challenge simultaneously.
    """

    validate_nonce_format(
        nonce
    )

    validate_browser_binding_format(
        browser_binding
    )

    nonce_hash = hash_challenge_value(
        nonce
    )

    browser_binding_hash = hash_challenge_value(
        browser_binding
    )

    with database_session() as connection:

        connection.execute(
            "BEGIN IMMEDIATE"
        )

        now = utc_now()

        now_text = format_utc(now)

        row = _get_challenge(
            connection,
            nonce_hash,
        )

        challenge = _validate_challenge_row(
            row=row,
            browser_binding_hash=browser_binding_hash,
            now=now,
        )

        cursor = connection.execute("""
            UPDATE google_auth_challenges

            SET used_at = ?

            WHERE id = ?
              AND nonce_hash = ?
              AND browser_binding_hash = ?
              AND used_at IS NULL
              AND created_at <= ?
              AND expires_at > ?
        """, (
            now_text,
            challenge.challenge_id,
            nonce_hash,
            browser_binding_hash,
            now_text,
            now_text,
        ))

        if cursor.rowcount != 1:

            raise InvalidGoogleChallengeError(
                "Authentication challenge cannot be consumed"
            )

    return challenge


# ==================================================
# 11. GOOGLE LOGIN CHALLENGE VERIFICATION
# ==================================================

def verify_google_login_challenge(
    credential: str,
    nonce: str,
    browser_binding: str,
) -> GoogleIdentity:
    """
    Verify a Google credential against a server-issued
    challenge and consume the challenge before returning
    the authenticated identity.

    Browser binding must originate from a protected
    server-issued cookie in the future API layer.
    """

    # Reject unknown, expired or used challenges
    # before making an external Google request.

    validate_google_challenge(
        nonce,
        browser_binding,
    )

    # Do not hold a SQLite write transaction while
    # contacting the external Google verification service.

    identity = verify_google_credential(
        credential=credential,
        expected_nonce=nonce,
    )

    # Recheck and consume atomically after verification.
    # This prevents two concurrent requests from both
    # returning authenticated identities.

    consume_google_challenge(
        nonce,
        browser_binding,
    )

    return identity


# ==================================================
# 12. CLEANUP EXPIRED CHALLENGES
# ==================================================

def cleanup_expired_challenges() -> int:

    with database_session() as connection:

        connection.execute(
            "BEGIN IMMEDIATE"
        )

        now_text = format_utc(
            utc_now()
        )

        cursor = connection.execute("""
            DELETE FROM google_auth_challenges

            WHERE expires_at <= ?
        """, (
            now_text,
        ))

        deleted_count = cursor.rowcount

    return deleted_count
