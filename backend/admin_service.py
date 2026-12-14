"""
FloodCanTho Administration Service.

Version: 1.0

Responsibilities:
- Super administrator authorization.
- Account statistics and search.
- Moderator role management.
- Account activation and deactivation.
- Session and token revocation.
- Transactional administrative audit logging.

All administrative mutations require an active
and verified super administrator.
"""

import json

from pydantic import ValidationError

from backend.database import database_session

from backend.auth_security import utc_now_string

from backend.admin_schemas import (
    AdminUserResponse,
    AdminUserListResponse,
    AdminUserFilter,
    AdminRoleUpdateRequest,
    AdminAccountStatusRequest,
    AdminActionResponse,
    AdminDashboardResponse,
    AdminAuditLogResponse,
    AdminAuditLogListResponse,
    AdminAuditLogFilter,
)


# ==================================================
# 01. ADMINISTRATION EXCEPTIONS
# ==================================================

class AdminServiceError(Exception):
    """Administration operation failed."""


class AdminPermissionError(AdminServiceError):
    """Super administrator permission required."""


class AdminUserNotFoundError(AdminServiceError):
    """Target account does not exist."""


class ProtectedAccountError(AdminServiceError):
    """Protected administrator account."""


class InvalidAdminOperationError(AdminServiceError):
    """Invalid administrative operation."""


# ==================================================
# 02. SHARED CONFIGURATION
# ==================================================

MANAGEABLE_ROLES = frozenset({
    "member",
    "moderator",
})

USER_ROLES = frozenset({
    "member",
    "moderator",
    "super_admin",
})

USER_SELECT = """
    SELECT
        u.id,
        u.full_name,
        u.email,
        u.avatar_url,
        u.role,
        u.email_verified,
        u.is_active,
        u.created_at,
        u.updated_at,
        u.last_login_at,

        CASE
            WHEN u.password_hash IS NOT NULL
            THEN 1
            ELSE 0
        END AS has_local_password,

        EXISTS (
            SELECT 1
            FROM auth_identities AS ai
            WHERE ai.user_id = u.id
              AND ai.provider = 'google'
        ) AS google_connected

    FROM users AS u
"""


# ==================================================
# 03. IDENTIFIER VALIDATION
# ==================================================

def validate_id(value: int) -> None:

    if (
        type(value) is not int
        or value <= 0
        or value > 9223372036854775807
    ):

        raise InvalidAdminOperationError(
            "Invalid account identifier."
        )


# ==================================================
# 04. SUPER ADMIN AUTHORIZATION
# ==================================================

def require_super_admin(
    connection,
    actor_id: int,
):

    validate_id(actor_id)

    actor = connection.execute("""
        SELECT
            id,
            role,
            is_active,
            email_verified
        FROM users
        WHERE id = ?
    """, (actor_id,)).fetchone()

    if (
        actor is None
        or actor["role"] != "super_admin"
        or actor["is_active"] != 1
        or actor["email_verified"] != 1
    ):

        raise AdminPermissionError(
            "Super administrator permission required."
        )

    return actor


# ==================================================
# 05. ACCOUNT RESPONSE BUILDER
# ==================================================

def build_admin_user_response(
    row,
) -> AdminUserResponse:

    return AdminUserResponse(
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
        has_local_password=bool(
            row["has_local_password"]
        ),
        google_connected=bool(
            row["google_connected"]
        ),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        last_login_at=row["last_login_at"],
    )


def get_user_row(
    connection,
    user_id: int,
):

    validate_id(user_id)

    row = connection.execute(
        USER_SELECT + " WHERE u.id = ?",
        (user_id,),
    ).fetchone()

    if row is None:

        raise AdminUserNotFoundError(
            "Account not found."
        )

    return row


# ==================================================
# 06. PROTECTED ACCOUNT VALIDATION
# ==================================================

def require_manageable_account(
    actor_id: int,
    target,
) -> None:

    if (
        target["id"] == actor_id
        or target["role"] == "super_admin"
    ):

        raise ProtectedAccountError(
            "Super administrator account is protected."
        )

    if target["role"] not in MANAGEABLE_ROLES:

        raise InvalidAdminOperationError(
            "Account role cannot be managed."
        )


# ==================================================
# 07. SESSION AND TOKEN REVOCATION
# ==================================================

def revoke_account_credentials(
    connection,
    user_id: int,
    now: str,
) -> int:

    cursor = connection.execute("""
        UPDATE user_sessions
        SET revoked_at = ?
        WHERE user_id = ?
          AND revoked_at IS NULL
    """, (
        now,
        user_id,
    ))

    sessions_revoked = cursor.rowcount

    connection.execute("""
        UPDATE auth_tokens
        SET used_at = ?
        WHERE user_id = ?
          AND used_at IS NULL
    """, (
        now,
        user_id,
    ))

    return sessions_revoked


# ==================================================
# 08. ADMINISTRATIVE AUDIT LOGGING
# ==================================================

def write_admin_audit(
    connection,
    *,
    actor_id: int,
    action: str,
    target_id: int,
    details: dict,
    created_at: str,
) -> None:

    connection.execute("""
        INSERT INTO audit_logs (
            actor_id,
            action,
            target_type,
            target_id,
            details,
            created_at
        )
        VALUES (?, ?, 'user', ?, ?, ?)
    """, (
        actor_id,
        action,
        target_id,
        json.dumps(
            details,
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        created_at,
    ))


# ==================================================
# 09. ADMIN DASHBOARD
# ==================================================

def get_admin_dashboard(
    actor_id: int,
) -> AdminDashboardResponse:

    with database_session() as connection:

        connection.execute("BEGIN")

        require_super_admin(
            connection,
            actor_id,
        )

        statistics = connection.execute("""
            SELECT

                COUNT(*) AS total_users,

                COUNT(
                    CASE WHEN role = 'member'
                    THEN 1 END
                ) AS members,

                COUNT(
                    CASE WHEN role = 'moderator'
                    THEN 1 END
                ) AS moderators,

                COUNT(
                    CASE WHEN role = 'super_admin'
                    THEN 1 END
                ) AS super_admins,

                COUNT(
                    CASE WHEN is_active = 1
                    THEN 1 END
                ) AS active_users,

                COUNT(
                    CASE WHEN is_active = 0
                    THEN 1 END
                ) AS inactive_users,

                COUNT(
                    CASE WHEN email_verified = 1
                    THEN 1 END
                ) AS verified_users,

                COUNT(
                    CASE WHEN email_verified = 0
                    THEN 1 END
                ) AS unverified_users,

                COUNT(password_hash)
                    AS local_password_users

            FROM users
        """).fetchone()

        google_users = connection.execute("""
            SELECT COUNT(DISTINCT user_id)
            FROM auth_identities
            WHERE provider = 'google'
        """).fetchone()[0]

        now = utc_now_string()

        active_sessions = connection.execute("""
            SELECT COUNT(*)
            FROM user_sessions AS s
            JOIN users AS u
                ON u.id = s.user_id
            WHERE s.revoked_at IS NULL
              AND s.expires_at > ?
              AND u.is_active = 1
              AND u.email_verified = 1
        """, (now,)).fetchone()[0]

        return AdminDashboardResponse(
            **dict(statistics),
            google_users=google_users,
            active_sessions=active_sessions,
        )


# ==================================================
# 10. SAFE SEARCH QUERY BUILDER
# ==================================================

def escape_like(value: str) -> str:

    return (
        value
        .replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def build_user_filters(
    filters: AdminUserFilter,
):

    conditions = []

    parameters = []

    if filters.search:

        search = (
            "%"
            + escape_like(filters.search)
            + "%"
        )

        conditions.append("""
            (
                u.full_name LIKE ? ESCAPE '\\'
                OR u.email LIKE ? ESCAPE '\\'
            )
        """)

        parameters.extend([
            search,
            search,
        ])

    if filters.role is not None:

        conditions.append("u.role = ?")

        parameters.append(filters.role)

    if filters.status is not None:

        conditions.append("u.is_active = ?")

        parameters.append(
            int(filters.status == "active")
        )

    if filters.verification is not None:

        conditions.append(
            "u.email_verified = ?"
        )

        parameters.append(
            int(
                filters.verification
                == "verified"
            )
        )

    where = (
        " WHERE " + " AND ".join(conditions)
        if conditions
        else ""
    )

    return where, parameters


# ==================================================
# 11. LIST USERS
# ==================================================

def list_users(
    actor_id: int,
    filters: AdminUserFilter,
) -> AdminUserListResponse:

    if not isinstance(
        filters,
        AdminUserFilter,
    ):

        raise InvalidAdminOperationError(
            "Invalid account filters."
        )

    where, parameters = build_user_filters(
        filters
    )

    with database_session() as connection:

        connection.execute("BEGIN")

        require_super_admin(
            connection,
            actor_id,
        )

        total = connection.execute(
            "SELECT COUNT(*) FROM users AS u"
            + where,
            parameters,
        ).fetchone()[0]

        rows = connection.execute(
            USER_SELECT
            + where
            + """
                ORDER BY
                    u.created_at DESC,
                    u.id DESC
                LIMIT ? OFFSET ?
            """,
            [
                *parameters,
                filters.limit,
                filters.offset,
            ],
        ).fetchall()

        return AdminUserListResponse(
            items=[
                build_admin_user_response(row)
                for row in rows
            ],
            total=total,
            limit=filters.limit,
            offset=filters.offset,
        )


# ==================================================
# 12. GET USER DETAIL
# ==================================================

def get_user_detail(
    actor_id: int,
    user_id: int,
) -> AdminUserResponse:

    with database_session() as connection:

        connection.execute("BEGIN")

        require_super_admin(
            connection,
            actor_id,
        )

        row = get_user_row(
            connection,
            user_id,
        )

        return build_admin_user_response(row)


# ==================================================
# 13. UPDATE USER ROLE
# ==================================================

def update_user_role(
    actor_id: int,
    user_id: int,
    request: AdminRoleUpdateRequest,
) -> AdminActionResponse:

    if not isinstance(
        request,
        AdminRoleUpdateRequest,
    ):

        raise InvalidAdminOperationError(
            "Invalid role update request."
        )

    if request.role not in MANAGEABLE_ROLES:

        raise InvalidAdminOperationError(
            "Requested role is not permitted."
        )

    with database_session() as connection:

        connection.execute("BEGIN IMMEDIATE")

        require_super_admin(
            connection,
            actor_id,
        )

        target = get_user_row(
            connection,
            user_id,
        )

        require_manageable_account(
            actor_id,
            target,
        )

        previous_role = target["role"]

        if previous_role == request.role:

            return AdminActionResponse(
                message="Account role is unchanged.",
                action="no_change",
                user=build_admin_user_response(
                    target
                ),
                sessions_revoked=0,
            )

        if request.role == "moderator":

            if (
                target["is_active"] != 1
                or target["email_verified"] != 1
            ):

                raise InvalidAdminOperationError(
                    "Only active and verified accounts "
                    "can become moderators."
                )

        now = utc_now_string()

        cursor = connection.execute("""
            UPDATE users
            SET role = ?,
                updated_at = ?
            WHERE id = ?
              AND role = ?
              AND role != 'super_admin'
        """, (
            request.role,
            now,
            user_id,
            previous_role,
        ))

        if cursor.rowcount != 1:

            raise InvalidAdminOperationError(
                "Account role update failed."
            )

        sessions_revoked = (
            revoke_account_credentials(
                connection,
                user_id,
                now,
            )
        )

        write_admin_audit(
            connection,
            actor_id=actor_id,
            action="role_updated",
            target_id=user_id,
            details={
                "reason": request.reason,
                "previous_role": previous_role,
                "new_role": request.role,
                "sessions_revoked": sessions_revoked,
            },
            created_at=now,
        )

        updated = get_user_row(
            connection,
            user_id,
        )

        return AdminActionResponse(
            message="Account role updated.",
            action="role_updated",
            user=build_admin_user_response(
                updated
            ),
            sessions_revoked=sessions_revoked,
        )


# ==================================================
# 14. LOCK OR UNLOCK ACCOUNT
# ==================================================

def update_account_status(
    actor_id: int,
    user_id: int,
    request: AdminAccountStatusRequest,
) -> AdminActionResponse:

    if not isinstance(
        request,
        AdminAccountStatusRequest,
    ):

        raise InvalidAdminOperationError(
            "Invalid account status request."
        )

    if type(request.is_active) is not bool:

        raise InvalidAdminOperationError(
            "Invalid account status."
        )

    with database_session() as connection:

        connection.execute("BEGIN IMMEDIATE")

        require_super_admin(
            connection,
            actor_id,
        )

        target = get_user_row(
            connection,
            user_id,
        )

        require_manageable_account(
            actor_id,
            target,
        )

        previous_active = bool(
            target["is_active"]
        )

        if previous_active == request.is_active:

            return AdminActionResponse(
                message="Account status is unchanged.",
                action="no_change",
                user=build_admin_user_response(
                    target
                ),
                sessions_revoked=0,
            )

        now = utc_now_string()

        cursor = connection.execute("""
            UPDATE users
            SET is_active = ?,
                updated_at = ?
            WHERE id = ?
              AND is_active = ?
              AND role != 'super_admin'
        """, (
            int(request.is_active),
            now,
            user_id,
            int(previous_active),
        ))

        if cursor.rowcount != 1:

            raise InvalidAdminOperationError(
                "Account status update failed."
            )

        sessions_revoked = (
            revoke_account_credentials(
                connection,
                user_id,
                now,
            )
        )

        action = (
            "account_unlocked"
            if request.is_active
            else "account_locked"
        )

        write_admin_audit(
            connection,
            actor_id=actor_id,
            action=action,
            target_id=user_id,
            details={
                "reason": request.reason,
                "previous_active": previous_active,
                "new_active": request.is_active,
                "sessions_revoked": sessions_revoked,
            },
            created_at=now,
        )

        updated = get_user_row(
            connection,
            user_id,
        )

        return AdminActionResponse(
            message=(
                "Account unlocked."
                if request.is_active
                else "Account locked."
            ),
            action=action,
            user=build_admin_user_response(
                updated
            ),
            sessions_revoked=sessions_revoked,
        )


# ==================================================
# 15. SAFE AUDIT DETAIL EXTRACTION
# ==================================================

def parse_audit_details(
    raw_details,
) -> dict:

    if (
        not isinstance(raw_details, str)
        or len(raw_details) > 10000
    ):

        return {}

    try:

        details = json.loads(raw_details)

    except (ValueError, TypeError, RecursionError):

        return {}

    if not isinstance(details, dict):

        return {}

    result = {}

    reason = details.get("reason")

    if (
        isinstance(reason, str)
        and len(reason) <= 500
    ):

        result["reason"] = reason

    for field in (
        "previous_role",
        "new_role",
    ):

        value = details.get(field)

        if (
            isinstance(value, str)
            and value in USER_ROLES
        ):

            result[field] = value

    for field in (
        "previous_active",
        "new_active",
    ):

        value = details.get(field)

        if type(value) is bool:

            result[field] = value

    return result


# ==================================================
# 16. AUDIT RESPONSE BUILDER
# ==================================================

def build_audit_response(
    row,
) -> AdminAuditLogResponse:

    details = {}

    if row["action"] in (
        "role_updated",
        "account_locked",
        "account_unlocked",
    ):

        details = parse_audit_details(
            row["details"]
        )

    return AdminAuditLogResponse(
        id=row["id"],
        actor_id=row["actor_id"],
        actor_name=row["actor_name"],
        action=row["action"],
        target_type=row["target_type"],
        target_id=row["target_id"],
        created_at=row["created_at"],
        **details,
    )


# ==================================================
# 17. AUDIT LOG FILTERING
# ==================================================

def list_audit_logs(
    actor_id: int,
    filters: AdminAuditLogFilter,
) -> AdminAuditLogListResponse:

    if not isinstance(
        filters,
        AdminAuditLogFilter,
    ):

        raise InvalidAdminOperationError(
            "Invalid audit filters."
        )

    conditions = []

    parameters = []

    for field in (
        "actor_id",
        "target_id",
        "target_type",
        "action",
    ):

        value = getattr(filters, field)

        if value is not None:

            conditions.append(
                f"a.{field} = ?"
            )

            parameters.append(value)

    where = (
        " WHERE " + " AND ".join(conditions)
        if conditions
        else ""
    )

    with database_session() as connection:

        connection.execute("BEGIN")

        require_super_admin(
            connection,
            actor_id,
        )

        total = connection.execute(
            "SELECT COUNT(*) FROM audit_logs AS a"
            + where,
            parameters,
        ).fetchone()[0]

        rows = connection.execute(
            """
                SELECT
                    a.id,
                    a.actor_id,
                    u.full_name AS actor_name,
                    a.action,
                    a.target_type,
                    a.target_id,
                    a.details,
                    a.created_at

                FROM audit_logs AS a

                LEFT JOIN users AS u
                    ON u.id = a.actor_id
            """
            + where
            + """
                ORDER BY
                    a.created_at DESC,
                    a.id DESC
                LIMIT ? OFFSET ?
            """,
            [
                *parameters,
                filters.limit,
                filters.offset,
            ],
        ).fetchall()

        return AdminAuditLogListResponse(
            items=[
                build_audit_response(row)
                for row in rows
            ],
            total=total,
            limit=filters.limit,
            offset=filters.offset,
        )
