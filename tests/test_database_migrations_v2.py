"""
FloodCanTho Database Migration V2 - Unit Tests.

Tests:
- Fresh database migration.
- Existing database migration.
- Community and authentication data preservation.
- Google authentication challenge constraints.
- Migration history.
- Idempotency and transaction rollback.

All tests use isolated temporary SQLite databases.
"""

import sqlite3
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import contextmanager
from unittest.mock import patch

from backend import database
from backend import database_migrations as v1
from backend import database_migrations_v2 as v2


# ==================================================
# 01. TEST CONSTANTS
# ==================================================

CREATED_AT = "2026-12-12T00:00:00Z"

EXPIRES_AT = "2026-12-12T00:05:00Z"

VALID_USED_AT = "2026-12-12T00:01:00Z"

NONCE_HASH = "a" * 64

BROWSER_HASH = "b" * 64


# ==================================================
# 02. BASE TEST CASE
# ==================================================

class MigrationV2TestCase(unittest.TestCase):

    def setUp(self):

        self.temporary_directory = TemporaryDirectory()

        self.addCleanup(
            self.temporary_directory.cleanup
        )

        self.database_path = (
            Path(self.temporary_directory.name)
            / "test.sqlite3"
        )

        for module in (database, v1, v2):

            patcher = patch.object(
                module,
                "database_session",
                self.database_session,
            )

            patcher.start()

            self.addCleanup(patcher.stop)

        initialize_patcher = patch.object(
            v1,
            "initialize_database",
            self.initialize_database,
        )

        initialize_patcher.start()

        self.addCleanup(
            initialize_patcher.stop
        )

        self.initialize_database()

        v1.run_migrations()

    @contextmanager
    def database_session(self):

        connection = sqlite3.connect(
            self.database_path,
            timeout=30,
        )

        connection.row_factory = sqlite3.Row

        connection.execute(
            "PRAGMA foreign_keys = ON"
        )

        try:

            yield connection

            connection.commit()

        except Exception:

            connection.rollback()

            raise

        finally:

            connection.close()

    def initialize_database(self):

        with self.database_session() as connection:

            connection.executescript(
                database.SCHEMA_SQL
            )

    def apply_migration(self):

        return v2.run_migration_v2()

    def insert_challenge(
        self,
        connection,
        nonce_hash=NONCE_HASH,
        browser_hash=BROWSER_HASH,
        created_at=CREATED_AT,
        expires_at=EXPIRES_AT,
        used_at=None,
    ):

        return connection.execute("""
            INSERT INTO google_auth_challenges (
                nonce_hash,
                browser_binding_hash,
                created_at,
                expires_at,
                used_at
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            nonce_hash,
            browser_hash,
            created_at,
            expires_at,
            used_at,
        )).lastrowid


# ==================================================
# 03. MIGRATION EXECUTION
# ==================================================

class TestMigrationExecution(MigrationV2TestCase):

    def test_01_successful_migration(self):

        self.assertTrue(
            self.apply_migration()
        )

        with self.database_session() as connection:

            v2.validate_migration_v2(connection)

    def test_02_expected_database_tables(self):

        self.apply_migration()

        with self.database_session() as connection:

            tables = v1.get_table_names(
                connection
            )

            expected_tables = (
                set(v1.EXISTING_TABLES)
                | set(v1.NEW_TABLES)
                | {"google_auth_challenges"}
            )

            self.assertEqual(
                tables,
                expected_tables,
            )

            self.assertEqual(len(tables), 11)

    def test_03_migration_history(self):

        self.apply_migration()

        with self.database_session() as connection:

            history = v2.get_migration_history(
                connection
            )

            self.assertEqual(
                history,
                {
                    1: "authentication_and_rbac",
                    2: "google_authentication_challenges",
                },
            )

    def test_04_duplicate_migration(self):

        self.assertTrue(
            self.apply_migration()
        )

        self.assertFalse(
            self.apply_migration()
        )

        with self.database_session() as connection:

            history = v2.get_migration_history(
                connection
            )

            self.assertEqual(len(history), 2)

    def test_05_full_migration_runner(self):

        fresh_path = (
            Path(self.temporary_directory.name)
            / "fresh.sqlite3"
        )

        self.database_path = fresh_path

        self.assertFalse(
            fresh_path.exists()
        )

        self.assertTrue(
            v2.run_all_migrations()
        )

        self.assertFalse(
            v2.run_all_migrations()
        )

        with self.database_session() as connection:

            v2.validate_migration_v2(connection)

            history = v2.get_migration_history(
                connection
            )

            self.assertEqual(
                set(history),
                {1, 2},
            )


# ==================================================
# 04. DATA PRESERVATION
# ==================================================

class TestDataPreservation(MigrationV2TestCase):

    def test_06_preserve_community_data(self):

        with self.database_session() as connection:

            connection.execute("""
                INSERT INTO flood_videos (
                    title,
                    location_name,
                    source_name,
                    source_url
                )
                VALUES (?, ?, ?, ?)
            """, (
                "Historical Flood Video",
                "Ninh Kieu",
                "Test Source",
                "https://example.com/video",
            ))

            before = [
                tuple(row)
                for row in connection.execute(
                    "SELECT * FROM flood_videos"
                ).fetchall()
            ]

        self.apply_migration()

        with self.database_session() as connection:

            after = [
                tuple(row)
                for row in connection.execute(
                    "SELECT * FROM flood_videos"
                ).fetchall()
            ]

            self.assertEqual(before, after)

    def test_07_preserve_authentication_data(self):

        with self.database_session() as connection:

            user_id = connection.execute("""
                INSERT INTO users (
                    full_name,
                    email,
                    role,
                    email_verified
                )
                VALUES (?, ?, ?, ?)
            """, (
                "Test Member",
                "member@example.com",
                "member",
                1,
            )).lastrowid

            connection.execute("""
                INSERT INTO auth_identities (
                    user_id,
                    provider,
                    provider_subject,
                    provider_email
                )
                VALUES (?, ?, ?, ?)
            """, (
                user_id,
                "google",
                "123456789",
                "member@example.com",
            ))

            before = {
                table: [
                    tuple(row)
                    for row in connection.execute(
                        f"SELECT * FROM {table}"
                    ).fetchall()
                ]
                for table in v2.PRESERVED_TABLES
            }

        self.apply_migration()

        with self.database_session() as connection:

            after = {
                table: [
                    tuple(row)
                    for row in connection.execute(
                        f"SELECT * FROM {table}"
                    ).fetchall()
                ]
                for table in v2.PRESERVED_TABLES
            }

            self.assertEqual(before, after)

    def test_08_preserve_challenge_on_rerun(self):

        self.apply_migration()

        with self.database_session() as connection:

            challenge_id = self.insert_challenge(
                connection
            )

        self.assertFalse(
            self.apply_migration()
        )

        with self.database_session() as connection:

            row = connection.execute("""
                SELECT *
                FROM google_auth_challenges
                WHERE id = ?
            """, (
                challenge_id,
            )).fetchone()

            self.assertIsNotNone(row)

            self.assertEqual(
                row["nonce_hash"],
                NONCE_HASH,
            )


# ==================================================
# 05. CHALLENGE CONSTRAINTS
# ==================================================

class TestChallengeConstraints(MigrationV2TestCase):

    def setUp(self):

        super().setUp()

        self.apply_migration()

    def test_09_valid_challenge(self):

        with self.database_session() as connection:

            challenge_id = self.insert_challenge(
                connection
            )

            self.assertGreater(
                challenge_id,
                0,
            )

    def test_10_duplicate_nonce(self):

        with self.database_session() as connection:

            self.insert_challenge(connection)

            with self.assertRaises(
                sqlite3.IntegrityError
            ):

                self.insert_challenge(
                    connection,
                    browser_hash="c" * 64,
                )

    def test_11_invalid_nonce_hash(self):

        with self.database_session() as connection:

            for value in (
                "",
                "a" * 63,
                "a" * 65,
                "g" * 64,
                "A" * 64,
                None,
            ):

                with self.subTest(value=value):

                    with self.assertRaises(
                        sqlite3.IntegrityError
                    ):

                        self.insert_challenge(
                            connection,
                            nonce_hash=value,
                        )

    def test_12_invalid_browser_hash(self):

        with self.database_session() as connection:

            for value in (
                "",
                "b" * 63,
                "b" * 65,
                "z" * 64,
                None,
            ):

                with self.subTest(value=value):

                    with self.assertRaises(
                        sqlite3.IntegrityError
                    ):

                        self.insert_challenge(
                            connection,
                            browser_hash=value,
                        )

    def test_13_invalid_expiration(self):

        with self.database_session() as connection:

            for expires_at in (
                CREATED_AT,
                "2026-12-11T23:59:59Z",
            ):

                with self.subTest(
                    expires_at=expires_at
                ):

                    with self.assertRaises(
                        sqlite3.IntegrityError
                    ):

                        self.insert_challenge(
                            connection,
                            expires_at=expires_at,
                        )

    def test_14_valid_used_timestamp(self):

        with self.database_session() as connection:

            challenge_id = self.insert_challenge(
                connection,
                used_at=VALID_USED_AT,
            )

            self.assertGreater(
                challenge_id,
                0,
            )

    def test_15_invalid_used_timestamp(self):

        with self.database_session() as connection:

            for used_at in (
                "2026-12-11T23:59:59Z",
                EXPIRES_AT,
                "2026-12-12T00:06:00Z",
            ):

                with self.subTest(used_at=used_at):

                    with self.assertRaises(
                        sqlite3.IntegrityError
                    ):

                        self.insert_challenge(
                            connection,
                            used_at=used_at,
                        )


# ==================================================
# 06. SCHEMA SECURITY AND ROLLBACK
# ==================================================

class TestMigrationSecurity(MigrationV2TestCase):

    def test_16_database_integrity(self):

        self.apply_migration()

        with self.database_session() as connection:

            result = connection.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

            self.assertEqual(
                result,
                "ok",
            )

    def test_17_foreign_key_integrity(self):

        self.apply_migration()

        with self.database_session() as connection:

            enabled = connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0]

            violations = connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            self.assertEqual(enabled, 1)

            self.assertFalse(violations)

    def test_18_missing_index_detected(self):

        self.apply_migration()

        with self.database_session() as connection:

            connection.execute("""
                DROP INDEX idx_google_challenges_expires
            """)

            with self.assertRaises(RuntimeError):

                v2.validate_migration_v2(
                    connection
                )

    def test_19_migration_version_conflict(self):

        with self.database_session() as connection:

            connection.execute("""
                INSERT INTO schema_migrations (
                    version,
                    name
                )
                VALUES (2, 'invalid_migration')
            """)

        with self.assertRaises(RuntimeError):

            self.apply_migration()

    def test_20_transaction_rollback(self):

        with patch.object(
            v2,
            "validate_migration_v2",
            side_effect=RuntimeError(
                "Simulated migration failure"
            ),
        ):

            with self.assertRaises(RuntimeError):

                self.apply_migration()

        with self.database_session() as connection:

            tables = v1.get_table_names(
                connection
            )

            self.assertNotIn(
                "google_auth_challenges",
                tables,
            )

            history = v2.get_migration_history(
                connection
            )

            self.assertEqual(
                set(history),
                {1},
            )

        self.assertTrue(
            self.apply_migration()
        )


# ==================================================
# 07. MAIN
# ==================================================

if __name__ == "__main__":

    unittest.main(verbosity=2)
