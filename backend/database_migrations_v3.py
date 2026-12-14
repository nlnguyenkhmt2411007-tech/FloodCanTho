"""
FloodCanTho Database Migration V3.

Migration name:
    community_ownership_and_moderation

Responsibilities:
- Report revisions.
- Report visibility management.
- Moderation revision tracking.
- Video visibility and administrator attribution.
- Database-level Super Admin uniqueness.
- Existing record preservation.
- Transactional and idempotent migration.
"""

from backend.database import database_session

from backend.auth_security import utc_now_string


# ==================================================
# 01. MIGRATION CONFIGURATION
# ==================================================

MIGRATION_VERSION = 3

MIGRATION_NAME = "community_ownership_and_moderation"

EXPECTED_HISTORY = {
    1: "authentication_and_rbac",
    2: "google_authentication_challenges",
    3: MIGRATION_NAME,
}

PRESERVED_TABLES = (
    "flood_reports",
    "report_images",
    "report_verifications",
    "flood_videos",
    "users",
    "auth_identities",
    "user_sessions",
    "auth_tokens",
    "audit_logs",
    "google_auth_challenges",
)


# ==================================================
# 02. MIGRATION EXCEPTIONS
# ==================================================

class MigrationV3Error(RuntimeError):
    """Community migration failed."""


# ==================================================
# 03. COLUMN DEFINITIONS
# ==================================================

COLUMN_DEFINITIONS = {
    "flood_reports": {

        "updated_at": "TEXT",

        "revision": """
            INTEGER NOT NULL DEFAULT 1
            CHECK(revision >= 1)
        """,

        "is_hidden": """
            INTEGER NOT NULL DEFAULT 0
            CHECK(is_hidden IN (0, 1))
        """,

        "hidden_at": "TEXT",

        "hidden_by": """
            INTEGER REFERENCES users(id)
            ON DELETE RESTRICT
        """,

        "hidden_reason": """
            TEXT CHECK(
                hidden_reason IS NULL
                OR length(trim(hidden_reason))
                    BETWEEN 5 AND 500
            )
        """,
    },

    "report_verifications": {

        "report_revision": """
            INTEGER NOT NULL DEFAULT 1
            CHECK(report_revision >= 1)
        """,
    },

    "flood_videos": {

        "is_active": """
            INTEGER NOT NULL DEFAULT 1
            CHECK(is_active IN (0, 1))
        """,

        "created_by": """
            INTEGER REFERENCES users(id)
            ON DELETE RESTRICT
        """,

        "updated_by": """
            INTEGER REFERENCES users(id)
            ON DELETE RESTRICT
        """,

        "updated_at": "TEXT",
    },
}


# ==================================================
# 04. INDEX DEFINITIONS
# ==================================================

INDEX_DEFINITIONS = {

    "idx_reports_public_visibility": """
        CREATE INDEX idx_reports_public_visibility
        ON flood_reports (
            status,
            is_hidden,
            observed_at DESC
        )
    """,

    "idx_reports_owner_created": """
        CREATE INDEX idx_reports_owner_created
        ON flood_reports (
            user_id,
            created_at DESC
        )
    """,

    "idx_reports_hidden_by": """
        CREATE INDEX idx_reports_hidden_by
        ON flood_reports(hidden_by)
    """,

    "idx_verifications_report_revision": """
        CREATE INDEX idx_verifications_report_revision
        ON report_verifications(
            report_id,
            report_revision
        )
    """,

    "idx_videos_active_published": """
        CREATE INDEX idx_videos_active_published
        ON flood_videos(
            is_active,
            published_at DESC
        )
    """,

    "idx_videos_created_by": """
        CREATE INDEX idx_videos_created_by
        ON flood_videos(created_by)
    """,

    "idx_videos_updated_by": """
        CREATE INDEX idx_videos_updated_by
        ON flood_videos(updated_by)
    """,

    "idx_users_single_super_admin": """
        CREATE UNIQUE INDEX idx_users_single_super_admin
        ON users(role)
        WHERE role = 'super_admin'
    """,
}


# ==================================================
# 05. TABLE AND COLUMN INSPECTION
# ==================================================

def get_table_names(connection):

    return {
        row["name"]
        for row in connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
        """)
    }


def get_columns(connection, table):

    return {
        row["name"]: dict(row)
        for row in connection.execute(
            f"PRAGMA table_info({table})"
        )
    }


def get_migration_history(connection):

    return {
        row["version"]: row["name"]
        for row in connection.execute("""
            SELECT version, name
            FROM schema_migrations
            ORDER BY version
        """)
    }


# ==================================================
# 06. PREVIOUS MIGRATION VALIDATION
# ==================================================

def validate_prerequisites(connection):

    required_tables = set(PRESERVED_TABLES)

    required_tables.add("schema_migrations")

    if not required_tables.issubset(
        get_table_names(connection)
    ):

        raise MigrationV3Error(
            "Required database tables are missing."
        )

    history = get_migration_history(
        connection
    )

    for version in (1, 2):

        if history.get(version) != (
            EXPECTED_HISTORY[version]
        ):

            raise MigrationV3Error(
                "Database migrations V1 and V2 "
                "must be applied first."
            )

    for version, name in history.items():

        if EXPECTED_HISTORY.get(version) != name:

            raise MigrationV3Error(
                "Unexpected migration history."
            )

    required_columns = {

        "flood_reports": {
            "id",
            "user_id",
            "status",
            "created_at",
        },

        "report_verifications": {
            "id",
            "report_id",
            "admin_id",
            "decision",
        },

        "flood_videos": {
            "id",
            "created_at",
            "published_at",
        },

        "users": {
            "id",
            "role",
        },
    }

    for table, expected in (
        required_columns.items()
    ):

        columns = get_columns(
            connection,
            table,
        )

        if not expected.issubset(columns):

            raise MigrationV3Error(
                f"Unexpected table structure: {table}"
            )

    foreign_keys = connection.execute(
        "PRAGMA foreign_keys"
    ).fetchone()[0]

    if foreign_keys != 1:

        raise MigrationV3Error(
            "Foreign key enforcement is disabled."
        )

    super_admins = connection.execute("""
        SELECT COUNT(*)
        FROM users
        WHERE role = 'super_admin'
    """).fetchone()[0]

    if super_admins > 1:

        raise MigrationV3Error(
            "Multiple super administrators detected."
        )

    return history


# ==================================================
# 07. RECORD PRESERVATION
# ==================================================

def snapshot_record_counts(connection):

    return {
        table: connection.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]

        for table in PRESERVED_TABLES
    }


def validate_record_counts(
    connection,
    previous,
):

    current = snapshot_record_counts(
        connection
    )

    if previous != current:

        raise MigrationV3Error(
            "Existing record counts changed."
        )


# ==================================================
# 08. ADD COMMUNITY COLUMNS
# ==================================================

def add_community_columns(connection):

    for table, definitions in (
        COLUMN_DEFINITIONS.items()
    ):

        existing = get_columns(
            connection,
            table,
        )

        for column, definition in (
            definitions.items()
        ):

            if column in existing:

                raise MigrationV3Error(
                    "Unexpected pre-existing column: "
                    f"{table}.{column}"
                )

            connection.execute(
                f"ALTER TABLE {table} "
                f"ADD COLUMN {column} "
                f"{definition}"
            )

            print(
                f"[ALTERED] {table}.{column}"
            )


# ==================================================
# 09. BACKFILL EXISTING DATA
# ==================================================

def backfill_existing_records(connection):

    connection.execute("""
        UPDATE flood_reports
        SET updated_at = created_at
        WHERE updated_at IS NULL
    """)

    connection.execute("""
        UPDATE flood_videos
        SET updated_at = created_at
        WHERE updated_at IS NULL
    """)

    print("[PASS] Existing timestamps preserved")

    print("[PASS] Existing report revisions initialized")

    print("[PASS] Existing video visibility preserved")


# ==================================================
# 10. CREATE INDEXES
# ==================================================

def create_indexes(connection):

    for name, statement in (
        INDEX_DEFINITIONS.items()
    ):

        existing = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'index'
              AND name = ?
        """, (name,)).fetchone()

        if existing is not None:

            raise MigrationV3Error(
                f"Unexpected pre-existing index: {name}"
            )

        connection.execute(statement)

        print(f"[CREATED] {name}")


# ==================================================
# 11. VALIDATE MIGRATION STRUCTURE
# ==================================================

def normalize_sql(value):

    return " ".join(
        value.lower().split()
    )


def validate_v3_structure(connection):

    for table, definitions in (
        COLUMN_DEFINITIONS.items()
    ):

        columns = get_columns(
            connection,
            table,
        )

        if not set(definitions).issubset(
            columns
        ):

            raise MigrationV3Error(
                f"Missing V3 columns: {table}"
            )

    expected_integer_columns = {

        "flood_reports": (
            "revision",
            "is_hidden",
        ),

        "report_verifications": (
            "report_revision",
        ),

        "flood_videos": (
            "is_active",
        ),
    }

    for table, names in (
        expected_integer_columns.items()
    ):

        columns = get_columns(
            connection,
            table,
        )

        for name in names:

            column = columns[name]

            if (
                column["type"].upper() != "INTEGER"
                or column["notnull"] != 1
            ):

                raise MigrationV3Error(
                    f"Invalid V3 column: {table}.{name}"
                )

    for name, expected_sql in (
        INDEX_DEFINITIONS.items()
    ):

        row = connection.execute("""
            SELECT sql
            FROM sqlite_master
            WHERE type = 'index'
              AND name = ?
        """, (name,)).fetchone()

        if (
            row is None
            or row["sql"] is None
            or normalize_sql(row["sql"])
            != normalize_sql(expected_sql)
        ):

            raise MigrationV3Error(
                f"Invalid V3 index: {name}"
            )

    expected_foreign_keys = {

        "flood_reports": {
            ("hidden_by", "users", "id", "RESTRICT"),
        },

        "flood_videos": {
            ("created_by", "users", "id", "RESTRICT"),
            ("updated_by", "users", "id", "RESTRICT"),
        },
    }

    for table, expected in (
        expected_foreign_keys.items()
    ):

        actual = {
            (
                row["from"],
                row["table"],
                row["to"],
                row["on_delete"],
            )

            for row in connection.execute(
                f"PRAGMA foreign_key_list({table})"
            )
        }

        if not expected.issubset(actual):

            raise MigrationV3Error(
                f"Missing V3 foreign keys: {table}"
            )

    invalid_reports = connection.execute("""
        SELECT COUNT(*)
        FROM flood_reports
        WHERE revision < 1
           OR is_hidden NOT IN (0, 1)
    """).fetchone()[0]

    if invalid_reports:

        raise MigrationV3Error(
            "Invalid report metadata."
        )

    invalid_verifications = connection.execute("""
        SELECT COUNT(*)
        FROM report_verifications AS v
        JOIN flood_reports AS r
          ON r.id = v.report_id
        WHERE v.report_revision < 1
           OR v.report_revision > r.revision
    """).fetchone()[0]

    if invalid_verifications:

        raise MigrationV3Error(
            "Invalid moderation revision metadata."
        )

    invalid_videos = connection.execute("""
        SELECT COUNT(*)
        FROM flood_videos
        WHERE is_active NOT IN (0, 1)
    """).fetchone()[0]

    if invalid_videos:

        raise MigrationV3Error(
            "Invalid video visibility metadata."
        )


# ==================================================
# 12. DATABASE INTEGRITY VALIDATION
# ==================================================

def validate_database_integrity(connection):

    integrity = connection.execute(
        "PRAGMA integrity_check"
    ).fetchall()

    if (
        len(integrity) != 1
        or integrity[0][0] != "ok"
    ):

        raise MigrationV3Error(
            "Database integrity check failed."
        )

    violations = connection.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if violations:

        raise MigrationV3Error(
            "Foreign key integrity check failed."
        )


# ==================================================
# 13. APPLY MIGRATION V3
# ==================================================

def run_migration_v3() -> bool:

    with database_session() as connection:

        connection.execute(
            "BEGIN IMMEDIATE"
        )

        history = validate_prerequisites(
            connection
        )

        previous_counts = snapshot_record_counts(
            connection
        )

        if MIGRATION_VERSION in history:

            validate_v3_structure(
                connection
            )

            validate_database_integrity(
                connection
            )

            print("[PASS] Migration V3 already applied")

            return False

        print("[RUNNING] Migration V3")

        add_community_columns(connection)

        backfill_existing_records(connection)

        create_indexes(connection)

        validate_v3_structure(connection)

        validate_record_counts(
            connection,
            previous_counts,
        )

        print("[PASS] Existing records preserved")

        validate_database_integrity(
            connection
        )

        print("[PASS] Database integrity preserved")

        connection.execute("""
            INSERT INTO schema_migrations(
                version,
                name,
                applied_at
            )
            VALUES (?, ?, ?)
        """, (
            MIGRATION_VERSION,
            MIGRATION_NAME,
            utc_now_string(),
        ))

    print("[PASS] Migration V3 committed")

    return True


# ==================================================
# 14. MIGRATION STATUS
# ==================================================

def inspect_migration_v3():

    with database_session() as connection:

        connection.execute("BEGIN")

        history = validate_prerequisites(
            connection
        )

        applied = (
            MIGRATION_VERSION in history
        )

        if applied:

            validate_v3_structure(
                connection
            )

            validate_database_integrity(
                connection
            )

        return {
            "version": MIGRATION_VERSION,
            "name": MIGRATION_NAME,
            "applied": applied,
            "history": history,
        }
