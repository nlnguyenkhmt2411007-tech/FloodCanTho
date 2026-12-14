"""
FloodCanTho Community
SQLite database configuration and initialization.
"""

import sqlite3
import os
from contextlib import contextmanager

from config.paths import (
    COMMUNITY_DIR,
    COMMUNITY_UPLOADS_DIR,
    COMMUNITY_DB_PATH,
)


# ==================================================
# 01. DATABASE CONNECTION
# ==================================================

def get_connection() -> sqlite3.Connection:
    COMMUNITY_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    connection = sqlite3.connect(
        str(COMMUNITY_DB_PATH),
        timeout=30,
    )

    connection.row_factory = sqlite3.Row

    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")

    return connection


# ==================================================
# 02. DATABASE SESSION
# ==================================================

@contextmanager
def database_session():
    if postgres_enabled():
        from backend.postgres_runtime_candidate import database_session as pg_session
        with pg_session(postgres_options()) as connection:
            yield connection
        return

    connection = get_connection()

    try:
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# ==================================================
# 03. DATABASE SCHEMA
# ==================================================

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS flood_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    latitude REAL NOT NULL
        CHECK(latitude BETWEEN -90 AND 90),

    longitude REAL NOT NULL
        CHECK(longitude BETWEEN -180 AND 180),

    location_name TEXT NOT NULL,

    severity TEXT NOT NULL DEFAULT 'unknown'
        CHECK(severity IN (
            'low',
            'medium',
            'high',
            'unknown'
        )),

    estimated_depth_cm REAL
        CHECK(estimated_depth_cm >= 0),

    description TEXT,

    observed_at TEXT NOT NULL,

    created_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),

    status TEXT NOT NULL DEFAULT 'pending'
        CHECK(status IN (
            'pending',
            'approved',
            'rejected'
        ))
);


CREATE TABLE IF NOT EXISTS report_images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    report_id INTEGER NOT NULL,

    file_path TEXT NOT NULL UNIQUE,

    mime_type TEXT NOT NULL,

    file_size_bytes INTEGER NOT NULL
        CHECK(file_size_bytes > 0),

    uploaded_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),

    FOREIGN KEY(report_id)
        REFERENCES flood_reports(id)
        ON DELETE CASCADE
);


CREATE TABLE IF NOT EXISTS report_verifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    report_id INTEGER NOT NULL,

    decision TEXT NOT NULL
        CHECK(decision IN (
            'approved',
            'rejected'
        )),

    note TEXT,

    verified_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),

    FOREIGN KEY(report_id)
        REFERENCES flood_reports(id)
        ON DELETE CASCADE
);


CREATE TABLE IF NOT EXISTS flood_videos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    title TEXT NOT NULL,

    location_name TEXT NOT NULL,

    latitude REAL
        CHECK(latitude BETWEEN -90 AND 90),

    longitude REAL
        CHECK(longitude BETWEEN -180 AND 180),

    recorded_at TEXT,

    published_at TEXT,

    source_name TEXT NOT NULL,

    source_url TEXT NOT NULL UNIQUE,

    embed_url TEXT,

    description TEXT,

    created_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),

    CHECK (
        (latitude IS NULL AND longitude IS NULL)
        OR
        (latitude IS NOT NULL AND longitude IS NOT NULL)
    )
);


CREATE INDEX IF NOT EXISTS idx_reports_status
ON flood_reports(status);


CREATE INDEX IF NOT EXISTS idx_reports_observed_at
ON flood_reports(observed_at);


CREATE INDEX IF NOT EXISTS idx_reports_coordinates
ON flood_reports(latitude, longitude);


CREATE INDEX IF NOT EXISTS idx_images_report_id
ON report_images(report_id);


CREATE INDEX IF NOT EXISTS idx_verifications_report_id
ON report_verifications(report_id);


CREATE INDEX IF NOT EXISTS idx_videos_published_at
ON flood_videos(published_at);
"""


# ==================================================
# 04. INITIALIZE DATABASE
# ==================================================

def initialize_database() -> None:
    COMMUNITY_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    COMMUNITY_UPLOADS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    with database_session() as connection:
        connection.executescript(SCHEMA_SQL)


# ==================================================
# 05. DATABASE INSPECTION
# ==================================================

def inspect_database() -> None:
    with database_session() as connection:

        tables = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """).fetchall()

        indexes = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'index'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """).fetchall()

        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        foreign_key_errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        foreign_keys_enabled = connection.execute(
            "PRAGMA foreign_keys"
        ).fetchone()[0]

        expected_tables = {
            "flood_reports",
            "report_images",
            "report_verifications",
            "flood_videos",
        }

        actual_tables = {
            row["name"] for row in tables
        }

        print("\n===== COMMUNITY DATABASE =====")
        print("Database path:", COMMUNITY_DB_PATH)

        print("\n===== TABLES =====")

        for table in tables:
            print("[TABLE]", table["name"])

        print("\n===== INDEXES =====")

        for index in indexes:
            print("[INDEX]", index["name"])

        print("\n===== DATABASE VALIDATION =====")

        print("Total tables:", len(tables))
        print("Total indexes:", len(indexes))
        print("Integrity check:", integrity)
        print("Foreign keys enabled:", foreign_keys_enabled)
        print("Foreign key errors:", len(foreign_key_errors))

        missing_tables = expected_tables - actual_tables

        if missing_tables:
            raise RuntimeError(
                f"Missing community tables: {sorted(missing_tables)}"
            )
        assert integrity == "ok"
        assert foreign_keys_enabled == 1
        assert not foreign_key_errors

        print("\n[PASS] Community database is ready")


# ==================================================
# 06. COMMAND LINE ENTRY POINT
# ==================================================




# PostgreSQL is explicitly selected; local SQLite remains the default.
def postgres_enabled():
    mode = os.environ.get("FCT_DATABASE_BACKEND", "sqlite").strip().lower()
    if mode not in ("sqlite", "postgres"):
        raise RuntimeError("Invalid FCT_DATABASE_BACKEND")
    return mode == "postgres"

def postgres_options():
    from psycopg.conninfo import conninfo_to_dict
    from pathlib import Path
    uri = os.environ.get("FCT_DATABASE_URL", "")
    ca = os.environ.get("FCT_DATABASE_CA", "")
    if not uri or not ca or not Path(ca).is_file():
        raise RuntimeError("PostgreSQL URL and CA file required")
    p = conninfo_to_dict(uri)
    import re
    if not re.fullmatch(r"fct_backend\.[a-z0-9]+", p.get("user", "")):
        raise RuntimeError("Use restricted fct_backend Session pooler role")
    if not p.get("host", "").endswith(".pooler.supabase.com") or "," in p["host"] or p.get("port", "5432") != "5432" or not p.get("password") or p.get("dbname") != "postgres":
        raise RuntimeError("Invalid Session pooler connection")
    return {**{k:p[k] for k in ("host", "port", "dbname", "user", "password") if k in p}, "sslrootcert": ca}

FCT_TABLES = frozenset('audit_logs auth_identities auth_tokens community_comments community_reactions flood_reports flood_videos google_auth_challenges report_images report_verifications schema_migrations user_sessions users'.split())

def validate_postgres_database(connection):
    tables = {r[0] for r in connection.execute("SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname = 'fct_app'")}
    versions = {r[0] for r in connection.execute("SELECT version FROM schema_migrations")}
    if not FCT_TABLES.issubset(tables) or versions != {1, 2, 3}:
        raise RuntimeError("PostgreSQL schema missing or wrong migration version")
    if connection.execute("SELECT current_user").fetchone()[0] != 'fct_backend':
        raise RuntimeError("Unexpected PostgreSQL runtime role")

def validate_postgres_startup():
    COMMUNITY_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    with database_session() as connection:
        validate_postgres_database(connection)

if __name__ == "__main__":
    initialize_database()
    inspect_database()
