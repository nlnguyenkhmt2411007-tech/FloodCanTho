"""
FloodCanTho Community Video Management Service V2.

Responsibilities:
- Moderator and Super Admin authorization.
- Historical flood video management.
- Safe embedded video URL validation.
- Video visibility management.
- Duplicate source prevention.
- Administrative search and pagination.
- Transactional audit logging.
"""

import re

from datetime import timezone
from urllib.parse import urlsplit

from backend.database import database_session

from backend.auth_security import utc_now_string

from backend.community_security import (
    validate_id,
    require_active_moderator,
    write_community_audit,
)

from backend.community_schemas import (
    CommunityVideoCreateRequest,
    CommunityVideoUpdateRequest,
    CommunityVideoStatusRequest,
    CommunityVideoAdminResponse,
    CommunityVideoAdminListResponse,
    CommunityVideoActionResponse,
    CommunityVideoFilter,
)


# ==================================================
# 01. CONFIGURATION
# ==================================================

ALLOWED_EMBED_HOSTS = frozenset({
    "www.youtube.com",
    "www.youtube-nocookie.com",
})

YOUTUBE_EMBED_PATTERN = re.compile(
    r"/embed/[A-Za-z0-9_-]{11}"
)

VIDEO_FIELDS = (
    "title",
    "location_name",
    "latitude",
    "longitude",
    "recorded_at",
    "published_at",
    "source_name",
    "source_url",
    "embed_url",
    "description",
)


# ==================================================
# 02. SERVICE EXCEPTIONS
# ==================================================

class CommunityVideoError(RuntimeError):
    """Base video management exception."""


class CommunityVideoNotFoundError(
    CommunityVideoError
):
    """Video does not exist."""


class CommunityDuplicateVideoError(
    CommunityVideoError
):
    """Video source URL already exists."""


class CommunityUnsafeVideoURLError(
    CommunityVideoError
):
    """Video URL violates security policy."""


# ==================================================
# 03. EMBED URL VALIDATION
# ==================================================

def validate_embed_url(value) -> str | None:

    if value is None:
        return None

    url = str(value)

    try:

        parsed = urlsplit(url)

        valid = (
            parsed.scheme == "https"
            and parsed.hostname in ALLOWED_EMBED_HOSTS
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
            and not parsed.query
            and not parsed.fragment
            and YOUTUBE_EMBED_PATTERN.fullmatch(
                parsed.path
            ) is not None
        )

    except (ValueError, TypeError):

        valid = False

    if not valid:

        raise CommunityUnsafeVideoURLError(
            "Only supported YouTube embed URLs "
            "are permitted."
        )

    return url


# ==================================================
# 04. SOURCE URL VALIDATION
# ==================================================

def validate_source_url(value) -> str:

    url = str(value)

    try:

        parsed = urlsplit(url)

        valid = (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
        )

    except (ValueError, TypeError):

        valid = False

    if not valid:

        raise CommunityUnsafeVideoURLError(
            "Invalid video source URL."
        )

    return url


# ==================================================
# 05. NORMALIZE TIMESTAMPS
# ==================================================

def serialize_timestamp(value) -> str | None:

    if value is None:
        return None

    return value.astimezone(
        timezone.utc
    ).strftime("%Y-%m-%dT%H:%M:%SZ")


# ==================================================
# 06. NORMALIZE VIDEO DATA
# ==================================================

def video_values(
    data: CommunityVideoCreateRequest,
) -> dict:

    return {
        "title": data.title,
        "location_name": data.location_name,
        "latitude": data.latitude,
        "longitude": data.longitude,
        "recorded_at": serialize_timestamp(
            data.recorded_at
        ),
        "published_at": serialize_timestamp(
            data.published_at
        ),
        "source_name": data.source_name,
        "source_url": validate_source_url(
            data.source_url
        ),
        "embed_url": validate_embed_url(
            data.embed_url
        ),
        "description": data.description,
    }


# ==================================================
# 07. REQUIRE EXISTING VIDEO
# ==================================================

def require_video(connection, video_id: int):

    video_id = validate_id(video_id)

    row = connection.execute("""
        SELECT *
        FROM flood_videos
        WHERE id = ?
    """, (video_id,)).fetchone()

    if row is None:

        raise CommunityVideoNotFoundError(
            "Flood video not found."
        )

    return row


# ==================================================
# 08. SERIALIZE ADMINISTRATIVE RESPONSE
# ==================================================

def serialize_video(row) -> CommunityVideoAdminResponse:

    return CommunityVideoAdminResponse.model_validate(
        dict(row)
    )


# ==================================================
# 09. PREVENT DUPLICATE VIDEO SOURCE
# ==================================================

def require_unique_source(
    connection,
    source_url: str,
    exclude_id: int | None = None,
) -> None:

    query = """
        SELECT id
        FROM flood_videos
        WHERE source_url = ?
    """

    parameters = [source_url]

    if exclude_id is not None:

        query += " AND id != ?"

        parameters.append(
            validate_id(exclude_id)
        )

    row = connection.execute(
        query,
        parameters,
    ).fetchone()

    if row is not None:

        raise CommunityDuplicateVideoError(
            "A video with this source URL already exists."
        )


# ==================================================
# 10. CREATE VIDEO
# ==================================================

def create_video(
    session_token: str,
    data: CommunityVideoCreateRequest,
) -> CommunityVideoActionResponse:

    with database_session() as connection:

        connection.execute("BEGIN IMMEDIATE")

        actor = require_active_moderator(
            connection,
            session_token,
        )

        values = video_values(data)

        require_unique_source(
            connection,
            values["source_url"],
        )

        now = utc_now_string()

        cursor = connection.execute("""
            INSERT INTO flood_videos (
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
                is_active,
                created_by,
                updated_by,
                created_at,
                updated_at
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                1, ?, ?, ?, ?
            )
        """, (
            *(values[field] for field in VIDEO_FIELDS),
            actor["id"],
            actor["id"],
            now,
            now,
        ))

        video_id = cursor.lastrowid

        write_community_audit(
            connection,
            actor_id=actor["id"],
            action="video_created",
            target_type="video",
            target_id=video_id,
            details={
                "new_active": True,
            },
        )

        response = CommunityVideoActionResponse(
            video=serialize_video(
                require_video(connection, video_id)
            ),
            action="created",
            message="Flood video created successfully.",
        )

    return response


# ==================================================
# 11. UPDATE VIDEO
# ==================================================

def update_video(
    session_token: str,
    video_id: int,
    data: CommunityVideoUpdateRequest,
) -> CommunityVideoActionResponse:

    video_id = validate_id(video_id)

    with database_session() as connection:

        connection.execute("BEGIN IMMEDIATE")

        actor = require_active_moderator(
            connection,
            session_token,
        )

        previous = require_video(
            connection,
            video_id,
        )

        values = video_values(data)

        require_unique_source(
            connection,
            values["source_url"],
            exclude_id=video_id,
        )

        if all(
            previous[field] == values[field]
            for field in VIDEO_FIELDS
        ):

            return CommunityVideoActionResponse(
                video=serialize_video(previous),
                action="no_change",
                message="Video information is unchanged.",
            )

        now = utc_now_string()

        connection.execute("""
            UPDATE flood_videos
            SET
                title = ?,
                location_name = ?,
                latitude = ?,
                longitude = ?,
                recorded_at = ?,
                published_at = ?,
                source_name = ?,
                source_url = ?,
                embed_url = ?,
                description = ?,
                updated_by = ?,
                updated_at = ?
            WHERE id = ?
        """, (
            *(values[field] for field in VIDEO_FIELDS),
            actor["id"],
            now,
            video_id,
        ))

        write_community_audit(
            connection,
            actor_id=actor["id"],
            action="video_updated",
            target_type="video",
            target_id=video_id,
        )

        response = CommunityVideoActionResponse(
            video=serialize_video(
                require_video(connection, video_id)
            ),
            action="updated",
            message="Flood video updated successfully.",
        )

    return response


# ==================================================
# 12. VIDEO VISIBILITY MANAGEMENT
# ==================================================

def update_video_status(
    session_token: str,
    video_id: int,
    data: CommunityVideoStatusRequest,
) -> CommunityVideoActionResponse:

    video_id = validate_id(video_id)

    with database_session() as connection:

        connection.execute("BEGIN IMMEDIATE")

        actor = require_active_moderator(
            connection,
            session_token,
        )

        previous = require_video(
            connection,
            video_id,
        )

        previous_active = bool(
            previous["is_active"]
        )

        if previous_active == data.is_active:

            return CommunityVideoActionResponse(
                video=serialize_video(previous),
                action="no_change",
                message="Video visibility is unchanged.",
            )

        action = (
            "restored"
            if data.is_active
            else "hidden"
        )

        connection.execute("""
            UPDATE flood_videos
            SET
                is_active = ?,
                updated_by = ?,
                updated_at = ?
            WHERE id = ?
        """, (
            int(data.is_active),
            actor["id"],
            utc_now_string(),
            video_id,
        ))

        write_community_audit(
            connection,
            actor_id=actor["id"],
            action=f"video_{action}",
            target_type="video",
            target_id=video_id,
            details={
                "previous_active": previous_active,
                "new_active": data.is_active,
                "reason": data.reason,
            },
        )

        response = CommunityVideoActionResponse(
            video=serialize_video(
                require_video(connection, video_id)
            ),
            action=action,
            message="Flood video visibility updated.",
        )

    return response


# ==================================================
# 13. SAFE SEARCH
# ==================================================

def escape_like(value: str) -> str:

    return (
        value
        .replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def build_video_filters(
    filters: CommunityVideoFilter,
) -> tuple[str, list]:

    conditions = []

    parameters = []

    if filters.is_active is not None:

        conditions.append("is_active = ?")

        parameters.append(
            int(filters.is_active)
        )

    if filters.search:

        pattern = (
            "%" + escape_like(filters.search) + "%"
        )

        conditions.append("""
            (
                title LIKE ? ESCAPE '\\'
                OR location_name LIKE ? ESCAPE '\\'
                OR source_name LIKE ? ESCAPE '\\'
                OR COALESCE(description, '')
                    LIKE ? ESCAPE '\\'
            )
        """)

        parameters.extend(
            [pattern] * 4
        )

    where_clause = ""

    if conditions:

        where_clause = (
            " WHERE " + " AND ".join(conditions)
        )

    return where_clause, parameters


# ==================================================
# 14. LIST ADMINISTRATIVE VIDEOS
# ==================================================

def list_admin_videos(
    session_token: str,
    filters: CommunityVideoFilter | None = None,
) -> CommunityVideoAdminListResponse:

    if filters is None:

        filters = CommunityVideoFilter()

    with database_session() as connection:

        connection.execute("BEGIN")

        require_active_moderator(
            connection,
            session_token,
        )

        where_clause, parameters = (
            build_video_filters(filters)
        )

        total = connection.execute(
            "SELECT COUNT(*) FROM flood_videos"
            + where_clause,
            parameters,
        ).fetchone()[0]

        rows = connection.execute(
            "SELECT * FROM flood_videos"
            + where_clause
            + """
                ORDER BY COALESCE(
                    recorded_at,
                    published_at,
                    created_at
                ) DESC, id DESC
                LIMIT ? OFFSET ?
            """, (
                *parameters,
                filters.limit,
                filters.offset,
            ),
        ).fetchall()

        response = CommunityVideoAdminListResponse(
            total=total,
            limit=filters.limit,
            offset=filters.offset,
            videos=[
                serialize_video(row)
                for row in rows
            ],
        )

    return response


# ==================================================
# 15. GET ADMINISTRATIVE VIDEO DETAIL
# ==================================================

def get_admin_video(
    session_token: str,
    video_id: int,
) -> CommunityVideoAdminResponse:

    video_id = validate_id(video_id)

    with database_session() as connection:

        connection.execute("BEGIN")

        require_active_moderator(
            connection,
            session_token,
        )

        response = serialize_video(
            require_video(
                connection,
                video_id,
            )
        )

    return response
