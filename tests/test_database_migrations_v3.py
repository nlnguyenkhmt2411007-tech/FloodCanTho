"""
FloodCanTho Database Migration V3 Tests.

Version: 1.0

25 automated tests covering:
- Migration execution.
- Legacy data preservation.
- Database constraints.
- Migration history compatibility.
- Transaction rollback.
- Super administrator uniqueness.

All tests use isolated temporary SQLite databases.
"""

import io
import sqlite3
import tempfile
import unittest

from pathlib import Path
from contextlib import redirect_stdout
from unittest.mock import patch

from backend import database

from backend import database_migrations_v2 as v2
from backend import database_migrations_v3 as v3

from tools.bootstrap_super_admin import (
    BootstrapRequest,
    bootstrap_super_admin,
)


class TestDatabaseMigrationV3(unittest.TestCase):

    PASSWORD = "SyntheticAdminPassword2026!"

    EXPECTED_HISTORY = {
        1: "authentication_and_rbac",
        2: "google_authentication_challenges",
        3: "community_ownership_and_moderation",
    }

    # ==============================================
    # 01. ISOLATED TEST DATABASE
    # ==============================================

    def setUp(self):

        temporary = tempfile.TemporaryDirectory()

        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)

        self.db_path = (
            self.root / "migration_v3_test.db"
        )

        patcher = patch.multiple(
            database,
            COMMUNITY_DIR=self.root,
            COMMUNITY_DB_PATH=self.db_path,
            COMMUNITY_UPLOADS_DIR=self.root / "uploads",
        )

        patcher.start()

        self.addCleanup(patcher.stop)

        with redirect_stdout(io.StringIO()):

            v2.run_all_migrations()

        self.assertTrue(self.db_path.is_file())


    # ==============================================
    # 02. TEST HELPERS
    # ==============================================

    def apply_migration(self):

        with redirect_stdout(io.StringIO()):

            return v3.run_migration_v3()

    def create_admin(self):

        result = bootstrap_super_admin(
            BootstrapRequest(
                full_name="Test Super Administrator",
                email="admin@example.com",
                password=self.PASSWORD,
                confirm_password=self.PASSWORD,
            )
        )

        return result.user_id

    def create_report(
        self,
        user_id=None,
        status="approved",
    ):

        with database.database_session() as conn:

            cursor = conn.execute("""
                INSERT INTO flood_reports(
                    latitude,
                    longitude,
                    location_name,
                    severity,
                    estimated_depth_cm,
                    description,
                    observed_at,
                    status,
                    user_id
                )
                VALUES(
                    10.045,
                    105.751,
                    'Test Flood Location',
                    'high',
                    35,
                    'Synthetic flood report',
                    '2026-12-01T08:00:00Z',
                    ?,
                    ?
                )
            """, (
                status,
                user_id,
            ))

            return cursor.lastrowid

    def create_video(self):

        with database.database_session() as conn:

            cursor = conn.execute("""
                INSERT INTO flood_videos(
                    title,
                    location_name,
                    source_name,
                    source_url
                )
                VALUES(
                    'Synthetic Flood Video',
                    'Test Location',
                    'Test Source',
                    'https://example.com/video'
                )
            """)

            return cursor.lastrowid

    def create_verification(
        self,
        report_id,
        admin_id=None,
    ):

        with database.database_session() as conn:

            cursor = conn.execute("""
                INSERT INTO report_verifications(
                    report_id,
                    decision,
                    note,
                    admin_id
                )
                VALUES(
                    ?,
                    'approved',
                    'Legacy approval',
                    ?
                )
            """, (
                report_id,
                admin_id,
            ))

            return cursor.lastrowid

    def execute_sql(
        self,
        statement,
        parameters=(),
    ):

        with database.database_session() as conn:

            return conn.execute(
                statement,
                parameters,
            ).rowcount

    def get_row(
        self,
        table,
        record_id,
    ):

        allowed = {
            "flood_reports",
            "report_images",
            "report_verifications",
            "flood_videos",
            "users",
        }

        if table not in allowed:

            raise ValueError(
                "Unsupported test table"
            )

        with database.database_session() as conn:

            row = conn.execute(
                f"SELECT * FROM {table} WHERE id = ?",
                (record_id,),
            ).fetchone()

            return dict(row) if row else None

    def snapshot_counts(self):

        with database.database_session() as conn:

            return v3.snapshot_record_counts(conn)


    # ==============================================
    # 03. MIGRATION EXECUTION
    # 5 TESTS
    # ==============================================

    def test_01_migration_pending(self):

        status = v3.inspect_migration_v3()

        self.assertFalse(
            status["applied"]
        )

    def test_02_successful_migration(self):

        self.assertTrue(
            self.apply_migration()
        )

        self.assertTrue(
            v3.inspect_migration_v3()["applied"]
        )

    def test_03_migration_history(self):

        self.apply_migration()

        with database.database_session() as conn:

            self.assertEqual(
                v3.get_migration_history(conn),
                self.EXPECTED_HISTORY,
            )

    def test_04_all_new_columns_created(self):

        self.apply_migration()

        with database.database_session() as conn:

            for table, definitions in (
                v3.COLUMN_DEFINITIONS.items()
            ):

                with self.subTest(table=table):

                    columns = v3.get_columns(
                        conn,
                        table,
                    )

                    self.assertTrue(
                        set(definitions).issubset(columns)
                    )

    def test_05_all_new_indexes_created(self):

        self.apply_migration()

        with database.database_session() as conn:

            indexes = {
                row["name"]
                for row in conn.execute("""
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'index'
                """)
            }

            self.assertEqual(
                len(v3.INDEX_DEFINITIONS),
                8,
            )

            self.assertTrue(
                set(v3.INDEX_DEFINITIONS).issubset(
                    indexes
                )
            )

            v3.validate_v3_structure(conn)


    # ==============================================
    # 04. LEGACY DATA PRESERVATION
    # 5 TESTS
    # ==============================================

    def test_06_preserve_report_values(self):

        report_id = self.create_report()

        before = self.get_row(
            "flood_reports",
            report_id,
        )

        self.apply_migration()

        after = self.get_row(
            "flood_reports",
            report_id,
        )

        for field, value in before.items():

            self.assertEqual(
                after[field],
                value,
            )

        self.assertEqual(
            after["revision"],
            1,
        )

        self.assertEqual(
            after["is_hidden"],
            0,
        )

        self.assertEqual(
            after["updated_at"],
            before["created_at"],
        )

    def test_07_preserve_report_ownership(self):

        admin_id = self.create_admin()

        report_id = self.create_report(
            user_id=admin_id
        )

        self.apply_migration()

        self.assertEqual(
            self.get_row(
                "flood_reports",
                report_id,
            )["user_id"],
            admin_id,
        )

    def test_08_preserve_images_and_verifications(self):

        admin_id = self.create_admin()

        report_id = self.create_report(
            user_id=admin_id
        )

        verification_id = self.create_verification(
            report_id,
            admin_id,
        )

        with database.database_session() as conn:

            cursor = conn.execute("""
                INSERT INTO report_images(
                    report_id,
                    file_path,
                    mime_type,
                    file_size_bytes
                )
                VALUES(
                    ?,
                    'synthetic-image.jpg',
                    'image/jpeg',
                    1024
                )
            """, (report_id,))

            image_id = cursor.lastrowid

        image_before = self.get_row(
            "report_images",
            image_id,
        )

        verification_before = self.get_row(
            "report_verifications",
            verification_id,
        )

        self.apply_migration()

        self.assertEqual(
            self.get_row(
                "report_images",
                image_id,
            ),
            image_before,
        )

        verification = self.get_row(
            "report_verifications",
            verification_id,
        )

        for field, value in (
            verification_before.items()
        ):

            self.assertEqual(
                verification[field],
                value,
            )

        self.assertEqual(
            verification["report_revision"],
            1,
        )

    def test_09_preserve_video_values(self):

        video_id = self.create_video()

        before = self.get_row(
            "flood_videos",
            video_id,
        )

        self.apply_migration()

        after = self.get_row(
            "flood_videos",
            video_id,
        )

        for field, value in before.items():

            self.assertEqual(
                after[field],
                value,
            )

        self.assertEqual(
            after["is_active"],
            1,
        )

        self.assertIsNone(
            after["created_by"]
        )

        self.assertIsNone(
            after["updated_by"]
        )

        self.assertEqual(
            after["updated_at"],
            before["created_at"],
        )

    def test_10_preserve_admin_and_record_counts(self):

        admin_id = self.create_admin()

        self.create_report(
            user_id=admin_id
        )

        self.create_video()

        user_before = self.get_row(
            "users",
            admin_id,
        )

        counts_before = self.snapshot_counts()

        self.apply_migration()

        self.assertEqual(
            self.get_row(
                "users",
                admin_id,
            ),
            user_before,
        )

        self.assertEqual(
            self.snapshot_counts(),
            counts_before,
        )


    # ==============================================
    # 05. DATABASE CONSTRAINTS
    # 6 TESTS
    # ==============================================

    def test_11_invalid_report_revision(self):

        report_id = self.create_report()

        self.apply_migration()

        for invalid in (0, -1):

            with self.subTest(value=invalid):

                with self.assertRaises(
                    sqlite3.IntegrityError
                ):

                    self.execute_sql("""
                        UPDATE flood_reports
                        SET revision = ?
                        WHERE id = ?
                    """, (
                        invalid,
                        report_id,
                    ))

    def test_12_invalid_report_visibility(self):

        report_id = self.create_report()

        self.apply_migration()

        for invalid in (-1, 2):

            with self.subTest(value=invalid):

                with self.assertRaises(
                    sqlite3.IntegrityError
                ):

                    self.execute_sql("""
                        UPDATE flood_reports
                        SET is_hidden = ?
                        WHERE id = ?
                    """, (
                        invalid,
                        report_id,
                    ))

    def test_13_invalid_hidden_reason(self):

        report_id = self.create_report()

        self.apply_migration()

        for invalid in ("abc", "A" * 501):

            with self.subTest(value=invalid):

                with self.assertRaises(
                    sqlite3.IntegrityError
                ):

                    self.execute_sql("""
                        UPDATE flood_reports
                        SET hidden_reason = ?
                        WHERE id = ?
                    """, (
                        invalid,
                        report_id,
                    ))

    def test_14_invalid_video_visibility(self):

        video_id = self.create_video()

        self.apply_migration()

        with self.assertRaises(
            sqlite3.IntegrityError
        ):

            self.execute_sql("""
                UPDATE flood_videos
                SET is_active = 2
                WHERE id = ?
            """, (video_id,))

    def test_15_invalid_moderation_revision(self):

        report_id = self.create_report()

        verification_id = self.create_verification(
            report_id
        )

        self.apply_migration()

        with self.assertRaises(
            sqlite3.IntegrityError
        ):

            self.execute_sql("""
                UPDATE report_verifications
                SET report_revision = 0
                WHERE id = ?
            """, (verification_id,))

    def test_16_administrator_foreign_keys(self):

        report_id = self.create_report()

        video_id = self.create_video()

        self.apply_migration()

        cases = (
            (
                "flood_reports",
                "hidden_by",
                report_id,
            ),
            (
                "flood_videos",
                "created_by",
                video_id,
            ),
            (
                "flood_videos",
                "updated_by",
                video_id,
            ),
        )

        for table, field, record_id in cases:

            with self.subTest(field=field):

                with self.assertRaises(
                    sqlite3.IntegrityError
                ):

                    self.execute_sql(
                        f"UPDATE {table} "
                        f"SET {field} = ? "
                        "WHERE id = ?",
                        (
                            999999,
                            record_id,
                        ),
                    )


    # ==============================================
    # 06. MIGRATION COMPATIBILITY
    # 5 TESTS
    # ==============================================

    def test_17_idempotent_migration(self):

        self.assertTrue(
            self.apply_migration()
        )

        counts = self.snapshot_counts()

        self.assertFalse(
            self.apply_migration()
        )

        self.assertEqual(
            self.snapshot_counts(),
            counts,
        )

    def test_18_backend_restart_compatibility(self):

        self.apply_migration()

        for index in range(3):

            with self.subTest(restart=index):

                with redirect_stdout(io.StringIO()):

                    self.assertFalse(
                        v2.run_all_migrations()
                    )

                self.assertFalse(
                    self.apply_migration()
                )

        with database.database_session() as conn:

            self.assertEqual(
                v3.get_migration_history(conn),
                self.EXPECTED_HISTORY,
            )

    def test_19_missing_v2_dependency_rejected(self):

        history = {
            1: self.EXPECTED_HISTORY[1],
            3: self.EXPECTED_HISTORY[3],
        }

        with patch.object(
            v2,
            "get_migration_history",
            return_value=history,
        ):

            with self.assertRaises(RuntimeError):

                v2.validate_migration_history(None)

    def test_20_invalid_v3_name_rejected(self):

        history = {
            **self.EXPECTED_HISTORY,
            3: "invalid_migration_name",
        }

        with patch.object(
            v2,
            "get_migration_history",
            return_value=history,
        ):

            with self.assertRaises(RuntimeError):

                v2.validate_migration_history(None)

    def test_21_future_migration_rejected(self):

        history = {
            **self.EXPECTED_HISTORY,
            4: "unsupported_future_migration",
        }

        with patch.object(
            v2,
            "get_migration_history",
            return_value=history,
        ):

            with self.assertRaises(RuntimeError):

                v2.validate_migration_history(None)


    # ==============================================
    # 07. TRANSACTION AND DATABASE SECURITY
    # 4 TESTS
    # ==============================================

    def test_22_second_super_admin_rejected(self):

        self.create_admin()

        self.apply_migration()

        with self.assertRaises(
            sqlite3.IntegrityError
        ):

            self.execute_sql("""
                INSERT INTO users(
                    full_name,
                    email,
                    role,
                    email_verified,
                    is_active
                )
                VALUES(
                    'Second Administrator',
                    'second@example.com',
                    'super_admin',
                    1,
                    1
                )
            """)

        with database.database_session() as conn:

            total = conn.execute("""
                SELECT COUNT(*)
                FROM users
                WHERE role = 'super_admin'
            """).fetchone()[0]

        self.assertEqual(total, 1)

    def test_23_transaction_rollback(self):

        report_id = self.create_report()

        before = self.get_row(
            "flood_reports",
            report_id,
        )

        counts = self.snapshot_counts()

        with patch.object(
            v3,
            "create_indexes",
            side_effect=RuntimeError(
                "Synthetic migration failure"
            ),
        ):

            with self.assertRaises(RuntimeError):

                self.apply_migration()

        self.assertEqual(
            self.get_row(
                "flood_reports",
                report_id,
            ),
            before,
        )

        self.assertEqual(
            self.snapshot_counts(),
            counts,
        )

        self.assertFalse(
            v3.inspect_migration_v3()["applied"]
        )

        self.assertTrue(
            self.apply_migration()
        )

    def test_24_missing_index_detected(self):

        self.apply_migration()

        self.execute_sql("""
            DROP INDEX idx_users_single_super_admin
        """)

        with self.assertRaises(
            v3.MigrationV3Error
        ):

            self.apply_migration()

    def test_25_database_integrity(self):

        self.create_admin()

        self.create_report()

        self.create_video()

        self.apply_migration()

        with database.database_session() as conn:

            v3.validate_database_integrity(conn)

            v3.validate_v3_structure(conn)

            self.assertEqual(
                conn.execute(
                    "PRAGMA integrity_check"
                ).fetchone()[0],
                "ok",
            )

            self.assertFalse(
                conn.execute(
                    "PRAGMA foreign_key_check"
                ).fetchall()
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)
