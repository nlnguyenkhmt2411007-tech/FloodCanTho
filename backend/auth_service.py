"""
FloodCanTho UI 2.2
Authentication Service V2.
Email verification establishes the local password.

Responsibilities:
- Email registration and login
- Email verification
- Session management
- Password reset and change
- User profile management
- Authentication audit logs

Raw tokens are returned only to trusted internal callers.
They must not be exposed in public JSON responses.
"""

from dataclasses import dataclass

from backend.database import database_session

from backend.auth_schemas import (
    RegisterRequest,
    VerifyEmailRequest,
    LoginRequest,
    UpdateProfileRequest,
    ChangePasswordRequest,
    ResetPasswordRequest,
    UserResponse,
)

from backend.auth_security import (
    hash_password,
    verify_password,
    verify_and_update_password,
    create_token_pair,
    hash_token,
    is_valid_token_format,
    session_expiration,
    auth_token_expiration,
    is_expired,
    utc_now_string,
)


# ==================================================
# 01. SERVICE EXCEPTIONS
# ==================================================

class AuthServiceError(Exception):
    pass


class DuplicateEmailError(AuthServiceError):
    pass


class InvalidCredentialsError(AuthServiceError):
    pass


class EmailNotVerifiedError(AuthServiceError):
    pass


class AccountDisabledError(AuthServiceError):
    pass


class InvalidSessionError(AuthServiceError):
    pass


class InvalidAuthTokenError(AuthServiceError):
    pass


class UserNotFoundError(AuthServiceError):
    pass


# ==================================================
# 02. INTERNAL SERVICE RESULTS
# ==================================================

@dataclass(frozen=True, repr=False)
class RegistrationResult:

    user: UserResponse
    verification_token: str


@dataclass(frozen=True, repr=False)
class LoginResult:

    user: UserResponse
    session_token: str
    expires_at: str


# ==================================================
# 03. USER RESPONSE
# ==================================================

def build_user_response(row) -> UserResponse:

    return UserResponse(
        id=row["id"],
        full_name=row["full_name"],
        email=row["email"],
        avatar_url=row["avatar_url"],
        role=row["role"],
        email_verified=bool(
            row["email_verified"]
        ),
        is_active=bool(
            row["is_active"]
        ),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        last_login_at=row["last_login_at"],
    )


# ==================================================
# 04. DATABASE HELPERS
# ==================================================

def _get_user_by_id(
    connection,
    user_id: int,
):

    return connection.execute("""
        SELECT *
        FROM users
        WHERE id = ?
    """, (user_id,)).fetchone()


def _get_user_by_email(
    connection,
    email: str,
):

    return connection.execute("""
        SELECT *
        FROM users
        WHERE email = ?
    """, (email,)).fetchone()


def get_user(
    user_id: int,
) -> UserResponse:

    with database_session() as conn:

        row = _get_user_by_id(
            conn,
            user_id,
        )

        if row is None:

            raise UserNotFoundError(
                "User not found."
            )

        return build_user_response(row)


# ==================================================
# 05. AUDIT LOG
# ==================================================

def _write_audit_log(
    connection,
    actor_id: int | None,
    action: str,
    target_id: int | None = None,
) -> None:

    connection.execute("""
        INSERT INTO audit_logs (
            actor_id,
            action,
            target_type,
            target_id
        )
        VALUES (?, ?, ?, ?)
    """, (
        actor_id,
        action,
        "user",
        target_id,
    ))


# ==================================================
# 06. CREATE AUTH TOKEN
# ==================================================

def _issue_auth_token(
    connection,
    user_id: int,
    purpose: str,
) -> str:

    now = utc_now_string()

    expires_at = auth_token_expiration(
        purpose
    )

    # Invalidate previous unused tokens
    # of the same purpose.

    connection.execute("""
        UPDATE auth_tokens
        SET used_at = ?
        WHERE user_id = ?
          AND purpose = ?
          AND used_at IS NULL
    """, (
        now,
        user_id,
        purpose,
    ))

    token, token_hash = create_token_pair()

    connection.execute("""
        INSERT INTO auth_tokens (
            user_id,
            token_hash,
            purpose,
            expires_at
        )
        VALUES (?, ?, ?, ?)
    """, (
        user_id,
        token_hash,
        purpose,
        expires_at,
    ))

    return token


# ==================================================
# 07. REGISTER ACCOUNT
# ==================================================

def register_user(
    request: RegisterRequest,
) -> RegistrationResult:
    """
    Start email registration without storing a password.

    The email owner establishes the password during
    successful email verification.
    """

    with database_session() as conn:

        conn.execute("BEGIN IMMEDIATE")

        existing = _get_user_by_email(
            conn,
            str(request.email),
        )

        if existing is not None:

            raise DuplicateEmailError(
                "Email is already registered."
            )

        cursor = conn.execute("""
            INSERT INTO users (
                full_name,
                email,
                password_hash,
                role,
                email_verified,
                is_active
            )
            VALUES (?, ?, NULL, 'member', 0, 1)
        """, (
            request.full_name,
            str(request.email),
        ))

        user_id = cursor.lastrowid

        verification_token = _issue_auth_token(
            conn,
            user_id,
            "email_verification",
        )

        _write_audit_log(
            conn,
            user_id,
            "account_registered",
            user_id,
        )

        _write_audit_log(
            conn,
            user_id,
            "terms_accepted",
            user_id,
        )

        user = _get_user_by_id(
            conn,
            user_id,
        )

        return RegistrationResult(
            user=build_user_response(user),
            verification_token=verification_token,
        )


# ==================================================
# 08. VALIDATE AUTH TOKEN
# ==================================================

def _get_valid_auth_token(
    connection,
    token: str,
    purpose: str,
):

    if not is_valid_token_format(token):

        raise InvalidAuthTokenError(
            "Invalid or expired token."
        )

    token_hash = hash_token(token)

    row = connection.execute("""
        SELECT *
        FROM auth_tokens
        WHERE token_hash = ?
          AND purpose = ?
          AND used_at IS NULL
    """, (
        token_hash,
        purpose,
    )).fetchone()

    if (
        row is None
        or is_expired(row["expires_at"])
    ):

        raise InvalidAuthTokenError(
            "Invalid or expired token."
        )

    return row


# ==================================================
# 09. VERIFY EMAIL
# ==================================================

def _validate_pending_email_account(
    connection,
    user,
) -> None:

    if (
        user is None
        or user["is_active"] != 1
        or user["email_verified"] != 0
        or user["role"] != "member"
    ):

        raise InvalidAuthTokenError(
            "Invalid or expired token."
        )

    linked_identity = connection.execute("""
        SELECT 1
        FROM auth_identities
        WHERE user_id = ?
        LIMIT 1
    """, (
        user["id"],
    )).fetchone()

    if linked_identity is not None:

        raise InvalidAuthTokenError(
            "Invalid or expired token."
        )



def verify_email(
    request: VerifyEmailRequest,
) -> UserResponse:
    """
    Verify email ownership and establish a local password.

    Password replacement, token consumption, session
    revocation and account activation are transactional.
    """

    if not isinstance(
        request,
        VerifyEmailRequest,
    ):

        raise InvalidAuthTokenError(
            "Invalid email verification request."
        )

    token = request.token.get_secret_value()

    password = request.new_password.get_secret_value()

    confirmation = (
        request.confirm_password.get_secret_value()
    )

    if password != confirmation:

        raise InvalidAuthTokenError(
            "Invalid email verification request."
        )

    # Preliminary validation before expensive hashing.

    with database_session() as conn:

        token_row = _get_valid_auth_token(
            conn,
            token,
            "email_verification",
        )

        user = _get_user_by_id(
            conn,
            token_row["user_id"],
        )

        _validate_pending_email_account(
            conn,
            user,
        )

    # Do not hold a write transaction while hashing.

    password_hash = hash_password(password)

    with database_session() as conn:

        conn.execute("BEGIN IMMEDIATE")

        # Recheck token and account after hashing.

        token_row = _get_valid_auth_token(
            conn,
            token,
            "email_verification",
        )

        user_id = token_row["user_id"]

        user = _get_user_by_id(
            conn,
            user_id,
        )

        _validate_pending_email_account(
            conn,
            user,
        )

        now = utc_now_string()

        cursor = conn.execute("""
            UPDATE users

            SET password_hash = ?,
                email_verified = 1,
                updated_at = ?

            WHERE id = ?
              AND email_verified = 0
              AND is_active = 1
              AND role = 'member'
        """, (
            password_hash,
            now,
            user_id,
        ))

        if cursor.rowcount != 1:

            raise InvalidAuthTokenError(
                "Unable to verify email."
            )

        # Invalidate all outstanding authentication
        # tokens belonging to this pending account.

        conn.execute("""
            UPDATE auth_tokens
            SET used_at = ?
            WHERE user_id = ?
              AND used_at IS NULL
        """, (
            now,
            user_id,
        ))

        _revoke_all_sessions(
            conn,
            user_id,
        )

        _write_audit_log(
            conn,
            user_id,
            "password_established",
            user_id,
        )

        _write_audit_log(
            conn,
            user_id,
            "email_verified",
            user_id,
        )

        return build_user_response(
            _get_user_by_id(
                conn,
                user_id,
            )
        )


# ==================================================
# 10. RESEND EMAIL VERIFICATION
# ==================================================

def resend_verification(
    email: str,
) -> str | None:

    email = email.casefold().strip()

    with database_session() as conn:

        conn.execute("BEGIN IMMEDIATE")

        user = _get_user_by_email(
            conn,
            email,
        )

        if (
            user is None
            or user["email_verified"]
            or not user["is_active"]
        ):

            return None

        return _issue_auth_token(
            conn,
            user["id"],
            "email_verification",
        )


# ==================================================
# 11. CREATE USER SESSION
# ==================================================

def _create_session(
    connection,
    user_id: int,
    role: str,
    remember_me: bool,
) -> tuple[str, str]:

    token, token_hash = create_token_pair()

    expires_at = session_expiration(
        remember_me=remember_me,
        role=role,
    )

    connection.execute("""
        INSERT INTO user_sessions (
            user_id,
            token_hash,
            expires_at,
            last_seen_at
        )
        VALUES (?, ?, ?, ?)
    """, (
        user_id,
        token_hash,
        expires_at,
        utc_now_string(),
    ))

    return token, expires_at


# ==================================================
# 12. EMAIL LOGIN
# ==================================================

def login_user(
    request: LoginRequest,
) -> LoginResult:

    password = (
        request.password.get_secret_value()
    )

    with database_session() as conn:

        user = _get_user_by_email(
            conn,
            str(request.email),
        )

    stored_hash = (
        user["password_hash"]
        if user is not None
        else None
    )

    verified, updated_hash = (
        verify_and_update_password(
            password,
            stored_hash,
        )
    )

    if user is None or not verified:

        raise InvalidCredentialsError(
            "Invalid email or password."
        )

    with database_session() as conn:

        conn.execute("BEGIN IMMEDIATE")

        current = _get_user_by_id(
            conn,
            user["id"],
        )

        # Recheck account state after hashing
        # to avoid concurrent password changes.

        if (
            current is None
            or current["password_hash"] != stored_hash
        ):

            raise InvalidCredentialsError(
                "Invalid email or password."
            )

        if not current["is_active"]:

            raise AccountDisabledError(
                "Account is disabled."
            )

        if not current["email_verified"]:

            raise EmailNotVerifiedError(
                "Email verification required."
            )

        user_id = current["id"]

        now = utc_now_string()

        if updated_hash is not None:

            conn.execute("""
                UPDATE users
                SET password_hash = ?,
                    updated_at = ?
                WHERE id = ?
            """, (
                updated_hash,
                now,
                user_id,
            ))

        conn.execute("""
            UPDATE users
            SET last_login_at = ?
            WHERE id = ?
        """, (
            now,
            user_id,
        ))

        token, expires_at = _create_session(
            conn,
            user_id,
            current["role"],
            request.remember_me,
        )

        _write_audit_log(
            conn,
            user_id,
            "login_success",
            user_id,
        )

        return LoginResult(
            user=build_user_response(
                _get_user_by_id(
                    conn,
                    user_id,
                )
            ),
            session_token=token,
            expires_at=expires_at,
        )


# ==================================================
# 13. AUTHENTICATE SESSION
# ==================================================

def authenticate_session(
    token: str,
) -> UserResponse:

    if not is_valid_token_format(token):

        raise InvalidSessionError(
            "Invalid session."
        )

    token_hash = hash_token(token)

    with database_session() as conn:

        row = conn.execute("""
            SELECT
                users.*,
                user_sessions.expires_at
                    AS session_expires_at
            FROM user_sessions
            JOIN users
              ON users.id = user_sessions.user_id
            WHERE user_sessions.token_hash = ?
              AND user_sessions.revoked_at IS NULL
        """, (
            token_hash,
        )).fetchone()

        if (
            row is None
            or not row["is_active"]
            or not row["email_verified"]
            or is_expired(
                row["session_expires_at"]
            )
        ):

            raise InvalidSessionError(
                "Invalid or expired session."
            )

        return build_user_response(row)


# ==================================================
# 14. LOGOUT
# ==================================================

def logout_user(
    token: str,
) -> bool:

    if not is_valid_token_format(token):

        return False

    with database_session() as conn:

        conn.execute("BEGIN IMMEDIATE")

        row = conn.execute("""
            SELECT id, user_id
            FROM user_sessions
            WHERE token_hash = ?
              AND revoked_at IS NULL
        """, (
            hash_token(token),
        )).fetchone()

        if row is None:

            return False

        conn.execute("""
            UPDATE user_sessions
            SET revoked_at = ?
            WHERE id = ?
        """, (
            utc_now_string(),
            row["id"],
        ))

        _write_audit_log(
            conn,
            row["user_id"],
            "logout",
            row["user_id"],
        )

        return True


# ==================================================
# 15. REVOKE ALL USER SESSIONS
# ==================================================

def _revoke_all_sessions(
    connection,
    user_id: int,
) -> int:

    cursor = connection.execute("""
        UPDATE user_sessions
        SET revoked_at = ?
        WHERE user_id = ?
          AND revoked_at IS NULL
    """, (
        utc_now_string(),
        user_id,
    ))

    return cursor.rowcount


# ==================================================
# 16. REQUEST PASSWORD RESET
# ==================================================

def request_password_reset(
    email: str,
) -> str | None:

    email = email.casefold().strip()

    with database_session() as conn:

        conn.execute("BEGIN IMMEDIATE")

        user = _get_user_by_email(
            conn,
            email,
        )

        if (
            user is None
            or not user["is_active"]
            or not user["email_verified"]
            or user["password_hash"] is None
        ):

            return None

        return _issue_auth_token(
            conn,
            user["id"],
            "password_reset",
        )


# ==================================================
# 17. RESET PASSWORD
# ==================================================

def reset_password(
    request: ResetPasswordRequest,
) -> None:

    raw_token = (
        request.token.get_secret_value()
    )

    new_hash = hash_password(
        request.new_password.get_secret_value()
    )

    with database_session() as conn:

        conn.execute("BEGIN IMMEDIATE")

        token_row = _get_valid_auth_token(
            conn,
            raw_token,
            "password_reset",
        )

        user_id = token_row["user_id"]

        user = _get_user_by_id(
            conn,
            user_id,
        )

        if (
            user is None
            or not user["is_active"]
            or not user["email_verified"]
            or user["password_hash"] is None
        ):

            raise InvalidAuthTokenError(
                "Invalid or expired token."
            )

        now = utc_now_string()

        conn.execute("""
            UPDATE users
            SET password_hash = ?,
                updated_at = ?
            WHERE id = ?
        """, (
            new_hash,
            now,
            user_id,
        ))

        conn.execute("""
            UPDATE auth_tokens
            SET used_at = ?
            WHERE user_id = ?
              AND purpose = 'password_reset'
              AND used_at IS NULL
        """, (
            now,
            user_id,
        ))

        _revoke_all_sessions(
            conn,
            user_id,
        )

        _write_audit_log(
            conn,
            user_id,
            "password_reset",
            user_id,
        )


# ==================================================
# 18. CHANGE PASSWORD
# ==================================================

def change_password(
    user_id: int,
    request: ChangePasswordRequest,
) -> None:

    with database_session() as conn:

        user = _get_user_by_id(
            conn,
            user_id,
        )

    old_hash = (
        user["password_hash"]
        if user is not None
        else None
    )

    verified = verify_password(
        request.current_password.get_secret_value(),
        old_hash,
    )

    if user is None or not verified:

        raise InvalidCredentialsError(
            "Invalid current password."
        )

    new_hash = hash_password(
        request.new_password.get_secret_value()
    )

    with database_session() as conn:

        conn.execute("BEGIN IMMEDIATE")

        current = _get_user_by_id(
            conn,
            user_id,
        )

        if (
            current is None
            or not current["is_active"]
            or not current["email_verified"]
            or current["password_hash"] != old_hash
        ):

            raise InvalidCredentialsError(
                "Unable to change password."
            )

        now = utc_now_string()

        conn.execute("""
            UPDATE users
            SET password_hash = ?,
                updated_at = ?
            WHERE id = ?
        """, (
            new_hash,
            now,
            user_id,
        ))

        conn.execute("""
            UPDATE auth_tokens
            SET used_at = ?
            WHERE user_id = ?
              AND purpose = 'password_reset'
              AND used_at IS NULL
        """, (
            now,
            user_id,
        ))

        _revoke_all_sessions(
            conn,
            user_id,
        )

        _write_audit_log(
            conn,
            user_id,
            "password_changed",
            user_id,
        )


# ==================================================
# 19. UPDATE PROFILE
# ==================================================

def update_profile(
    user_id: int,
    request: UpdateProfileRequest,
) -> UserResponse:

    with database_session() as conn:

        conn.execute("BEGIN IMMEDIATE")

        user = _get_user_by_id(
            conn,
            user_id,
        )

        if user is None:

            raise UserNotFoundError(
                "User not found."
            )

        if not user["is_active"]:

            raise AccountDisabledError(
                "Account is disabled."
            )

        if not user["email_verified"]:

            raise EmailNotVerifiedError(
                "Email verification required."
            )

        conn.execute("""
            UPDATE users
            SET full_name = ?,
                avatar_url = CASE WHEN ? THEN ? ELSE avatar_url END,
                updated_at = ?
            WHERE id = ?
        """, (
            request.full_name,
            "avatar_data" in request.model_fields_set,
            request.avatar_data,
            utc_now_string(),
            user_id,
        ))

        _write_audit_log(
            conn,
            user_id,
            "profile_updated",
            user_id,
        )

        return build_user_response(
            _get_user_by_id(
                conn,
                user_id,
            )
        )
