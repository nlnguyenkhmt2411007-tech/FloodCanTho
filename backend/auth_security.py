"""
FloodCanTho UI 2.2

Authentication security utilities.

Responsibilities:
- Argon2id password hashing
- Password verification
- Cryptographically secure opaque tokens
- SHA-256 token hashing
- UTC timestamps
- Authentication expiration policies

This module does not access the database.
"""

import hashlib
import secrets
import re

from datetime import (
    datetime,
    timedelta,
    timezone,
)

from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.exceptions import UnknownHashError


# ==================================================
# 01. SECURITY CONFIGURATION
# ==================================================

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

TOKEN_BYTES = 48

TOKEN_LENGTH = 64

SESSION_DURATION = timedelta(
    hours=24,
)

REMEMBER_SESSION_DURATION = timedelta(
    days=30,
)

ADMIN_SESSION_DURATION = timedelta(
    hours=8,
)

EMAIL_VERIFICATION_DURATION = timedelta(
    hours=24,
)

PASSWORD_RESET_DURATION = timedelta(
    minutes=30,
)

TOKEN_PATTERN = re.compile(
    r"[A-Za-z0-9_-]{64}"
)


# ==================================================
# 02. ARGON2ID PASSWORD HASHER
# ==================================================

password_hasher = PasswordHash(
    (
        Argon2Hasher(
            time_cost=3,
            memory_cost=65536,
            parallelism=4,
            hash_len=32,
            salt_len=16,
        ),
    )
)


# ==================================================
# 03. PASSWORD VALIDATION
# ==================================================

def validate_password(
    password: str,
) -> None:

    if not isinstance(
        password,
        str,
    ):

        raise TypeError(
            "Password must be a string."
        )

    if not (
        MIN_PASSWORD_LENGTH
        <= len(password)
        <= MAX_PASSWORD_LENGTH
    ):

        raise ValueError(
            "Password must contain 12 to 128 characters."
        )


# ==================================================
# 04. HASH PASSWORD
# ==================================================

def hash_password(
    password: str,
) -> str:

    validate_password(password)

    result = password_hasher.hash(
        password
    )

    if not result.startswith(
        "$argon2id$"
    ):

        raise RuntimeError(
            "Unexpected password hash algorithm."
        )

    return result


# ==================================================
# 05. DUMMY PASSWORD HASH
# ==================================================

# Used during login when no account exists,
# or when an account has no local password.
# Helps reduce account enumeration via timing.

DUMMY_PASSWORD_HASH = hash_password(
    secrets.token_urlsafe(32)
)


# ==================================================
# 06. VERIFY PASSWORD
# ==================================================

def verify_password(
    password: str,
    password_hash: str | None,
) -> bool:

    if not isinstance(
        password,
        str,
    ):

        return False

    if not (
        1 <= len(password)
        <= MAX_PASSWORD_LENGTH
    ):

        return False

    has_valid_hash = (
        isinstance(password_hash, str)
        and password_hash.startswith("$argon2id$")
    )

    candidate_hash = (
        password_hash
        if has_valid_hash
        else DUMMY_PASSWORD_HASH
    )

    try:

        verified = password_hasher.verify(
            password,
            candidate_hash,
        )

    except (
        UnknownHashError,
        ValueError,
        TypeError,
    ):

        return False

    return bool(
        has_valid_hash
        and verified
    )


# ==================================================
# 07. VERIFY AND UPDATE PASSWORD HASH
# ==================================================

def verify_and_update_password(
    password: str,
    password_hash: str | None,
) -> tuple[bool, str | None]:

    if not isinstance(
        password,
        str,
    ):

        return False, None

    if not (
        1 <= len(password)
        <= MAX_PASSWORD_LENGTH
    ):

        return False, None

    if not (
        isinstance(password_hash, str)
        and password_hash.startswith("$argon2id$")
    ):

        verify_password(
            password,
            None,
        )

        return False, None

    try:

        verified, updated_hash = (
            password_hasher.verify_and_update(
                password,
                password_hash,
            )
        )

        return bool(verified), updated_hash

    except (
        UnknownHashError,
        ValueError,
        TypeError,
    ):

        return False, None


# ==================================================
# 08. TOKEN GENERATION
# ==================================================

def generate_token() -> str:

    token = secrets.token_urlsafe(
        TOKEN_BYTES
    )

    if len(token) != TOKEN_LENGTH:

        raise RuntimeError(
            "Unexpected token length."
        )

    return token


# ==================================================
# 09. TOKEN FORMAT VALIDATION
# ==================================================

def is_valid_token_format(
    token: str,
) -> bool:

    if not isinstance(
        token,
        str,
    ):

        return False

    if len(token) != TOKEN_LENGTH:

        return False

    return TOKEN_PATTERN.fullmatch(
        token
    ) is not None


# ==================================================
# 10. TOKEN HASHING
# ==================================================

def hash_token(
    token: str,
) -> str:

    if not is_valid_token_format(
        token
    ):

        raise ValueError(
            "Invalid token format."
        )

    return hashlib.sha256(
        token.encode("ascii")
    ).hexdigest()


# ==================================================
# 11. TOKEN VERIFICATION
# ==================================================

def verify_token(
    token: str,
    expected_hash: str,
) -> bool:

    if not is_valid_token_format(
        token
    ):

        return False

    if not isinstance(
        expected_hash,
        str,
    ):

        return False

    if not re.fullmatch(
        r"[0-9a-f]{64}",
        expected_hash,
    ):

        return False

    actual_hash = hash_token(
        token
    )

    return secrets.compare_digest(
        actual_hash,
        expected_hash,
    )


# ==================================================
# 12. TOKEN PAIR
# ==================================================

def create_token_pair() -> tuple[str, str]:

    token = generate_token()

    token_hash = hash_token(
        token
    )

    return token, token_hash


# ==================================================
# 13. UTC TIMESTAMP
# ==================================================

def utc_now() -> datetime:

    return datetime.now(
        timezone.utc
    )


def format_utc(
    value: datetime,
) -> str:

    if value.utcoffset() is None:

        raise ValueError(
            "Timezone-aware datetime required."
        )

    return value.astimezone(
        timezone.utc
    ).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def utc_now_string() -> str:

    return format_utc(
        utc_now()
    )


# ==================================================
# 14. SESSION EXPIRATION
# ==================================================

def session_expiration(
    remember_me: bool = False,
    role: str = "member",
) -> str:

    if role not in (
        "member",
        "moderator",
        "super_admin",
    ):

        raise ValueError(
            "Invalid user role."
        )

    if role in (
        "moderator",
        "super_admin",
    ):

        duration = (
            ADMIN_SESSION_DURATION
        )

    elif remember_me:

        duration = (
            REMEMBER_SESSION_DURATION
        )

    else:

        duration = (
            SESSION_DURATION
        )

    return format_utc(
        utc_now() + duration
    )


# ==================================================
# 15. AUTH TOKEN EXPIRATION
# ==================================================

def auth_token_expiration(
    purpose: str,
) -> str:

    if purpose == "email_verification":

        duration = (
            EMAIL_VERIFICATION_DURATION
        )

    elif purpose == "password_reset":

        duration = (
            PASSWORD_RESET_DURATION
        )

    else:

        raise ValueError(
            "Invalid authentication token purpose."
        )

    return format_utc(
        utc_now() + duration
    )


# ==================================================
# 16. EXPIRATION VALIDATION
# ==================================================

def is_expired(
    expires_at: str,
) -> bool:

    if not isinstance(
        expires_at,
        str,
    ):

        return True

    try:

        expiration = (
            datetime.fromisoformat(
                expires_at.replace(
                    "Z",
                    "+00:00",
                )
            )
        )

        if expiration.utcoffset() is None:

            return True

        return expiration <= utc_now()

    except (
        ValueError,
        TypeError,
        OverflowError,
    ):

        return True
