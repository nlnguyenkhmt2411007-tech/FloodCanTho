"""
FloodCanTho Database Migration V2.

Google authentication challenges:
- SHA-256 nonce storage.
- Browser binding.
- Challenge expiration.
- Single-use authentication.
- Versioned and transactional migration.

Existing community and authentication data is preserved.
"""

from backend.database import database_session

from backend import database_migrations as migration_v1


# ==================================================
# 01. MIGRATION CONFIGURATION
# ==================================================

MIGRATION_VERSION = 2

MIGRATION_NAME = "google_authentication_challenges"

CHALLENGE_TABLE = "google_auth_challenges"

CHALLENGE_EXPIRATION_SECONDS = 300


# ==================================================
# 02. DATABASE SCHEMA
# ==================================================

CREATE_GOOGLE_AUTH_CHALLENGES = """
CREATE TABLE IF NOT EXISTS google_auth_challenges (

    id INTEGER PRIMARY KEY AUTOINCREMENT,

    nonce_hash TEXT NOT NULL UNIQUE
        CHECK(
            length(nonce_hash) = 64
            AND nonce_hash NOT GLOB '*[^0-9a-f]*'
        ),

    browser_binding_hash TEXT NOT NULL
        CHECK(
            length(browser_binding_hash) = 64
            AND browser_binding_hash NOT GLOB '*[^0-9a-f]*'
        ),

    created_at TEXT NOT NULL,

    expires_at TEXT NOT NULL,

    used_at TEXT,

    CHECK(
        expires_at > created_at
    ),

    CHECK(
        used_at IS NULL
        OR (
            used_at >= created_at
            AND used_at < expires_at
        )
    )
)
"""


INDEX_STATEMENTS = (

    """
    CREATE INDEX IF NOT EXISTS idx_google_challenges_expires
    ON google_auth_challenges(expires_at)
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_google_challenges_binding
    ON google_auth_challenges(browser_binding_hash)
    """,

)


EXPECTED_COLUMNS = frozenset({
    "id",
    "nonce_hash",
    "browser_binding_hash",
    "created_at",
    "expires_at",
    "used_at",
})


EXPECTED_INDEXES = frozenset({
    "idx_google_challenges_expires",
    "idx_google_challenges_binding",
})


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
)


# ==================================================
# 03. DATABASE INSPECTION HELPERS
# ==================================================

def count_preserved_records(connection) -> dict:

    return {
        table_name: connection.execute(
            f"SELECT COUNT(*) FROM {table_name}"
        ).fetchone()[0]

        for table_name in PRESERVED_TABLES
    }


def get_migration_history(connection) -> dict:

    rows = connection.execute("""
        SELECT version, name
        FROM schema_migrations
        ORDER BY version
    """).fetchall()

    return {
        row["version"]: row["name"]
        for row in rows
    }


def validate_migration_history(connection) -> dict:

    history = get_migration_history(connection)

    supported_history = {
        1: migration_v1.MIGRATION_NAME,
        2: MIGRATION_NAME,
        3: "community_ownership_and_moderation",
    }

    if history.get(1) != supported_history[1]:

        raise RuntimeError(
            "Migration V1 is missing or invalid."
        )

    if (
        2 in history
        and history[2] != supported_history[2]
    ):

        raise RuntimeError(
            "Migration V2 version conflict."
        )

    if any(
        version not in supported_history
        for version in history
    ):

        raise RuntimeError(
            "Unsupported database migration version."
        )

    if 3 in history:

        if 2 not in history:

            raise RuntimeError(
                "Migration V3 requires Migration V2."
            )

        if history[3] != supported_history[3]:

            raise RuntimeError(
                "Migration V3 version conflict."
            )

    return history


# ==================================================
# 04. SCHEMA VALIDATION
# ==================================================

def validate_migration_v2(connection) -> None:

    # Validate the existing V1 database first.

    migration_v1.validate_migration(connection)

    tables = migration_v1.get_table_names(
        connection
    )

    if CHALLENGE_TABLE not in tables:

        raise RuntimeError(
            "Google authentication challenge table is missing."
        )

    columns = connection.execute("""
        PRAGMA table_info(google_auth_challenges)
    """).fetchall()

    actual_columns = {
        row["name"]
        for row in columns
    }

    if actual_columns != EXPECTED_COLUMNS:

        raise RuntimeError(
            "Invalid Google authentication challenge schema."
        )

    column_map = {
        row["name"]: row
        for row in columns
    }

    if column_map["id"]["pk"] != 1:

        raise RuntimeError(
            "Google challenge primary key is missing."
        )

    required_columns = (
        "nonce_hash",
        "browser_binding_hash",
        "created_at",
        "expires_at",
    )

    for column in required_columns:

        if column_map[column]["notnull"] != 1:

            raise RuntimeError(
                f"Required challenge column is nullable: {column}"
            )

    indexes = connection.execute("""
        PRAGMA index_list(google_auth_challenges)
    """).fetchall()

    actual_indexes = {
        row["name"]
        for row in indexes
    }

    if not EXPECTED_INDEXES.issubset(
        actual_indexes
    ):

        raise RuntimeError(
            "Google authentication challenge indexes are missing."
        )

    # Verify the UNIQUE constraint on nonce_hash.

    unique_nonce_index = False

    for index in indexes:

        if index["unique"] != 1:
            continue

        index_name = index["name"]

        quoted_name = (
            '"'
            + index_name.replace('"', '""')
            + '"'
        )

        index_columns = connection.execute(
            f"PRAGMA index_info({quoted_name})"
        ).fetchall()

        names = [
            row["name"]
            for row in index_columns
        ]

        if (
            names == ["nonce_hash"]
            and index["partial"] == 0
        ):

            unique_nonce_index = True

            break

    if not unique_nonce_index:

        raise RuntimeError(
            "Unique nonce constraint is missing."
        )

    foreign_keys_enabled = connection.execute(
        "PRAGMA foreign_keys"
    ).fetchone()[0]

    if foreign_keys_enabled != 1:

        raise RuntimeError(
            "SQLite foreign keys are disabled."
        )


# ==================================================
# 05. MIGRATION V2
# ==================================================

def migrate_google_authentication_v2(
    connection,
) -> None:

    connection.execute(
        CREATE_GOOGLE_AUTH_CHALLENGES
    )

    for statement in INDEX_STATEMENTS:

        connection.execute(statement)

    validate_migration_v2(connection)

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
# 06. MIGRATION V2 RUNNER
# ==================================================

def run_migration_v2() -> bool:

    with database_session() as connection:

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

        history = validate_migration_history(
            connection
        )

        if MIGRATION_VERSION in history:

            validate_migration_v2(connection)

            print(
                "[SKIPPED] Migration V2 already applied"
            )

            return False

        before = count_preserved_records(
            connection
        )

        print(
            "[RUNNING] Migration V2"
        )

        migrate_google_authentication_v2(
            connection
        )

        after = count_preserved_records(
            connection
        )

        if before != after:

            raise RuntimeError(
                "Existing database record counts changed."
            )

        print(
            "[PASS] Existing community data preserved"
        )

        print(
            "[PASS] Existing authentication data preserved"
        )

    print(
        "[PASS] Migration V2 committed"
    )

    return True


# ==================================================
# 07. FULL MIGRATION RUNNER
# ==================================================

def run_all_migrations() -> bool:

    applied_v1 = migration_v1.run_migrations()

    applied_v2 = run_migration_v2()

    return applied_v1 or applied_v2


# ==================================================
# 08. DATABASE INSPECTION
# ==================================================

def inspect_migrated_database_v2() -> None:

    with database_session() as connection:

        history = validate_migration_history(
            connection
        )

        if history.get(2) != MIGRATION_NAME:

            raise RuntimeError(
                "Migration V2 has not been applied."
            )

        validate_migration_v2(connection)

        tables = migration_v1.get_table_names(
            connection
        )

        allowed_tables = (
            set(migration_v1.EXISTING_TABLES)
            | set(migration_v1.NEW_TABLES)
            | {CHALLENGE_TABLE}
        )

        print("\n===== DATABASE TABLES =====")

        for table_name in sorted(
            tables & allowed_tables
        ):

            count = connection.execute(
                f"SELECT COUNT(*) FROM {table_name}"
            ).fetchone()[0]

            print(
                f"[TABLE] {table_name}: {count}"
            )

        print("Total tables:", len(tables))

        print("\n===== MIGRATION HISTORY =====")

        rows = connection.execute("""
            SELECT version, name, applied_at
            FROM schema_migrations
            ORDER BY version
        """).fetchall()

        for row in rows:

            print(
                f"[V{row['version']}] "
                f"{row['name']} - "
                f"{row['applied_at']}"
            )

        print("\n===== DATABASE SECURITY =====")

        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        print("Integrity:", integrity)

        print(
            "Foreign key violations:",
            len(violations),
        )

        print(
            "[PASS] Unique nonce constraint"
        )

        print(
            "[PASS] Google challenge schema validated"
        )

    print("\n===== FINAL RESULT =====")

    print(
        "[PASS] FloodCanTho Database V2 ready"
    )


# ==================================================
# 09. COMMAND LINE ENTRY POINT
# ==================================================

if __name__ == "__main__":

    print(
        "===== FLOODCANTHO DATABASE MIGRATION V2 ====="
    )

    run_all_migrations()

    inspect_migrated_database_v2()
