"""
FloodCanTho Community Ownership Service V2.

Responsibilities:
- Authenticated flood report submission.
- Report ownership enforcement.
- Personal report listing and detail.
- Revision-based report updates.
- Private image access.
- Transactional audit logging.
- Image cleanup on database failure.
"""

import logging

from datetime import timezone

from backend.database import database_session

from backend import community_images as image_service

from backend.auth_security import utc_now_string

from backend.community_security import (
    validate_id,
    require_active_member,
    write_community_audit,
)

from backend.community_schemas import (
    FloodReportCreate,
    FloodReportCreateResponse,
    CommunityReportUpdateRequest,
    CommunityReportUpdateResponse,
    CommunityReportOwnerResponse,
    CommunityReportOwnerListResponse,
    CommunityOwnerReportFilter,
)


# ==================================================
# 01. CONFIGURATION
# ==================================================

logger = logging.getLogger(__name__)

MAX_REPORT_REVISION = 9223372036854775806


# ==================================================
# 02. SERVICE EXCEPTIONS
# ==================================================

class CommunityOwnershipError(RuntimeError):
    """Base ownership service exception."""


class CommunityReportNotFoundError(
    CommunityOwnershipError
):
    """Report does not exist or is not owned."""


class CommunityImageNotFoundError(
    CommunityOwnershipError
):
    """Image does not exist or is not owned."""


class CommunityRevisionConflictError(
    CommunityOwnershipError
):
    """Report revision has changed."""


class CommunityRevisionLimitError(
    CommunityOwnershipError
):
    """Report revision limit reached."""


# ==================================================
# 03. REPORT VALUE SERIALIZATION
# ==================================================

def report_values(
    data: FloodReportCreate,
) -> tuple:

    observed_at = data.observed_at.astimezone(
        timezone.utc
    ).strftime("%Y-%m-%dT%H:%M:%SZ")

    return (
        data.latitude,
        data.longitude,
        data.location_name,
        data.severity,
        data.estimated_depth_cm,
        data.description,
        observed_at,
    )


# ==================================================
# 04. INSERT OWNED REPORT
# ==================================================

def insert_owned_report(
    connection,
    *,
    user_id: int,
    data: FloodReportCreate,
) -> int:

    user_id = validate_id(user_id)

    now = utc_now_string()

    cursor = connection.execute("""
        INSERT INTO flood_reports (
            latitude,
            longitude,
            location_name,
            severity,
            estimated_depth_cm,
            description,
            observed_at,
            user_id,
            status,
            revision,
            is_hidden,
            created_at,
            updated_at
        )
        VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?,
            'pending',
            1,
            0,
            ?, ?
        )
    """, (
        *report_values(data),
        user_id,
        now,
        now,
    ))

    return cursor.lastrowid


# ==================================================
# 05. CREATE OWNED REPORT
# ==================================================

def create_owned_report(
    session_token: str,
    data: FloodReportCreate,
) -> FloodReportCreateResponse:

    with database_session() as connection:

        connection.execute("BEGIN IMMEDIATE")

        actor = require_active_member(
            connection,
            session_token,
        )

        report_id = insert_owned_report(
            connection,
            user_id=actor["id"],
            data=data,
        )

        write_community_audit(
            connection,
            actor_id=actor["id"],
            action="report_created",
            target_type="report",
            target_id=report_id,
            details={
                "new_status": "pending",
                "new_revision": 1,
                "image_count": 0,
            },
        )

        response = FloodReportCreateResponse(
            id=report_id,
            status="pending",
            message=(
                "Flood report submitted successfully. "
                "Waiting for moderation."
            ),
        )

    return response


# ==================================================
# 06. IMAGE CLEANUP
# ==================================================

def cleanup_stored_images(
    stored_images: list,
) -> None:

    for image in stored_images:

        try:

            image_service.delete_image(
                image.file_path
            )

        except (
            OSError,
            image_service.ImageValidationError,
        ):

            logger.error(
                "Unable to clean up community image."
            )


# ==================================================
# 07. CREATE OWNED REPORT WITH IMAGES
# ==================================================

def create_owned_report_with_images(
    session_token: str,
    data: FloodReportCreate,
    image_contents: list[bytes],
) -> FloodReportCreateResponse:

    # Authenticate before expensive image processing.

    with database_session() as connection:

        connection.execute("BEGIN")

        require_active_member(
            connection,
            session_token,
        )

    if not isinstance(image_contents, list):

        raise image_service.ImageValidationError(
            "Invalid image collection."
        )

    if not 1 <= len(image_contents) <= (
        image_service.MAX_IMAGES_PER_REPORT
    ):

        raise image_service.ImageValidationError(
            "A report must contain between 1 and 3 images."
        )

    for content in image_contents:

        if type(content) is not bytes:

            raise image_service.ImageValidationError(
                "Invalid image content."
            )

        if not content:

            raise image_service.ImageValidationError(
                "Image file is empty."
            )

        if len(content) > (
            image_service.MAX_IMAGE_SIZE_BYTES
        ):

            raise image_service.ImageValidationError(
                "Image exceeds the maximum size of 5 MiB."
            )

    stored_images = []

    try:

        # Normalize and store files outside
        # the SQLite write transaction.

        for content in image_contents:

            stored = image_service.save_image(
                content
            )

            stored_images.append(stored)

        with database_session() as connection:

            connection.execute("BEGIN IMMEDIATE")

            # Recheck the session after image processing.

            actor = require_active_member(
                connection,
                session_token,
            )

            report_id = insert_owned_report(
                connection,
                user_id=actor["id"],
                data=data,
            )

            for image in stored_images:

                connection.execute("""
                    INSERT INTO report_images (
                        report_id,
                        file_path,
                        mime_type,
                        file_size_bytes
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    report_id,
                    image.file_path,
                    image.mime_type,
                    image.file_size_bytes,
                ))

            write_community_audit(
                connection,
                actor_id=actor["id"],
                action="report_created",
                target_type="report",
                target_id=report_id,
                details={
                    "new_status": "pending",
                    "new_revision": 1,
                    "image_count": len(stored_images),
                },
            )

            response = FloodReportCreateResponse(
                id=report_id,
                status="pending",
                message=(
                    "Flood report and images submitted "
                    "successfully. Waiting for moderation."
                ),
            )

    except Exception:

        cleanup_stored_images(stored_images)

        raise

    return response


# ==================================================
# 08. OWNER IMAGE METADATA
# ==================================================

def get_owner_report_images(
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
            f"/api/community/me/images/{image['id']}"
        )

        images.append(image)

    return images


# ==================================================
# 09. LATEST VERIFICATION
# ==================================================

def get_latest_verification(
    connection,
    report_id: int,
    revision: int,
) -> dict | None:

    row = connection.execute("""
        SELECT
            id,
            report_id,
            report_revision,
            decision,
            note,
            verified_at
        FROM report_verifications
        WHERE report_id = ?
          AND report_revision = ?
        ORDER BY id DESC
        LIMIT 1
    """, (
        report_id,
        revision,
    )).fetchone()

    return dict(row) if row else None


# ==================================================
# 10. SERIALIZE OWNER REPORT
# ==================================================

def serialize_owner_report(
    connection,
    row,
) -> CommunityReportOwnerResponse:

    report = dict(row)

    report["images"] = get_owner_report_images(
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

    return CommunityReportOwnerResponse.model_validate(
        report
    )


# ==================================================
# 11. REQUIRE REPORT OWNERSHIP
# ==================================================

def require_owned_report(
    connection,
    *,
    report_id: int,
    user_id: int,
):

    report_id = validate_id(report_id)

    user_id = validate_id(user_id)

    row = connection.execute("""
        SELECT *
        FROM flood_reports
        WHERE id = ?
          AND user_id = ?
    """, (
        report_id,
        user_id,
    )).fetchone()

    if row is None:

        raise CommunityReportNotFoundError(
            "Flood report not found."
        )

    return row


# ==================================================
# 12. LIST OWNED REPORTS
# ==================================================

def list_owned_reports(
    session_token: str,
    filters: CommunityOwnerReportFilter | None = None,
) -> CommunityReportOwnerListResponse:

    if filters is None:

        filters = CommunityOwnerReportFilter()

    with database_session() as connection:

        connection.execute("BEGIN")

        actor = require_active_member(
            connection,
            session_token,
        )

        conditions = ["user_id = ?"]

        parameters = [actor["id"]]

        if filters.status is not None:

            conditions.append("status = ?")

            parameters.append(filters.status)

        where_clause = " AND ".join(conditions)

        total = connection.execute(
            f"""
            SELECT COUNT(*)
            FROM flood_reports
            WHERE {where_clause}
            """,
            parameters,
        ).fetchone()[0]

        rows = connection.execute(
            f"""
            SELECT *
            FROM flood_reports
            WHERE {where_clause}
            ORDER BY created_at DESC, id DESC
            LIMIT ? OFFSET ?
            """, (
                *parameters,
                filters.limit,
                filters.offset,
            ),
        ).fetchall()

        reports = [
            serialize_owner_report(
                connection,
                row,
            )

            for row in rows
        ]

        response = CommunityReportOwnerListResponse(
            total=total,
            limit=filters.limit,
            offset=filters.offset,
            reports=reports,
        )

    return response


# ==================================================
# 13. GET OWNED REPORT
# ==================================================

def get_owned_report(
    session_token: str,
    report_id: int,
) -> CommunityReportOwnerResponse:

    report_id = validate_id(report_id)

    with database_session() as connection:

        connection.execute("BEGIN")

        actor = require_active_member(
            connection,
            session_token,
        )

        row = require_owned_report(
            connection,
            report_id=report_id,
            user_id=actor["id"],
        )

        response = serialize_owner_report(
            connection,
            row,
        )

    return response


# ==================================================
# 14. UPDATE OWNED REPORT
# ==================================================

def update_owned_report(
    session_token: str,
    report_id: int,
    data: CommunityReportUpdateRequest,
) -> CommunityReportUpdateResponse:

    report_id = validate_id(report_id)

    with database_session() as connection:

        connection.execute("BEGIN IMMEDIATE")

        actor = require_active_member(
            connection,
            session_token,
        )

        row = require_owned_report(
            connection,
            report_id=report_id,
            user_id=actor["id"],
        )

        previous_revision = row["revision"]

        previous_status = row["status"]

        previous_hidden = bool(
            row["is_hidden"]
        )

        if (
            previous_revision
            != data.expected_revision
        ):

            raise CommunityRevisionConflictError(
                "Report has changed. Reload before editing."
            )

        if previous_revision >= MAX_REPORT_REVISION:

            raise CommunityRevisionLimitError(
                "Report revision limit reached."
            )

        new_revision = previous_revision + 1

        now = utc_now_string()

        # Preserve all visibility metadata.
        # Editing must not bypass administrative hiding.

        cursor = connection.execute("""
            UPDATE flood_reports
            SET
                latitude = ?,
                longitude = ?,
                location_name = ?,
                severity = ?,
                estimated_depth_cm = ?,
                description = ?,
                observed_at = ?,
                status = 'pending',
                revision = ?,
                updated_at = ?
            WHERE id = ?
              AND user_id = ?
              AND revision = ?
        """, (
            *report_values(data),
            new_revision,
            now,
            report_id,
            actor["id"],
            previous_revision,
        ))

        if cursor.rowcount != 1:

            raise CommunityRevisionConflictError(
                "Report has changed. Reload before editing."
            )

        write_community_audit(
            connection,
            actor_id=actor["id"],
            action="report_updated",
            target_type="report",
            target_id=report_id,
            details={
                "previous_status": previous_status,
                "new_status": "pending",
                "previous_revision": previous_revision,
                "new_revision": new_revision,
                "previous_hidden": previous_hidden,
                "new_hidden": previous_hidden,
            },
        )

        response = CommunityReportUpdateResponse(
            report_id=report_id,
            revision=new_revision,
            status="pending",
            message=(
                "Flood report updated successfully. "
                "Waiting for moderation."
            ),
        )

    return response


# ==================================================
# 15. GET OWNED IMAGE
# ==================================================

def get_owned_image(
    session_token: str,
    image_id: int,
) -> dict:

    image_id = validate_id(image_id)

    with database_session() as connection:

        connection.execute("BEGIN")

        actor = require_active_member(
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
              AND r.user_id = ?
        """, (
            image_id,
            actor["id"],
        )).fetchone()

        if row is None:

            raise CommunityImageNotFoundError(
                "Image not found."
            )

        metadata = dict(row)

    return metadata
