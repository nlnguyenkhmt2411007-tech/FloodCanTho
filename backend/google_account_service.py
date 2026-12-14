"""
FloodCanTho Google Account Service.

Version: 1.0

Responsibilities:
- Authenticate verified Google identities.
- Identify existing accounts by Google Subject.
- Register new Google accounts.
- Prevent unauthorized account linking.
- Enforce account status and role policies.
- Create secure FloodCanTho sessions.
- Record authentication audit logs.

Raw session tokens are returned only to trusted
internal callers and must not appear in public JSON.
"""

from dataclasses import dataclass, field

from backend.database import database_session

from backend.auth_schemas import UserResponse

from backend.auth_security import utc_now_string

from backend.auth_service import (
    AuthServiceError,
    AccountDisabledError,
    EmailNotVerifiedError,
    build_user_response,
    _get_user_by_id,
    _get_user_by_email,
    _create_session,
    _write_audit_log,
)

from backend.google_auth_service import GoogleIdentity

from backend.google_challenge_service import (
    verify_google_login_challenge,
)


# ==================================================
# 01. SERVICE EXCEPTIONS
# ==================================================

class GoogleAccountError(AuthServiceError):
    """Base Google account service exception."""


class GoogleAccountConflictError(GoogleAccountError):
    """The email belongs to another local account."""


class GoogleTermsRequiredError(GoogleAccountError):
    """New users must accept the terms of service."""


class InvalidGoogleIdentityError(GoogleAccountError):
    """The verified Google identity is invalid."""


# ==================================================
# 02. INTERNAL SERVICE RESULT
# ==================================================

@dataclass(frozen=True)
class GoogleLoginResult:

    user: UserResponse

    session_token: str = field(repr=False)

    expires_at: str

    account_created: bool


# ==================================================
# 03. IDENTITY VALIDATION
# ==================================================

def _validate_google_identity(
    identity: GoogleIdentity,
) -> None:
    """
    Defensive validation of an identity already verified
    by Google Challenge Service.

    This function does not replace cryptographic
    verification of the Google ID Token.
    """

    if not isinstance(identity, GoogleIdentity):

        raise InvalidGoogleIdentityError(
            "Invalid Google identity."
        )

    if (
        not isinstance(identity.subject, str)
        or not 1 <= len(identity.subject) <= 255
        or any(
            not 33 <= ord(character) <= 126
            for character in identity.subject
        )
    ):

        raise InvalidGoogleIdentityError(
            "Invalid Google subject."
        )

    if (
        not isinstance(identity.email, str)
        or not 1 <= len(identity.email) <= 254
        or identity.email != identity.email.casefold().strip()
    ):

        raise InvalidGoogleIdentityError(
            "Invalid Google email."
        )

    if identity.email_verified is not True:

        raise InvalidGoogleIdentityError(
            "Google email is not verified."
        )

    if (
        not isinstance(identity.full_name, str)
        or not 2 <= len(identity.full_name.strip()) <= 150
    ):

        raise InvalidGoogleIdentityError(
            "Invalid Google account name."
        )


# ==================================================
# 04. GOOGLE IDENTITY LOOKUP
# ==================================================

def _get_google_identity(
    connection,
    subject: str,
):

    return connection.execute("""
        SELECT
            id,
            user_id,
            provider,
            provider_subject,
            provider_email
        FROM auth_identities
        WHERE provider = 'google'
          AND provider_subject = ?
    """, (
        subject,
    )).fetchone()


# ==================================================
# 05. ACCOUNT STATUS VALIDATION
# ==================================================

def _validate_account_status(user) -> None:

    if user is None:

        raise InvalidGoogleIdentityError(
            "Linked user account does not exist."
        )

    if user["is_active"] != 1:

        raise AccountDisabledError(
            "Account is disabled."
        )

    if user["email_verified"] != 1:

        raise EmailNotVerifiedError(
            "Email verification required."
        )

    if user["role"] not in (
        "member",
        "moderator",
        "super_admin",
    ):

        raise GoogleAccountError(
            "Invalid account role."
        )


# ==================================================
# 06. CREATE GOOGLE ACCOUNT
# ==================================================

def _create_google_account(
    connection,
    identity: GoogleIdentity,
    accept_terms: bool,
) -> int:

    # Never automatically merge accounts by email.

    existing = _get_user_by_email(
        connection,
        identity.email,
    )

    if existing is not None:

        raise GoogleAccountConflictError(
            "Email is already associated with an account. "
            "Automatic Google account linking is prohibited."
        )

    if accept_terms is not True:

        raise GoogleTermsRequiredError(
            "Terms of service acceptance is required."
        )

    now = utc_now_string()

    cursor = connection.execute("""
        INSERT INTO users (
            full_name,
            email,
            password_hash,
            avatar_url,
            role,
            email_verified,
            is_active,
            created_at,
            updated_at
        )
        VALUES (?, ?, NULL, ?, 'member', 1, 1, ?, ?)
    """, (
        identity.full_name,
        identity.email,
        identity.avatar_url,
        now,
        now,
    ))

    user_id = cursor.lastrowid

    connection.execute("""
        INSERT INTO auth_identities (
            user_id,
            provider,
            provider_subject,
            provider_email
        )
        VALUES (?, 'google', ?, ?)
    """, (
        user_id,
        identity.subject,
        identity.email,
    ))

    _write_audit_log(
        connection,
        user_id,
        "google_account_registered",
        user_id,
    )

    _write_audit_log(
        connection,
        user_id,
        "terms_accepted",
        user_id,
    )

    return user_id


# ==================================================
# 07. EXISTING GOOGLE ACCOUNT
# ==================================================

def _resolve_existing_google_account(
    connection,
    linked_identity,
    identity: GoogleIdentity,
) -> int:

    user_id = linked_identity["user_id"]

    user = _get_user_by_id(
        connection,
        user_id,
    )

    _validate_account_status(user)

    # Google Subject remains the account identifier.
    # Never overwrite the local email or role.

    if (
        linked_identity["provider_email"]
        != identity.email
    ):

        connection.execute("""
            UPDATE auth_identities
            SET provider_email = ?
            WHERE id = ?
              AND provider = 'google'
        """, (
            identity.email,
            linked_identity["id"],
        ))

        _write_audit_log(
            connection,
            user_id,
            "google_provider_email_changed",
            user_id,
        )

    return user_id


# ==================================================
# 08. AUTHENTICATE VERIFIED GOOGLE IDENTITY
# ==================================================

def _authenticate_verified_google_identity(
    identity: GoogleIdentity,
    *,
    remember_me: bool = False,
    accept_terms: bool = False,
) -> GoogleLoginResult:
    """
    Internal trusted function.

    Only call this function after a Google ID Token
    and its one-time challenge have been verified.

    Never expose this function as a public API endpoint.
    """

    _validate_google_identity(identity)

    if type(remember_me) is not bool:

        raise GoogleAccountError(
            "Invalid remember-me option."
        )

    if type(accept_terms) is not bool:

        raise GoogleAccountError(
            "Invalid terms acceptance option."
        )

    with database_session() as connection:

        # Serialize account lookup and account creation
        # to prevent duplicate concurrent registrations.

        connection.execute("BEGIN IMMEDIATE")

        linked_identity = _get_google_identity(
            connection,
            identity.subject,
        )

        account_created = linked_identity is None

        if account_created:

            user_id = _create_google_account(
                connection,
                identity,
                accept_terms,
            )

        else:

            user_id = _resolve_existing_google_account(
                connection,
                linked_identity,
                identity,
            )

        user = _get_user_by_id(
            connection,
            user_id,
        )

        _validate_account_status(user)

        now = utc_now_string()

        connection.execute("""
            UPDATE users
            SET last_login_at = ?
            WHERE id = ?
        """, (
            now,
            user_id,
        ))

        session_token, expires_at = _create_session(
            connection,
            user_id,
            user["role"],
            remember_me,
        )

        _write_audit_log(
            connection,
            user_id,
            "google_login_success",
            user_id,
        )

        updated_user = _get_user_by_id(
            connection,
            user_id,
        )

        return GoogleLoginResult(
            user=build_user_response(updated_user),
            session_token=session_token,
            expires_at=expires_at,
            account_created=account_created,
        )


# ==================================================
# 09. PUBLIC SERVICE ENTRY POINT
# ==================================================

def login_with_google(
    *,
    credential: str,
    nonce: str,
    browser_binding: str,
    remember_me: bool = False,
    accept_terms: bool = False,
) -> GoogleLoginResult:
    """
    Complete Google authentication.

    1. Validate and verify the Google challenge.
    2. Cryptographically verify the Google credential.
    3. Consume the challenge exactly once.
    4. Resolve or register the local user account.
    5. Create the FloodCanTho session.

    Browser binding must originate from a protected
    server-issued cookie, not an arbitrary JSON field.
    """

    if type(remember_me) is not bool:

        raise GoogleAccountError(
            "Invalid remember-me option."
        )

    if type(accept_terms) is not bool:

        raise GoogleAccountError(
            "Invalid terms acceptance option."
        )

    identity = verify_google_login_challenge(
        credential=credential,
        nonce=nonce,
        browser_binding=browser_binding,
    )

    return _authenticate_verified_google_identity(
        identity,
        remember_me=remember_me,
        accept_terms=accept_terms,
    )
