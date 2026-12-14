"""
FloodCanTho Community Public Service V2.

Responsibilities:
- Public approved and visible flood reports.
- Public report image authorization.
- Active historical video listing.
- Legacy video URL safety checks.
- Public health statistics.
- Consistent read transactions.
"""

from urllib.parse import urlsplit

from backend.database import database_session

from backend.community_security import validate_id

from backend.community_repository import get_report_images

from backend.community_videos import (
    validate_embed_url,
    validate_source_url,
    CommunityUnsafeVideoURLError,
)

from backend.community_schemas import (
    CommunityHealthResponse,
    FloodReportResponse,
    FloodReportListResponse,
    FloodVideoResponse,
    FloodVideoListResponse,
)


# ==================================================
# 01. PUBLIC VISIBILITY POLICY
# ==================================================

PUBLIC_REPORT_CONDITION = """
    status = 'approved'
    AND is_hidden = 0
"""

MAX_PUBLIC_LIMIT = 100

MAX_PUBLIC_OFFSET = 1_000_000

PUBLIC_REPORT_COLUMNS = """
    id,
    latitude,
    longitude,
    location_name,
    severity,
    estimated_depth_cm,
    description,
    observed_at,
    created_at,
    status
"""

PUBLIC_VIDEO_COLUMNS = """
    id,
    title,
    location_name,
    latitude,
    longitude,
    recorded_at,
    published_at,
    source_name,
    source_url,
    embed_url,
    description,
    created_at
"""


# ==================================================
# 02. SERVICE EXCEPTIONS
# ==================================================

class CommunityPublicError(RuntimeError):
    """Base public community service exception."""


class CommunityPublicPaginationError(
    CommunityPublicError
):
    """Invalid public pagination parameters."""


# ==================================================
# 03. PAGINATION VALIDATION
# ==================================================

def validate_pagination(
    limit: int,
    offset: int,
) -> None:

    if (
        type(limit) is not int
        or not 1 <= limit <= MAX_PUBLIC_LIMIT
    ):

        raise CommunityPublicPaginationError(
            "Limit must be between 1 and 100."
        )

    if (
        type(offset) is not int
        or not 0 <= offset <= MAX_PUBLIC_OFFSET
    ):

        raise CommunityPublicPaginationError(
            "Invalid pagination offset."
        )


# ==================================================
# 04. SERIALIZE PUBLIC REPORT
# ==================================================

def serialize_public_report(
    connection,
    row,
) -> FloodReportResponse:

    report = dict(row)

    report["images"] = get_report_images(
        connection,
        report["id"],
    )

    return FloodReportResponse.model_validate(
        report
    )


# ==================================================
# 05. PUBLIC REPORT LIST
# ==================================================

def list_public_reports(
    limit: int = 50,
    offset: int = 0,
) -> FloodReportListResponse:

    validate_pagination(
        limit,
        offset,
    )

    with database_session() as connection:

        connection.execute("BEGIN")

        total = connection.execute(
            f"""
            SELECT COUNT(*)
            FROM flood_reports
            WHERE {PUBLIC_REPORT_CONDITION}
            """
        ).fetchone()[0]

        rows = connection.execute(
            f"""
            SELECT {PUBLIC_REPORT_COLUMNS}
            FROM flood_reports
            WHERE {PUBLIC_REPORT_CONDITION}
            ORDER BY observed_at DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            (
                limit,
                offset,
            ),
        ).fetchall()

        reports = [
            serialize_public_report(
                connection,
                row,
            )
            for row in rows
        ]

        response = FloodReportListResponse(
            total=total,
            limit=limit,
            offset=offset,
            reports=reports,
        )

    return response


# ==================================================
# 06. PUBLIC REPORT DETAIL
# ==================================================

def get_public_report(
    report_id: int,
) -> FloodReportResponse | None:

    report_id = validate_id(report_id)

    with database_session() as connection:

        connection.execute("BEGIN")

        row = connection.execute(
            f"""
            SELECT {PUBLIC_REPORT_COLUMNS}
            FROM flood_reports
            WHERE id = ?
              AND {PUBLIC_REPORT_CONDITION}
            """,
            (report_id,),
        ).fetchone()

        if row is None:

            return None

        response = serialize_public_report(
            connection,
            row,
        )

    return response


# ==================================================
# 07. PUBLIC IMAGE METADATA
# ==================================================

def get_public_image(
    image_id: int,
) -> dict | None:

    image_id = validate_id(image_id)

    with database_session() as connection:

        connection.execute("BEGIN")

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
              AND r.status = 'approved'
              AND r.is_hidden = 0
        """, (image_id,)).fetchone()

        if row is None:

            return None

        metadata = dict(row)

    return metadata


# ==================================================
# 08. LEGACY VIDEO SOURCE SAFETY
# ==================================================

def sanitize_source_url(
    value: str,
) -> str | None:

    if not isinstance(value, str):

        return None

    if not value or value != value.strip():

        return None

    if "\\" in value:

        return None

    if any(
        char.isspace()
        or ord(char) < 32
        or ord(char) == 127
        for char in value
    ):

        return None

    try:

        url = validate_source_url(value)

        parsed = urlsplit(url)

        if not parsed.hostname:

            return None

        return url

    except (
        CommunityUnsafeVideoURLError,
        ValueError,
        TypeError,
    ):

        return None


# ==================================================
# 09. LEGACY VIDEO EMBED SAFETY
# ==================================================

def sanitize_embed_url(
    value: str | None,
) -> str | None:

    if value is None:

        return None

    if not isinstance(value, str):

        return None

    if value != value.strip():

        return None

    if "\\" in value:

        return None

    if any(
        char.isspace()
        or ord(char) < 32
        or ord(char) == 127
        for char in value
    ):

        return None

    try:

        return validate_embed_url(value)

    except CommunityUnsafeVideoURLError:

        return None


# ==================================================
# 10. SERIALIZE PUBLIC VIDEO
# ==================================================

def serialize_public_video(
    row,
) -> FloodVideoResponse | None:

    video = dict(row)

    source_url = sanitize_source_url(
        video["source_url"]
    )

    # Unsafe historical source URLs are not exposed.

    if source_url is None:

        return None

    video["source_url"] = source_url

    # Keep safe source links even if an old
    # embedded URL does not satisfy V2 policy.

    video["embed_url"] = sanitize_embed_url(
        video["embed_url"]
    )

    return FloodVideoResponse.model_validate(
        video
    )


# ==================================================
# 11. READ PUBLIC VIDEOS
# ==================================================

def read_public_videos(
    connection,
) -> list[FloodVideoResponse]:

    rows = connection.execute(
        f"""
        SELECT {PUBLIC_VIDEO_COLUMNS}
        FROM flood_videos
        WHERE is_active = 1
        ORDER BY COALESCE(
            recorded_at,
            published_at,
            created_at
        ) DESC, id DESC
        """
    ).fetchall()

    videos = []

    for row in rows:

        video = serialize_public_video(row)

        if video is not None:

            videos.append(video)

    return videos


# ==================================================
# 12. PUBLIC HISTORICAL VIDEO LIST
# ==================================================

def list_public_videos() -> FloodVideoListResponse:

    with database_session() as connection:

        connection.execute("BEGIN")

        videos = read_public_videos(
            connection
        )

        response = FloodVideoListResponse(
            total=len(videos),
            videos=videos,
        )

    return response


# ==================================================
# 13. PUBLIC COMMUNITY HEALTH
# ==================================================

def get_public_health() -> CommunityHealthResponse:

    with database_session() as connection:

        connection.execute("BEGIN")

        visible_reports = connection.execute(
            f"""
            SELECT COUNT(*)
            FROM flood_reports
            WHERE {PUBLIC_REPORT_CONDITION}
            """
        ).fetchone()[0]

        visible_videos = len(
            read_public_videos(connection)
        )

        response = CommunityHealthResponse(
            status="ready",
            module="FloodCanTho Community",
            database="SQLite",
            total_reports=visible_reports,
            approved_reports=visible_reports,
            historical_videos=visible_videos,
            is_realtime_forecast=False,
        )

    return response
