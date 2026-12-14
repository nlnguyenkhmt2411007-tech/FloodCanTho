
"""
FloodCanTho UI 2.2

Database migration and authentication schema tests.

All tests use temporary databases.
No production accounts or reports are created.
"""

import io
import sqlite3
import tempfile
import unittest

from pathlib import Path
from contextlib import redirect_stdout
from unittest.mock import patch

from backend import database
from backend import database_migrations as migrations


class TestDatabaseMigrations(unittest.TestCase):

    # ==============================================
    # 01. TEST ENVIRONMENT
    # ==============================================

    def setUp(self):

        self.temp_dir = tempfile.TemporaryDirectory()

        self.addCleanup(
            self.temp_dir.cleanup
        )

        self.root = Path(
            self.temp_dir.name
        )

        self.db_path = (
            self.root / "test_auth.db"
        )

        self.upload_dir = (
            self.root / "uploads"
        )

        self.patcher = patch.multiple(
            database,
            COMMUNITY_DIR=self.root,
            COMMUNITY_DB_PATH=self.db_path,
            COMMUNITY_UPLOADS_DIR=self.upload_dir,
        )

        self.patcher.start()

        self.addCleanup(
            self.patcher.stop
        )

        database.initialize_database()

    # ==============================================
    # 02. HELPERS
    # ==============================================

    def migrate(self):

        with redirect_stdout(io.StringIO()):

            return migrations.run_migrations()

    def create_user(
        self,
        email="member@example.com",
        role=None,
        password_hash=None,
    ):

        with database.database_session() as conn:

            if role is None:

                cursor = conn.execute("""
                    INSERT INTO users (
                        full_name,
                        email,
                        password_hash
                    )
                    VALUES (?, ?, ?)
                """, (
                    "Test Member",
                    email,
                    password_hash,
                ))

            else:

                cursor = conn.execute("""
                    INSERT INTO users (
                        full_name,
                        email,
                        password_hash,
                        role
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    "Test Member",
                    email,
                    password_hash,
                    role,
                ))

            return cursor.lastrowid

    def create_session(
        self,
        user_id,
        token_hash,
    ):

        with database.database_session() as conn:

            conn.execute("""
                INSERT INTO user_sessions (
                    user_id,
                    token_hash,
                    expires_at
                )
                VALUES (?, ?, ?)
            """, (
                user_id,
                token_hash,
                "2099-01-01T00:00:00Z",
            ))

    # ==============================================
    # TC01 - SUCCESSFUL MIGRATION
    # ==============================================

    def test_01_successful_migration(self):

        self.assertTrue(
            self.migrate()
        )

        with database.database_session() as conn:

            tables = migrations.get_table_names(
                conn
            )

            self.assertEqual(
                len(tables),
                10,
            )

    # ==============================================
    # TC02 - DUPLICATE MIGRATION
    # ==============================================

    def test_02_duplicate_migration(self):

        self.assertTrue(
            self.migrate()
        )

        self.assertFalse(
            self.migrate()
        )

        with database.database_session() as conn:

            count = conn.execute("""
                SELECT COUNT(*)
                FROM schema_migrations
            """).fetchone()[0]

            self.assertEqual(count, 1)

    # ==============================================
    # TC03 - PRESERVE HISTORICAL VIDEOS
    # ==============================================

    def test_03_preserve_video_data(self):

        with database.database_session() as conn:

            conn.execute("""
                INSERT INTO flood_videos (
                    title,
                    location_name,
                    source_name,
                    source_url
                )
                VALUES (?, ?, ?, ?)
            """, (
                "Synthetic test video",
                "Test location",
                "Test source",
                "https://example.com/test-video",
            ))

            before = [
                dict(row)
                for row in conn.execute("""
                    SELECT *
                    FROM flood_videos
                    ORDER BY id
                """).fetchall()
            ]

        self.migrate()

        with database.database_session() as conn:

            after = [
                dict(row)
                for row in conn.execute("""
                    SELECT *
                    FROM flood_videos
                    ORDER BY id
                """).fetchall()
            ]

            self.assertEqual(
                before,
                after,
            )

    # ==============================================
    # TC04 - DEFAULT MEMBER ROLE
    # ==============================================

    def test_04_default_member_role(self):

        self.migrate()

        user_id = self.create_user()

        with database.database_session() as conn:

            user = conn.execute("""
                SELECT role, email_verified, is_active
                FROM users
                WHERE id = ?
            """, (user_id,)).fetchone()

            self.assertEqual(
                user["role"],
                "member",
            )

            self.assertEqual(
                user["email_verified"],
                0,
            )

            self.assertEqual(
                user["is_active"],
                1,
            )

    # ==============================================
    # TC05 - UNIQUE EMAIL
    # ==============================================

    def test_05_duplicate_email(self):

        self.migrate()

        self.create_user(
            email="member@example.com"
        )

        with self.assertRaises(
            sqlite3.IntegrityError
        ):

            self.create_user(
                email="MEMBER@example.com"
            )

    # ==============================================
    # TC06 - INVALID ROLE
    # ==============================================

    def test_06_invalid_role(self):

        self.migrate()

        with self.assertRaises(
            sqlite3.IntegrityError
        ):

            self.create_user(
                role="invalid_role"
            )

    # ==============================================
    # TC07 - GOOGLE ACCOUNT
    # ==============================================

    def test_07_google_account(self):

        self.migrate()

        user_id = self.create_user(
            password_hash=None
        )

        with database.database_session() as conn:

            conn.execute("""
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
                "synthetic-google-subject",
                "member@example.com",
            ))

            user = conn.execute("""
                SELECT password_hash
                FROM users
                WHERE id = ?
            """, (user_id,)).fetchone()

            self.assertIsNone(
                user["password_hash"]
            )

    # ==============================================
    # TC08 - UNIQUE GOOGLE SUBJECT
    # ==============================================

    def test_08_duplicate_google_subject(self):

        self.migrate()

        first = self.create_user(
            email="first@example.com"
        )

        second = self.create_user(
            email="second@example.com"
        )

        with database.database_session() as conn:

            conn.execute("""
                INSERT INTO auth_identities (
                    user_id,
                    provider,
                    provider_subject
                )
                VALUES (?, 'google', ?)
            """, (
                first,
                "test-google-subject",
            ))

        with self.assertRaises(
            sqlite3.IntegrityError
        ):

            with database.database_session() as conn:

                conn.execute("""
                    INSERT INTO auth_identities (
                        user_id,
                        provider,
                        provider_subject
                    )
                    VALUES (?, 'google', ?)
                """, (
                    second,
                    "test-google-subject",
                ))

    # ==============================================
    # TC09 - INVALID SESSION TOKEN
    # ==============================================

    def test_09_invalid_session_hash(self):

        self.migrate()

        user_id = self.create_user()

        invalid_hashes = (
            "invalid-token",
            "z" * 64,
            "a" * 63,
        )

        for token_hash in invalid_hashes:

            with self.subTest(token_hash=token_hash):

                with self.assertRaises(
                    sqlite3.IntegrityError
                ):

                    self.create_session(
                        user_id,
                        token_hash,
                    )

    # ==============================================
    # TC10 - UNIQUE SESSION TOKEN
    # ==============================================

    def test_10_duplicate_session_hash(self):

        self.migrate()

        user_id = self.create_user()

        token_hash = "a" * 64

        self.create_session(
            user_id,
            token_hash,
        )

        with self.assertRaises(
            sqlite3.IntegrityError
        ):

            self.create_session(
                user_id,
                token_hash,
            )

    # ==============================================
    # TC11 - AUTH TOKEN PURPOSE
    # ==============================================

    def test_11_invalid_token_purpose(self):

        self.migrate()

        user_id = self.create_user()

        with self.assertRaises(
            sqlite3.IntegrityError
        ):

            with database.database_session() as conn:

                conn.execute("""
                    INSERT INTO auth_tokens (
                        user_id,
                        token_hash,
                        purpose,
                        expires_at
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    user_id,
                    "b" * 64,
                    "invalid_purpose",
                    "2099-01-01T00:00:00Z",
                ))

    # ==============================================
    # TC12 - REPORT OWNER FOREIGN KEY
    # ==============================================

    def test_12_invalid_report_owner(self):

        self.migrate()

        with self.assertRaises(
            sqlite3.IntegrityError
        ):

            with database.database_session() as conn:

                conn.execute("""
                    INSERT INTO flood_reports (
                        latitude,
                        longitude,
                        location_name,
                        severity,
                        observed_at,
                        user_id
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    10.045,
                    105.750,
                    "Test location",
                    "medium",
                    "2026-01-01T00:00:00Z",
                    999999,
                ))

    # ==============================================
    # TC13 - DATABASE INTEGRITY
    # ==============================================

    def test_13_database_integrity(self):

        self.migrate()

        with database.database_session() as conn:

            result = conn.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

            self.assertEqual(
                result,
                "ok",
            )

    # ==============================================
    # TC14 - FOREIGN KEY VALIDATION
    # ==============================================

    def test_14_foreign_keys(self):

        self.migrate()

        with database.database_session() as conn:

            enabled = conn.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0]

            violations = conn.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            self.assertEqual(enabled, 1)

            self.assertEqual(
                len(violations),
                0,
            )

            migrations.validate_migration(
                conn
            )

    # ==============================================
    # TC15 - MIGRATION ROLLBACK
    # ==============================================

    def test_15_migration_rollback(self):

        with patch.object(
            migrations,
            "validate_migration",
            side_effect=RuntimeError(
                "Forced migration failure"
            ),
        ):

            with self.assertRaises(
                RuntimeError
            ):

                self.migrate()

        with database.database_session() as conn:

            tables = migrations.get_table_names(
                conn
            )

            self.assertNotIn(
                "users",
                tables,
            )

            self.assertNotIn(
                "schema_migrations",
                tables,
            )

            columns = migrations.get_column_names(
                conn,
                "flood_reports",
            )

            self.assertNotIn(
                "user_id",
                columns,
            )

            columns = migrations.get_column_names(
                conn,
                "report_verifications",
            )

            self.assertNotIn(
                "admin_id",
                columns,
            )

        # A failed migration must be retryable.

        self.assertTrue(
            self.migrate()
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
