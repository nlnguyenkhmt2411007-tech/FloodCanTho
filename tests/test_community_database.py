"""
FloodCanTho Community
SQLite database functional tests.

All test data is stored in memory.
The production database is not modified.
"""

import sqlite3
import unittest

from backend.database import SCHEMA_SQL


class TestCommunityDatabase(unittest.TestCase):

    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row

        self.connection.execute(
            "PRAGMA foreign_keys = ON"
        )

        self.connection.executescript(SCHEMA_SQL)

    def tearDown(self):
        self.connection.close()

    # ==============================================
    # Helper: create a sample flood report
    # ==============================================

    def create_report(self):
        cursor = self.connection.execute("""
            INSERT INTO flood_reports (
                latitude,
                longitude,
                location_name,
                severity,
                estimated_depth_cm,
                description,
                observed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            10.045,
            105.750,
            "TEST_LOCATION",
            "medium",
            35.0,
            "Synthetic test data",
            "2026-12-11T09:00:00Z",
        ))

        return cursor.lastrowid

    # ==============================================
    # TC01 - CREATE
    # ==============================================

    def test_01_create_report(self):
        report_id = self.create_report()
        self.assertGreater(report_id, 0)

    # ==============================================
    # TC02 - READ
    # ==============================================

    def test_02_read_report(self):
        report_id = self.create_report()

        row = self.connection.execute("""
            SELECT *
            FROM flood_reports
            WHERE id = ?
        """, (report_id,)).fetchone()

        self.assertIsNotNone(row)

        self.assertEqual(
            row["location_name"],
            "TEST_LOCATION"
        )

        self.assertEqual(
            row["estimated_depth_cm"],
            35.0
        )

    # ==============================================
    # TC03 - DEFAULT STATUS
    # ==============================================

    def test_03_default_status(self):
        report_id = self.create_report()

        row = self.connection.execute("""
            SELECT status
            FROM flood_reports
            WHERE id = ?
        """, (report_id,)).fetchone()

        self.assertEqual(row["status"], "pending")

    # ==============================================
    # TC04 - IMAGE METADATA
    # ==============================================

    def test_04_add_image(self):
        report_id = self.create_report()

        cursor = self.connection.execute("""
            INSERT INTO report_images (
                report_id,
                file_path,
                mime_type,
                file_size_bytes
            )
            VALUES (?, ?, ?, ?)
        """, (
            report_id,
            "test_image.jpg",
            "image/jpeg",
            1024,
        ))

        self.assertGreater(cursor.lastrowid, 0)

    # ==============================================
    # TC05 - UPDATE
    # ==============================================

    def test_05_update_status(self):
        report_id = self.create_report()

        self.connection.execute("""
            UPDATE flood_reports
            SET status = ?
            WHERE id = ?
        """, ("approved", report_id))

        row = self.connection.execute("""
            SELECT status
            FROM flood_reports
            WHERE id = ?
        """, (report_id,)).fetchone()

        self.assertEqual(row["status"], "approved")

    # ==============================================
    # TC06 - VERIFICATION HISTORY
    # ==============================================

    def test_06_verification(self):
        report_id = self.create_report()

        cursor = self.connection.execute("""
            INSERT INTO report_verifications (
                report_id,
                decision,
                note
            )
            VALUES (?, ?, ?)
        """, (
            report_id,
            "approved",
            "Test verification",
        ))

        self.assertGreater(cursor.lastrowid, 0)

    # ==============================================
    # TC07 - HISTORICAL VIDEO
    # ==============================================

    def test_07_create_video(self):
        cursor = self.connection.execute("""
            INSERT INTO flood_videos (
                title,
                location_name,
                source_name,
                source_url,
                description
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            "TEST_VIDEO",
            "TEST_LOCATION",
            "TEST_SOURCE",
            "https://example.com/test-video",
            "Synthetic test video metadata",
        ))

        self.assertGreater(cursor.lastrowid, 0)

    # ==============================================
    # TC08 - INVALID COORDINATES
    # ==============================================

    def test_08_invalid_coordinates(self):
        report_id = self.create_report()

        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute("""
                UPDATE flood_reports
                SET latitude = ?
                WHERE id = ?
            """, (999, report_id))

    # ==============================================
    # TC09 - INVALID STATUS
    # ==============================================

    def test_09_invalid_status(self):
        report_id = self.create_report()

        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute("""
                UPDATE flood_reports
                SET status = ?
                WHERE id = ?
            """, ("invalid_status", report_id))

    # ==============================================
    # TC10 - FOREIGN KEY
    # ==============================================

    def test_10_foreign_key(self):

        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute("""
                INSERT INTO report_images (
                    report_id,
                    file_path,
                    mime_type,
                    file_size_bytes
                )
                VALUES (?, ?, ?, ?)
            """, (
                999999,
                "invalid_image.jpg",
                "image/jpeg",
                1024,
            ))

    # ==============================================
    # TC11 - CASCADE DELETE
    # ==============================================

    def test_11_cascade_delete(self):
        report_id = self.create_report()

        self.connection.execute("""
            INSERT INTO report_images (
                report_id,
                file_path,
                mime_type,
                file_size_bytes
            )
            VALUES (?, ?, ?, ?)
        """, (
            report_id,
            "cascade_test.jpg",
            "image/jpeg",
            1024,
        ))

        self.connection.execute("""
            INSERT INTO report_verifications (
                report_id,
                decision,
                note
            )
            VALUES (?, ?, ?)
        """, (
            report_id,
            "approved",
            "Cascade test",
        ))

        self.connection.execute("""
            DELETE FROM flood_reports
            WHERE id = ?
        """, (report_id,))

        for table in (
            "report_images",
            "report_verifications",
        ):
            count = self.connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            self.assertEqual(count, 0)

    # ==============================================
    # TC12 - DATABASE INTEGRITY
    # ==============================================

    def test_12_integrity(self):
        self.create_report()

        result = self.connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        foreign_key_errors = self.connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        self.assertEqual(result, "ok")
        self.assertEqual(len(foreign_key_errors), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
