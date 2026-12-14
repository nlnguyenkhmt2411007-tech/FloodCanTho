"""
FloodCanTho Community
Business logic and SQLite data access.
"""

from datetime import timezone

from backend.database import database_session

from backend.community_schemas import (
    FloodReportCreate,
    ReportVerificationRequest,
    ReportStatus,
)


# ==================================================
# 01. COMMUNITY HEALTH
# ==================================================

def get_community_health() -> dict:

    with database_session() as connection:

        total_reports = connection.execute("""
            SELECT COUNT(*)
            FROM flood_reports
        """).fetchone()[0]

        approved_reports = connection.execute("""
            SELECT COUNT(*)
            FROM flood_reports
            WHERE status = 'approved'
        """).fetchone()[0]

        historical_videos = connection.execute("""
            SELECT COUNT(*)
            FROM flood_videos
        """).fetchone()[0]

    return {
        "status": "ready",
        "module": "FloodCanTho Community",
        "database": "SQLite",
        "total_reports": total_reports,
        "approved_reports": approved_reports,
        "historical_videos": historical_videos,
        "is_realtime_forecast": False,
    }


# ==================================================
# 02. CREATE FLOOD REPORT
# ==================================================

def create_report(data: FloodReportCreate) -> dict:

    observed_at = data.observed_at.astimezone(
        timezone.utc
    ).strftime("%Y-%m-%dT%H:%M:%SZ")

    with database_session() as connection:

        cursor = connection.execute("""
            INSERT INTO flood_reports (
                latitude,
                longitude,
                location_name,
                severity,
                estimated_depth_cm,
                description,
                observed_at,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')
        """, (
            data.latitude,
            data.longitude,
            data.location_name,
            data.severity,
            data.estimated_depth_cm,
            data.description,
            observed_at,
        ))

        report_id = cursor.lastrowid

    return {
        "id": report_id,
        "status": "pending",
        "message": (
            "Flood report submitted successfully. "
            "Waiting for moderation."
        ),
    }


# ==================================================
# 03. REPORT IMAGES
# ==================================================

def get_report_images(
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
            f"/api/community/images/{image['id']}"
        )

        images.append(image)

    return images


# ==================================================
# 04. SERIALIZE REPORT
# ==================================================

def serialize_report(
    connection,
    row,
) -> dict:

    report = dict(row)

    report["images"] = get_report_images(
        connection,
        report["id"],
    )

    return report


# ==================================================
# 05. GET REPORT BY ID
# ==================================================

def get_report_by_id(
    report_id: int,
    approved_only: bool = True,
) -> dict | None:

    with database_session() as connection:

        query = """
            SELECT *
            FROM flood_reports
            WHERE id = ?
        """

        parameters = [report_id]

        if approved_only:

            query += " AND status = ?"

            parameters.append("approved")

        row = connection.execute(
            query,
            parameters,
        ).fetchone()

        if row is None:
            return None

        return serialize_report(
            connection,
            row,
        )


# ==================================================
# 06. LIST REPORTS
# ==================================================

def list_reports(
    limit: int = 50,
    offset: int = 0,
    status: ReportStatus | None = "approved",
) -> dict:

    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    if offset < 0:
        raise ValueError("offset must be non-negative")

    if status not in (
        "pending",
        "approved",
        "rejected",
        None,
    ):
        raise ValueError("Invalid report status")

    where_clause = ""
    parameters = []

    if status is not None:

        where_clause = "WHERE status = ?"

        parameters.append(status)

    with database_session() as connection:

        total = connection.execute(
            f"""
            SELECT COUNT(*)
            FROM flood_reports
            {where_clause}
            """,
            parameters,
        ).fetchone()[0]

        rows = connection.execute(
            f"""
            SELECT *
            FROM flood_reports
            {where_clause}
            ORDER BY observed_at DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            [
                *parameters,
                limit,
                offset,
            ],
        ).fetchall()

        reports = [
            serialize_report(connection, row)
            for row in rows
        ]

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "reports": reports,
    }


# ==================================================
# 07. VERIFY REPORT
# ==================================================

def verify_report(
    report_id: int,
    data: ReportVerificationRequest,
) -> dict | None:

    with database_session() as connection:

        connection.execute("BEGIN IMMEDIATE")

        report = connection.execute("""
            SELECT id, status
            FROM flood_reports
            WHERE id = ?
        """, (report_id,)).fetchone()

        if report is None:
            return None

        if report["status"] == data.decision:

            return {
                "report_id": report_id,
                "status": data.decision,
                "message": "Report already has this status.",
            }

        connection.execute("""
            UPDATE flood_reports
            SET status = ?
            WHERE id = ?
        """, (
            data.decision,
            report_id,
        ))

        connection.execute("""
            INSERT INTO report_verifications (
                report_id,
                decision,
                note
            )
            VALUES (?, ?, ?)
        """, (
            report_id,
            data.decision,
            data.note,
        ))

    return {
        "report_id": report_id,
        "status": data.decision,
        "message": "Report moderation completed.",
    }


# ==================================================
# 08. HISTORICAL FLOOD VIDEOS
# ==================================================

def list_historical_videos() -> dict:

    with database_session() as connection:

        rows = connection.execute("""
            SELECT *
            FROM flood_videos
            ORDER BY
                COALESCE(
                    recorded_at,
                    published_at,
                    created_at
                ) DESC,
                id DESC
        """).fetchall()

        videos = [
            dict(row)
            for row in rows
        ]

    return {
        "total": len(videos),
        "videos": videos,
    }


# ==================================================
# 09. SERVICE CHECK
# ==================================================

if __name__ == "__main__":

    import json

    print("===== COMMUNITY SERVICE CHECK =====")

    print(json.dumps(
        get_community_health(),
        indent=4,
        ensure_ascii=False,
    ))

    print("\n[PASS] Community service loaded")
# ==================================================
# 10. CREATE REPORT WITH IMAGES
# ==================================================

from backend import community_images as image_service


def create_report_with_images(
    data: FloodReportCreate,
    image_contents: list[bytes],
) -> dict:

    if not 1 <= len(image_contents) <= (
        image_service.MAX_IMAGES_PER_REPORT
    ):
        raise image_service.ImageValidationError(
            "A report must contain between 1 and 3 images."
        )

    stored_images = []

    observed_at = data.observed_at.astimezone(
        timezone.utc
    ).strftime("%Y-%m-%dT%H:%M:%SZ")

    try:

        # Validate, normalize and store images.
        for content in image_contents:

            stored = image_service.save_image(
                content
            )

            stored_images.append(stored)

        # Save report and image metadata
        # in the same database transaction.
        with database_session() as connection:

            cursor = connection.execute("""
                INSERT INTO flood_reports (
                    latitude,
                    longitude,
                    location_name,
                    severity,
                    estimated_depth_cm,
                    description,
                    observed_at,
                    status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')
            """, (
                data.latitude,
                data.longitude,
                data.location_name,
                data.severity,
                data.estimated_depth_cm,
                data.description,
                observed_at,
            ))

            report_id = cursor.lastrowid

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

    except Exception:

        # Clean up saved files if any operation fails.
        for image in stored_images:

            try:

                image_service.delete_image(
                    image.file_path
                )

            except OSError:

                import logging

                logging.getLogger(__name__).exception(
                    "Unable to clean up image: %s",
                    image.file_path,
                )

        raise

    return {
        "id": report_id,
        "status": "pending",
        "message": (
            "Flood report and images submitted successfully. "
            "Waiting for moderation."
        ),
    }


# ==================================================
# 11. GET STORED IMAGE METADATA
# ==================================================

def get_image_by_id(
    image_id: int,
    approved_only: bool = True,
) -> dict | None:

    with database_session() as connection:

        query = """
            SELECT
                report_images.*,
                flood_reports.status AS report_status
            FROM report_images
            INNER JOIN flood_reports
                ON report_images.report_id = flood_reports.id
            WHERE report_images.id = ?
        """

        parameters = [image_id]

        if approved_only:

            query += " AND flood_reports.status = ?"

            parameters.append("approved")

        row = connection.execute(
            query,
            parameters,
        ).fetchone()

        if row is None:
            return None

        return dict(row)
