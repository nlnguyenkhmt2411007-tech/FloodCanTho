"""
FloodCanTho Community Moderation Service V2.

Responsibilities:
- Moderator and Super Admin authorization.
- Administrative report filtering.
- Revision-based report moderation.
- Report visibility management.
- Private administrative image access.
- Transactional moderation history and audit logs.
- Post-commit email notifications.
"""

import logging

from backend.database import database_session

from backend import email_service

from backend.auth_security import utc_now_string

from backend.community_security import (
    validate_id,
    require_active_moderator,
    write_community_audit,
    CommunityPermissionError,
)

from backend.community_ownership import (
    CommunityReportNotFoundError,
    CommunityImageNotFoundError,
    CommunityRevisionConflictError,
    get_latest_verification,
)

from backend.community_schemas import (
    CommunityReportFilter,
    CommunityReportAdminResponse,
    CommunityReportAdminListResponse,
    CommunityReportModerationRequest,
    CommunityReportVisibilityRequest,
    CommunityModerationResponse,
)


# ==================================================
# 01. CONFIGURATION
# ==================================================

logger = logging.getLogger(__name__)

ADMIN_REPORT_SELECT = """
    SELECT
        r.*,
        u.full_name AS owner_name
    FROM flood_reports AS r
    LEFT JOIN users AS u
        ON u.id = r.user_id
"""


# ==================================================
# 02. SERVICE EXCEPTIONS
# ==================================================

class CommunityModerationError(RuntimeError):
    """Base moderation service exception."""


class CommunityModerationStateError(
    CommunityModerationError
):
    """Invalid report state for moderation."""


# ==================================================
# 03. SEARCH ESCAPING
# ==================================================

def escape_like(value: str) -> str:

    return (
        value
        .replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


# ==================================================
# 04. ADMINISTRATIVE IMAGE METADATA
# ==================================================

def get_admin_report_images(
    connection,
    report_id: int,
) -> list[dict]:

    rows = connection.execute("""
        SELECT
            id,
            report_id,
            mime_type,
            file_size_bytes,
            uploaded_at
        FROM report_images
        WHERE report_id = ?
        ORDER BY id ASC
    """, (report_id,)).fetchall()

    images = []

    for row in rows:

        image = dict(row)

        image["image_url"] = (
            f"/api/community/admin/images/{image['id']}"
        )

        images.append(image)

    return images


# ==================================================
# 05. SERIALIZE ADMINISTRATIVE REPORT
# ==================================================

def serialize_admin_report(
    connection,
    row,
) -> CommunityReportAdminResponse:

    report = dict(row)

    report["images"] = get_admin_report_images(
        connection,
        report["id"],
    )

    report["latest_verification"] = (
        get_latest_verification(
            connection,
            report["id"],
            report["revision"],
        )
    )

    return CommunityReportAdminResponse.model_validate(
        report
    )


# ==================================================
# 06. REQUIRE EXISTING REPORT
# ==================================================

def require_report(
    connection,
    report_id: int,
):

    report_id = validate_id(report_id)

    row = connection.execute("""
        SELECT *
        FROM flood_reports
        WHERE id = ?
    """, (report_id,)).fetchone()

    if row is None:

        raise CommunityReportNotFoundError(
            "Flood report not found."
        )

    return row


# ==================================================
# 07. VALIDATE REPORT REVISION
# ==================================================

def require_matching_revision(
    row,
    expected_revision: int,
) -> None:

    if row["revision"] != expected_revision:

        raise CommunityRevisionConflictError(
            "Report has changed. Reload before moderation."
        )


# ==================================================
# 08. PREVENT SELF-MODERATION
# ==================================================

def prevent_self_moderation(
    row,
    actor_id: int,
) -> None:

    if row["user_id"] == actor_id:

        raise CommunityPermissionError(
            "You cannot moderate your own report."
        )


# ==================================================
# 09. BUILD ADMINISTRATIVE FILTERS
# ==================================================

def build_report_filters(
    filters: CommunityReportFilter,
) -> tuple[str, list]:

    conditions = []

    parameters = []

    if filters.status is not None:

        conditions.append("r.status = ?")

        parameters.append(filters.status)

    if filters.severity is not None:

        conditions.append("r.severity = ?")

        parameters.append(filters.severity)

    if filters.user_id is not None:

        conditions.append("r.user_id = ?")

        parameters.append(filters.user_id)

    if filters.visibility is not None:

        conditions.append("r.is_hidden = ?")

        parameters.append(
            1 if filters.visibility == "hidden" else 0
        )

    if filters.search:

        pattern = (
            "%" + escape_like(filters.search) + "%"
        )

        conditions.append("""
            (
                r.location_name LIKE ? ESCAPE '\\'
                OR COALESCE(r.description, '')
                    LIKE ? ESCAPE '\\'
                OR COALESCE(u.full_name, '')
                    LIKE ? ESCAPE '\\'
            )
        """)

        parameters.extend(
            [pattern, pattern, pattern]
        )

    where_clause = ""

    if conditions:

        where_clause = (
            " WHERE " + " AND ".join(conditions)
        )

    return where_clause, parameters


# ==================================================
# 10. LIST ADMINISTRATIVE REPORTS
# ==================================================

def list_admin_reports(
    session_token: str,
    filters: CommunityReportFilter | None = None,
) -> CommunityReportAdminListResponse:

    if filters is None:

        filters = CommunityReportFilter()

    with database_session() as connection:

        connection.execute("BEGIN")

        require_active_moderator(
            connection,
            session_token,
        )

        where_clause, parameters = (
            build_report_filters(filters)
        )

        total = connection.execute(
            f"""
            SELECT COUNT(*)
            FROM flood_reports AS r
            LEFT JOIN users AS u
                ON u.id = r.user_id
            {where_clause}
            """,
            parameters,
        ).fetchone()[0]

        rows = connection.execute(
            ADMIN_REPORT_SELECT
            + where_clause
            + """
                ORDER BY r.created_at DESC, r.id DESC
                LIMIT ? OFFSET ?
            """,
            (
                *parameters,
                filters.limit,
                filters.offset,
            ),
        ).fetchall()

        reports = [
            serialize_admin_report(
                connection,
                row,
            )
            for row in rows
        ]

        response = CommunityReportAdminListResponse(
            total=total,
            limit=filters.limit,
            offset=filters.offset,
            reports=reports,
        )

    return response


# ==================================================
# 11. GET ADMINISTRATIVE REPORT
# ==================================================

def get_admin_report(
    session_token: str,
    report_id: int,
) -> CommunityReportAdminResponse:

    report_id = validate_id(report_id)

    with database_session() as connection:

        connection.execute("BEGIN")

        require_active_moderator(
            connection,
            session_token,
        )

        row = connection.execute(
            ADMIN_REPORT_SELECT
            + " WHERE r.id = ?",
            (report_id,),
        ).fetchone()

        if row is None:

            raise CommunityReportNotFoundError(
                "Flood report not found."
            )

        response = serialize_admin_report(
            connection,
            row,
        )

    return response


# ==================================================
# 12. PREPARE OWNER NOTIFICATION
# ==================================================

def get_notification_recipient(
    connection,
    user_id: int | None,
) -> dict | None:

    if user_id is None:

        return None

    row = connection.execute("""
        SELECT full_name, email
        FROM users
        WHERE id = ?
          AND is_active = 1
          AND email_verified = 1
    """, (user_id,)).fetchone()

    return dict(row) if row else None


# ==================================================
# 13. DELIVER MODERATION NOTIFICATION
# ==================================================

def deliver_moderation_notification(
    recipient: dict | None,
    decision: str,
    location_name: str,
    note: str | None,
) -> None:

    if recipient is None:

        return

    try:

        if decision == "approved":

            email_service.send_report_approved_email(
                recipient["email"],
                recipient["full_name"],
                location_name,
            )

        elif decision == "rejected":

            email_service.send_report_rejected_email(
                recipient["email"],
                recipient["full_name"],
                location_name,
                note or "Report rejected.",
            )

    except email_service.EmailServiceError:

        # Moderation is already committed.
        # Email failure must not reverse it.

        logger.warning(
            "Community moderation notification failed."
        )


# ==================================================
# 14. APPROVE OR REJECT REPORT
# ==================================================

def moderate_report(
    session_token: str,
    report_id: int,
    data: CommunityReportModerationRequest,
) -> CommunityModerationResponse:

    report_id = validate_id(report_id)

    recipient = None

    location_name = None

    with database_session() as connection:

        connection.execute("BEGIN IMMEDIATE")

        actor = require_active_moderator(
            connection,
            session_token,
        )

        row = require_report(
            connection,
            report_id,
        )

        prevent_self_moderation(
            row,
            actor["id"],
        )

        require_matching_revision(
            row,
            data.expected_revision,
        )

        previous_status = row["status"]

        revision = row["revision"]

        is_hidden = bool(row["is_hidden"])

        if previous_status == data.decision:

            return CommunityModerationResponse(
                report_id=report_id,
                revision=revision,
                status=previous_status,
                is_hidden=is_hidden,
                action="no_change",
                message="Report already has this status.",
            )

        if previous_status != "pending":

            raise CommunityModerationStateError(
                "Only pending reports can be moderated."
            )

        now = utc_now_string()

        cursor = connection.execute("""
            UPDATE flood_reports
            SET
                status = ?,
                updated_at = ?
            WHERE id = ?
              AND revision = ?
              AND status = 'pending'
        """, (
            data.decision,
            now,
            report_id,
            revision,
        ))

        if cursor.rowcount != 1:

            raise CommunityRevisionConflictError(
                "Report has changed."
            )

        connection.execute("""
            INSERT INTO report_verifications (
                report_id,
                decision,
                note,
                verified_at,
                admin_id,
                report_revision
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            report_id,
            data.decision,
            data.note,
            now,
            actor["id"],
            revision,
        ))

        write_community_audit(
            connection,
            actor_id=actor["id"],
            action=f"report_{data.decision}",
            target_type="report",
            target_id=report_id,
            details={
                "previous_status": previous_status,
                "new_status": data.decision,
                "report_revision": revision,
                "reason": data.note,
            },
        )

        recipient = get_notification_recipient(
            connection,
            row["user_id"],
        )

        location_name = row["location_name"]

        response = CommunityModerationResponse(
            report_id=report_id,
            revision=revision,
            status=data.decision,
            is_hidden=is_hidden,
            action=data.decision,
            message="Report moderation completed.",
        )

    # The database transaction has committed here.

    deliver_moderation_notification(
        recipient,
        data.decision,
        location_name,
        data.note,
    )

    return response


# ==================================================
# 15. REPORT VISIBILITY MANAGEMENT
# ==================================================

def update_report_visibility(
    session_token: str,
    report_id: int,
    data: CommunityReportVisibilityRequest,
) -> CommunityModerationResponse:

    report_id = validate_id(report_id)

    with database_session() as connection:

        connection.execute("BEGIN IMMEDIATE")

        actor = require_active_moderator(
            connection,
            session_token,
        )

        row = require_report(
            connection,
            report_id,
        )

        prevent_self_moderation(
            row,
            actor["id"],
        )

        require_matching_revision(
            row,
            data.expected_revision,
        )

        previous_hidden = bool(
            row["is_hidden"]
        )

        if previous_hidden == data.is_hidden:

            return CommunityModerationResponse(
                report_id=report_id,
                revision=row["revision"],
                status=row["status"],
                is_hidden=previous_hidden,
                action="no_change",
                message="Report visibility is unchanged.",
            )

        if (
            not data.is_hidden
            and row["status"] != "approved"
        ):

            raise CommunityModerationStateError(
                "Only approved reports can be restored."
            )

        now = utc_now_string()

        if data.is_hidden:

            hidden_at = now

            hidden_by = actor["id"]

            hidden_reason = data.reason

            action = "hidden"

        else:

            hidden_at = None

            hidden_by = None

            hidden_reason = None

            action = "restored"

        cursor = connection.execute("""
            UPDATE flood_reports
            SET
                is_hidden = ?,
                hidden_at = ?,
                hidden_by = ?,
                hidden_reason = ?,
                updated_at = ?
            WHERE id = ?
              AND revision = ?
              AND is_hidden = ?
        """, (
            int(data.is_hidden),
            hidden_at,
            hidden_by,
            hidden_reason,
            now,
            report_id,
            row["revision"],
            int(previous_hidden),
        ))

        if cursor.rowcount != 1:

            raise CommunityRevisionConflictError(
                "Report visibility has changed."
            )

        write_community_audit(
            connection,
            actor_id=actor["id"],
            action=f"report_{action}",
            target_type="report",
            target_id=report_id,
            details={
                "previous_hidden": previous_hidden,
                "new_hidden": data.is_hidden,
                "report_revision": row["revision"],
                "reason": data.reason,
            },
        )

        response = CommunityModerationResponse(
            report_id=report_id,
            revision=row["revision"],
            status=row["status"],
            is_hidden=data.is_hidden,
            action=action,
            message="Report visibility updated.",
        )

    return response


# ==================================================
# 16. ADMINISTRATIVE IMAGE ACCESS
# ==================================================

def get_admin_image(
    session_token: str,
    image_id: int,
) -> dict:

    image_id = validate_id(image_id)

    with database_session() as connection:

        connection.execute("BEGIN")

        require_active_moderator(
            connection,
            session_token,
        )

        row = connection.execute("""
            SELECT
                i.id,
                i.report_id,
                i.file_path,
                i.mime_type,
                i.file_size_bytes,
                i.uploaded_at
            FROM report_images AS i
            INNER JOIN flood_reports AS r
                ON r.id = i.report_id
            WHERE i.id = ?
        """, (image_id,)).fetchone()

        if row is None:

            raise CommunityImageNotFoundError(
                "Image not found."
            )

        metadata = dict(row)

    return metadata
