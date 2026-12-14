"""
FloodCanTho UI 2.2

Versioned SQLite database migrations for:
- User accounts
- Google authentication
- Session management
- Email verification and password reset
- Role-based access control
- Administration audit logs

Existing community data is preserved.
"""

from backend.database import (
    database_session,
    initialize_database,
)


# ==================================================
# 01. MIGRATION CONFIGURATION
# ==================================================

MIGRATION_VERSION = 1

MIGRATION_NAME = "authentication_and_rbac"

NEW_TABLES = (
    "users",
    "auth_identities",
    "user_sessions",
    "auth_tokens",
    "audit_logs",
    "schema_migrations",
)

EXISTING_TABLES = (
    "flood_reports",
    "report_images",
    "report_verifications",
    "flood_videos",
)


# ==================================================
# 02. DATABASE SCHEMA
# ==================================================

CREATE_USERS = """
CREATE TABLE IF NOT EXISTS users (

    id INTEGER PRIMARY KEY AUTOINCREMENT,

    full_name TEXT NOT NULL
        CHECK(length(trim(full_name)) BETWEEN 2 AND 150),

    email TEXT NOT NULL COLLATE NOCASE UNIQUE,

    password_hash TEXT,

    avatar_url TEXT,

    role TEXT NOT NULL DEFAULT 'member'
        CHECK(
            role IN (
                'member',
                'moderator',
                'super_admin'
            )
        ),

    email_verified INTEGER NOT NULL DEFAULT 0
        CHECK(email_verified IN (0, 1)),

    is_active INTEGER NOT NULL DEFAULT 1
        CHECK(is_active IN (0, 1)),

    last_login_at TEXT,

    created_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),

    updated_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    )
)
"""


CREATE_AUTH_IDENTITIES = """
CREATE TABLE IF NOT EXISTS auth_identities (

    id INTEGER PRIMARY KEY AUTOINCREMENT,

    user_id INTEGER NOT NULL,

    provider TEXT NOT NULL
        CHECK(provider IN ('google')),

    provider_subject TEXT NOT NULL
        CHECK(length(trim(provider_subject)) > 0),

    provider_email TEXT,

    created_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),

    FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON DELETE CASCADE,

    UNIQUE(provider, provider_subject),

    UNIQUE(user_id, provider)
)
"""


CREATE_USER_SESSIONS = """
CREATE TABLE IF NOT EXISTS user_sessions (

    id INTEGER PRIMARY KEY AUTOINCREMENT,

    user_id INTEGER NOT NULL,

    token_hash TEXT NOT NULL UNIQUE
        CHECK(
            length(token_hash) = 64
            AND token_hash NOT GLOB '*[^0-9a-f]*'
        ),

    created_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),

    expires_at TEXT NOT NULL,

    last_seen_at TEXT,

    revoked_at TEXT,

    FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON DELETE CASCADE
)
"""


CREATE_AUTH_TOKENS = """
CREATE TABLE IF NOT EXISTS auth_tokens (

    id INTEGER PRIMARY KEY AUTOINCREMENT,

    user_id INTEGER NOT NULL,

    token_hash TEXT NOT NULL UNIQUE
        CHECK(
            length(token_hash) = 64
            AND token_hash NOT GLOB '*[^0-9a-f]*'
        ),

    purpose TEXT NOT NULL
        CHECK(
            purpose IN (
                'email_verification',
                'password_reset'
            )
        ),

    expires_at TEXT NOT NULL,

    used_at TEXT,

    created_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),

    FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON DELETE CASCADE
)
"""


CREATE_AUDIT_LOGS = """
CREATE TABLE IF NOT EXISTS audit_logs (

    id INTEGER PRIMARY KEY AUTOINCREMENT,

    actor_id INTEGER,

    action TEXT NOT NULL,

    target_type TEXT,

    target_id INTEGER,

    details TEXT,

    created_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),

    FOREIGN KEY (actor_id)
        REFERENCES users(id)
        ON DELETE SET NULL
)
"""


CREATE_SCHEMA_MIGRATIONS = """
CREATE TABLE IF NOT EXISTS schema_migrations (

    version INTEGER PRIMARY KEY,

    name TEXT NOT NULL UNIQUE,

    applied_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    )
)
"""


# ==================================================
# 03. DATABASE INDEXES
# ==================================================

INDEX_STATEMENTS = (

    """
    CREATE INDEX IF NOT EXISTS idx_users_role
    ON users(role)
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_users_is_active
    ON users(is_active)
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_auth_identities_user
    ON auth_identities(user_id)
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_user_sessions_user
    ON user_sessions(user_id)
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_user_sessions_expires
    ON user_sessions(expires_at)
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_auth_tokens_user_purpose
    ON auth_tokens(user_id, purpose)
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_auth_tokens_expires
    ON auth_tokens(expires_at)
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_audit_logs_actor
    ON audit_logs(actor_id)
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_audit_logs_created
    ON audit_logs(created_at)
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_flood_reports_user
    ON flood_reports(user_id)
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_verifications_admin
    ON report_verifications(admin_id)
    """,
)


# ==================================================
# 04. DATABASE INSPECTION HELPERS
# ==================================================

def get_table_names(connection) -> set[str]:

    rows = connection.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name NOT LIKE 'sqlite_%'
    """).fetchall()

    return {
        row["name"]
        for row in rows
    }


def get_column_names(
    connection,
    table_name: str,
) -> set[str]:

    allowed_tables = set(
        NEW_TABLES + EXISTING_TABLES
    )

    if table_name not in allowed_tables:

        raise ValueError(
            f"Unsupported table: {table_name}"
        )

    rows = connection.execute(
        f"PRAGMA table_info({table_name})"
    ).fetchall()

    return {
        row["name"]
        for row in rows
    }


def count_existing_records(
    connection,
) -> dict:

    result = {}

    for table_name in EXISTING_TABLES:

        count = connection.execute(
            f"SELECT COUNT(*) FROM {table_name}"
        ).fetchone()[0]

        result[table_name] = count

    return result


# ==================================================
# 05. SCHEMA VALIDATION
# ==================================================

def validate_migration(
    connection,
) -> None:

    actual_tables = get_table_names(
        connection
    )

    expected_tables = set(
        EXISTING_TABLES + NEW_TABLES
    )

    missing_tables = (
        expected_tables - actual_tables
    )

    if missing_tables:

        raise RuntimeError(
            f"Missing tables: {missing_tables}"
        )

    report_columns = get_column_names(
        connection,
        "flood_reports",
    )

    if "user_id" not in report_columns:

        raise RuntimeError(
            "flood_reports.user_id is missing."
        )

    verification_columns = get_column_names(
        connection,
        "report_verifications",
    )

    if "admin_id" not in verification_columns:

        raise RuntimeError(
            "report_verifications.admin_id is missing."
        )

    # Verify new foreign keys.

    for table, column in (
        ("flood_reports", "user_id"),
        ("report_verifications", "admin_id"),
    ):

        foreign_keys = connection.execute(
            f"PRAGMA foreign_key_list({table})"
        ).fetchall()

        exists = any(
            row["table"] == "users"
            and row["from"] == column
            and row["to"] == "id"
            for row in foreign_keys
        )

        if not exists:

            raise RuntimeError(
                f"Missing foreign key: {table}.{column}"
            )

    integrity = connection.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0]

    if integrity != "ok":

        raise RuntimeError(
            f"Database integrity failed: {integrity}"
        )

    violations = connection.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if violations:

        raise RuntimeError(
            f"Foreign key violations: {len(violations)}"
        )


# ==================================================
# 06. MIGRATION V1
# ==================================================

def migrate_authentication_v1(
    connection,
) -> None:

    # Create new authentication tables.

    for statement in (

        CREATE_USERS,
        CREATE_AUTH_IDENTITIES,
        CREATE_USER_SESSIONS,
        CREATE_AUTH_TOKENS,
        CREATE_AUDIT_LOGS,

    ):

        connection.execute(statement)

    # Add report ownership.

    report_columns = get_column_names(
        connection,
        "flood_reports",
    )

    if "user_id" not in report_columns:

        connection.execute("""
            ALTER TABLE flood_reports
            ADD COLUMN user_id INTEGER
                REFERENCES users(id)
                ON DELETE RESTRICT
        """)

        print(
            "[ALTERED] flood_reports.user_id"
        )

    # Add administrator identification.

    verification_columns = get_column_names(
        connection,
        "report_verifications",
    )

    if "admin_id" not in verification_columns:

        connection.execute("""
            ALTER TABLE report_verifications
            ADD COLUMN admin_id INTEGER
                REFERENCES users(id)
                ON DELETE RESTRICT
        """)

        print(
            "[ALTERED] report_verifications.admin_id"
        )

    # Create database indexes.

    for statement in INDEX_STATEMENTS:

        connection.execute(statement)

    validate_migration(connection)

    # Record migration only after validation.

    connection.execute("""
        INSERT INTO schema_migrations (
            version,
            name
        )
        VALUES (?, ?)
    """, (
        MIGRATION_VERSION,
        MIGRATION_NAME,
    ))


# ==================================================
# 07. MIGRATION RUNNER
# ==================================================

def run_migrations() -> bool:

    initialize_database()

    with database_session() as connection:

        # Prevent concurrent migration execution.

        connection.execute(
            "BEGIN IMMEDIATE"
        )

        foreign_keys_enabled = connection.execute(
            "PRAGMA foreign_keys"
        ).fetchone()[0]

        if foreign_keys_enabled != 1:

            raise RuntimeError(
                "SQLite foreign keys are disabled."
            )

        connection.execute(
            CREATE_SCHEMA_MIGRATIONS
        )

        before = count_existing_records(
            connection
        )

        existing = connection.execute("""
            SELECT version, name
            FROM schema_migrations
            WHERE version = ?
        """, (
            MIGRATION_VERSION,
        )).fetchone()

        if existing is not None:

            if existing["name"] != MIGRATION_NAME:

                raise RuntimeError(
                    "Migration version conflict."
                )

            validate_migration(connection)

            print(
                "[SKIPPED] Migration V1 already applied"
            )

            return False

        print(
            "[RUNNING] Migration V1"
        )

        migrate_authentication_v1(
            connection
        )

        after = count_existing_records(
            connection
        )

        if before != after:

            raise RuntimeError(
                "Existing community record counts changed."
            )

        print(
            "[PASS] Existing community data preserved"
        )

    print(
        "[PASS] Migration V1 committed"
    )

    return True


# ==================================================
# 08. DATABASE REPORT
# ==================================================

def inspect_migrated_database() -> None:

    with database_session() as connection:

        validate_migration(connection)

        tables = get_table_names(
            connection
        )

        print("\n===== DATABASE TABLES =====")

        for table_name in sorted(tables):

            if table_name not in set(
                NEW_TABLES + EXISTING_TABLES
            ):
                continue

            count = connection.execute(
                f"SELECT COUNT(*) FROM {table_name}"
            ).fetchone()[0]

            print(
                f"[TABLE] {table_name}: {count}"
            )

        print("\nTotal tables:", len(tables))

        print("\n===== MIGRATION HISTORY =====")

        migrations = connection.execute("""
            SELECT version, name, applied_at
            FROM schema_migrations
            ORDER BY version
        """).fetchall()

        for migration in migrations:

            print(
                "Version:",
                migration["version"],
            )

            print(
                "Name:",
                migration["name"],
            )

            print(
                "Applied at:",
                migration["applied_at"],
            )

        print("\n===== DATABASE SECURITY =====")

        print(
            "Foreign keys:",
            connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0],
        )

        print(
            "Integrity:",
            connection.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0],
        )

        print(
            "Foreign key violations:",
            len(
                connection.execute(
                    "PRAGMA foreign_key_check"
                ).fetchall()
            ),
        )

    print(
        "\n[PASS] Authentication database ready"
    )


# ==================================================
# 09. COMMAND LINE ENTRY POINT
# ==================================================

if __name__ == "__main__":

    print(
        "===== FLOODCANTHO DATABASE MIGRATION ====="
    )

    run_migrations()

    inspect_migrated_database()
