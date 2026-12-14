"""
FloodCanTho Community Security V2.

Responsibilities:
- Validate sessions inside database transactions.
- Enforce account status and role permissions.
- Validate database identifiers.
- Record community audit events.
"""

import json

from backend.auth_security import (
    hash_token,
    is_valid_token_format,
    is_expired,
    utc_now_string,
)


# ==================================================
# 01. SECURITY CONFIGURATION
# ==================================================

MAX_DATABASE_ID = 9223372036854775807

ROLE_LEVELS = {
    "member": 1,
    "moderator": 2,
    "super_admin": 3,
}

COMMUNITY_TARGET_TYPES = {
    "report",
    "video",
}

COMMUNITY_AUDIT_ACTIONS = {
    "report_created",
    "report_updated",
    "report_approved",
    "report_rejected",
    "report_hidden",
    "report_restored",
    "video_created",
    "video_updated",
    "video_hidden",
    "video_restored",
}


# ==================================================
# 02. SECURITY EXCEPTIONS
# ==================================================

class CommunitySecurityError(RuntimeError):
    """Base community security exception."""


class CommunityAuthenticationError(
    CommunitySecurityError
):
    """Invalid, expired or revoked session."""


class CommunityPermissionError(
    CommunitySecurityError
):
    """Insufficient account permissions."""


class CommunityInvalidIDError(
    CommunitySecurityError
):
    """Invalid database identifier."""


# ==================================================
# 03. DATABASE IDENTIFIER VALIDATION
# ==================================================

def validate_id(value: int) -> int:

    if (
        type(value) is not int
        or value < 1
        or value > MAX_DATABASE_ID
    ):

        raise CommunityInvalidIDError(
            "Invalid database identifier."
        )

    return value


# ==================================================
# 04. SESSION AUTHORIZATION
# ==================================================

def require_active_session(
    connection,
    session_token: str,
    minimum_role: str = "member",
) -> dict:

    if not connection.in_transaction:

        raise CommunitySecurityError(
            "An active transaction is required."
        )

    if minimum_role not in ROLE_LEVELS:

        raise CommunitySecurityError(
            "Invalid minimum role configuration."
        )

    if not is_valid_token_format(session_token):

        raise CommunityAuthenticationError(
            "Invalid or expired session."
        )

    token_hash = hash_token(session_token)

    row = connection.execute("""
        SELECT
            u.id,
            u.full_name,
            u.email,
            u.role,
            u.email_verified,
            u.is_active,
            s.expires_at AS session_expires_at
        FROM user_sessions AS s
        INNER JOIN users AS u
            ON u.id = s.user_id
        WHERE s.token_hash = ?
          AND s.revoked_at IS NULL
    """, (token_hash,)).fetchone()

    if (
        row is None
        or row["is_active"] != 1
        or row["email_verified"] != 1
        or is_expired(row["session_expires_at"])
    ):

        raise CommunityAuthenticationError(
            "Invalid or expired session."
        )

    role = row["role"]

    if role not in ROLE_LEVELS:

        raise CommunityPermissionError(
            "Invalid account role."
        )

    if ROLE_LEVELS[role] < ROLE_LEVELS[minimum_role]:

        raise CommunityPermissionError(
            "Insufficient permissions."
        )

    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "email": row["email"],
        "role": role,
    }


# ==================================================
# 05. MEMBER AUTHORIZATION
# ==================================================

def require_active_member(
    connection,
    session_token: str,
) -> dict:

    return require_active_session(
        connection,
        session_token,
        minimum_role="member",
    )


# ==================================================
# 06. MODERATOR AUTHORIZATION
# ==================================================

def require_active_moderator(
    connection,
    session_token: str,
) -> dict:

    return require_active_session(
        connection,
        session_token,
        minimum_role="moderator",
    )


# ==================================================
# 07. SUPER ADMIN AUTHORIZATION
# ==================================================

def require_active_super_admin(
    connection,
    session_token: str,
) -> dict:

    return require_active_session(
        connection,
        session_token,
        minimum_role="super_admin",
    )


# ==================================================
# 08. COMMUNITY AUDIT LOG
# ==================================================

def write_community_audit(
    connection,
    *,
    actor_id: int,
    action: str,
    target_type: str,
    target_id: int,
    details: dict | None = None,
) -> int:

    if not connection.in_transaction:

        raise CommunitySecurityError(
            "An active transaction is required."
        )

    actor_id = validate_id(actor_id)

    target_id = validate_id(target_id)

    if action not in COMMUNITY_AUDIT_ACTIONS:

        raise CommunitySecurityError(
            "Unsupported community audit action."
        )

    if target_type not in COMMUNITY_TARGET_TYPES:

        raise CommunitySecurityError(
            "Unsupported community target type."
        )

    if not action.startswith(target_type + "_"):

        raise CommunitySecurityError(
            "Audit action and target mismatch."
        )

    allowed_fields = {
        "previous_status",
        "new_status",
        "previous_revision",
        "new_revision",
        "report_revision",
        "previous_hidden",
        "new_hidden",
        "previous_active",
        "new_active",
        "reason",
        "image_count",
    }

    if details is None:

        details = {}

    if not isinstance(details, dict):

        raise CommunitySecurityError(
            "Invalid audit metadata."
        )

    if not set(details).issubset(allowed_fields):

        raise CommunitySecurityError(
            "Unsupported audit metadata."
        )

    clean_details = {}

    for key, value in details.items():

        if key == "reason":

            if value is None:

                continue

            if (
                not isinstance(value, str)
                or len(value) > 1000
            ):

                raise CommunitySecurityError(
                    "Invalid audit reason."
                )

            clean_details[key] = value

        elif key in (
            "previous_status",
            "new_status",
        ):

            if value not in (
                "pending",
                "approved",
                "rejected",
            ):

                raise CommunitySecurityError(
                    "Invalid audit report status."
                )

            clean_details[key] = value

        elif key in (
            "previous_hidden",
            "new_hidden",
            "previous_active",
            "new_active",
        ):

            if type(value) is not bool:

                raise CommunitySecurityError(
                    "Invalid audit Boolean value."
                )

            clean_details[key] = value

        else:

            if (
                type(value) is not int
                or value < 0
                or value > MAX_DATABASE_ID
                or (
                    key != "image_count"
                    and value == 0
                )
            ):

                raise CommunitySecurityError(
                    "Invalid audit numeric value."
                )

            clean_details[key] = value

    payload = json.dumps(
        clean_details,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )

    if len(payload) > 10000:

        raise CommunitySecurityError(
            "Audit metadata exceeds size limit."
        )

    cursor = connection.execute("""
        INSERT INTO audit_logs(
            actor_id,
            action,
            target_type,
            target_id,
            details,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        actor_id,
        action,
        target_type,
        target_id,
        payload,
        utc_now_string(),
    ))

    return cursor.lastrowid
