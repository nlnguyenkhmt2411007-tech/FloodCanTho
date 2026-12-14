"""
FloodCanTho Community
Import historical flood video metadata into SQLite.

This script does not download video files.
"""

import json

from pathlib import Path
from datetime import date
from urllib.parse import urlparse

from backend.database import (
    initialize_database,
    database_session,
)

from config.paths import ROOT


# ==================================================
# 01. CONFIGURATION
# ==================================================

SOURCE_FILE = (
    ROOT / "config" / "flood_videos.json"
)


# ==================================================
# 02. LOAD AND VALIDATE VIDEO METADATA
# ==================================================

def load_videos() -> list[dict]:

    if not SOURCE_FILE.is_file():
        raise FileNotFoundError(
            f"Source file not found: {SOURCE_FILE}"
        )

    videos = json.loads(
        SOURCE_FILE.read_text(
            encoding="utf-8-sig"
        )
    )

    if not isinstance(videos, list):
        raise ValueError(
            "Video source must be a JSON list."
        )

    required_fields = (
        "title",
        "location_name",
        "source_name",
        "source_url",
    )

    seen_urls = set()

    for index, video in enumerate(
        videos,
        start=1,
    ):

        if not isinstance(video, dict):
            raise ValueError(
                f"Video {index}: invalid record."
            )

        for field in required_fields:

            value = video.get(field)

            if (
                not isinstance(value, str)
                or not value.strip()
            ):
                raise ValueError(
                    f"Video {index}: invalid {field}"
                )

        source_url = video["source_url"]

        parsed = urlparse(source_url)

        if (
            parsed.scheme != "https"
            or not parsed.hostname
        ):
            raise ValueError(
                f"Video {index}: invalid source URL"
            )

        if source_url in seen_urls:
            raise ValueError(
                f"Video {index}: duplicate URL"
            )

        seen_urls.add(source_url)

        latitude = video.get("latitude")
        longitude = video.get("longitude")

        if (latitude is None) != (
            longitude is None
        ):
            raise ValueError(
                f"Video {index}: incomplete coordinates"
            )

        if latitude is not None:

            if not -90 <= latitude <= 90:
                raise ValueError(
                    f"Video {index}: invalid latitude"
                )

            if not -180 <= longitude <= 180:
                raise ValueError(
                    f"Video {index}: invalid longitude"
                )

        published_at = video.get(
            "published_at"
        )

        if published_at is not None:
            date.fromisoformat(published_at)

        embed_url = video.get("embed_url")

        if embed_url is not None:

            parsed_embed = urlparse(embed_url)

            if (
                parsed_embed.scheme != "https"
                or parsed_embed.hostname not in {
                    "www.youtube.com",
                    "www.youtube-nocookie.com",
                }
                or not parsed_embed.path.startswith(
                    "/embed/"
                )
                or parsed_embed.username is not None
                or parsed_embed.password is not None
            ):
                raise ValueError(
                    f"Video {index}: invalid embed URL"
                )

    return videos


# ==================================================
# 03. IMPORT VIDEO METADATA
# ==================================================

def import_videos() -> None:

    videos = load_videos()

    initialize_database()

    inserted = 0
    skipped = 0

    with database_session() as connection:

        for video in videos:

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
                    description
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?
                )
                ON CONFLICT(source_url)
                DO NOTHING
            """, (
                video["title"],
                video["location_name"],
                video.get("latitude"),
                video.get("longitude"),
                video.get("recorded_at"),
                video.get("published_at"),
                video["source_name"],
                video["source_url"],
                video.get("embed_url"),
                video.get("description"),
            ))

            if cursor.rowcount == 1:

                inserted += 1

                print(
                    "[IMPORTED]",
                    video["title"],
                )

            else:

                skipped += 1

                print(
                    "[EXISTS]",
                    video["title"],
                )

        total = connection.execute("""
            SELECT COUNT(*)
            FROM flood_videos
        """).fetchone()[0]

    print("\n===== VIDEO IMPORT SUMMARY =====")

    print("Source records:", len(videos))
    print("Inserted:", inserted)
    print("Skipped:", skipped)
    print("Total database videos:", total)

    print("\n[PASS] Historical video import completed")


# ==================================================
# 04. COMMAND LINE ENTRY POINT
# ==================================================

if __name__ == "__main__":

    import_videos()
