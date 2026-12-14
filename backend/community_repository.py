"""
FloodCanTho Community Repository.

Shared database read helpers for Community V2.

Authorization and visibility decisions remain
the responsibility of the calling service.
"""

import sqlite3

from backend.community_security import validate_id


# ==================================================
# 01. PUBLIC REPORT IMAGE METADATA
# ==================================================

def get_report_images(
    connection: sqlite3.Connection,
    report_id: int,
) -> list[dict]:
    """
    Return public image metadata for an approved,
    visible flood report.

    Internal file paths and ownership information
    are never included in the returned records.
    """

    report_id = validate_id(report_id)

    rows = connection.execute("""
        SELECT
            i.id,
            i.report_id,
            i.mime_type,
            i.file_size_bytes,
            i.uploaded_at
        FROM report_images AS i
        INNER JOIN flood_reports AS r
            ON r.id = i.report_id
        WHERE i.report_id = ?
          AND r.status = 'approved'
          AND r.is_hidden = 0
        ORDER BY i.id ASC
    """, (report_id,)).fetchall()

    return [
        {
            "id": row["id"],
            "report_id": row["report_id"],
            "image_url": (
                f"/api/community/images/{row['id']}"
            ),
            "mime_type": row["mime_type"],
            "file_size_bytes": row["file_size_bytes"],
            "uploaded_at": row["uploaded_at"],
        }
        for row in rows
    ]
