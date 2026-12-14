"""
FloodCanTho Community
Business logic unit testing.

Tests use an isolated temporary SQLite database.
The production database is not modified.
"""

import tempfile
import unittest

from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch

from backend import database
from backend import community_service as service

from backend.community_schemas import (
    FloodReportCreate,
    ReportVerificationRequest,
)


class TestCommunityService(unittest.TestCase):

    # ==============================================
    # TEST ENVIRONMENT
    # ==============================================

    def setUp(self):

        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        root = Path(self.temp_dir.name)

        self.db_path = root / "test_community.db"

        self.patcher = patch.multiple(
            database,
            COMMUNITY_DIR=root,
            COMMUNITY_UPLOADS_DIR=root / "uploads",
            COMMUNITY_DB_PATH=self.db_path,
        )

        self.patcher.start()
        self.addCleanup(self.patcher.stop)

        database.initialize_database()

    # ==============================================
    # TEST DATA HELPER
    # ==============================================

    def create_sample(self):

        data = FloodReportCreate(
            latitude=10.045,
            longitude=105.750,
            location_name="TEST_LOCATION",
            severity="medium",
            estimated_depth_cm=35,
            description="Synthetic service test",
            observed_at=datetime.now(timezone.utc),
        )

        return service.create_report(data)

    def approve_sample(self, report_id):

        return service.verify_report(
            report_id,
            ReportVerificationRequest(
                decision="approved",
                note="Test approval",
            ),
        )

    # ==============================================
    # TC01 - HEALTH CHECK
    # ==============================================

    def test_01_health(self):

        result = service.get_community_health()

        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["total_reports"], 0)
        self.assertEqual(result["approved_reports"], 0)
        self.assertEqual(result["historical_videos"], 0)
        self.assertFalse(result["is_realtime_forecast"])

    # ==============================================
    # TC02 - CREATE REPORT
    # ==============================================

    def test_02_create_report(self):

        result = self.create_sample()

        self.assertGreater(result["id"], 0)

        health = service.get_community_health()

        self.assertEqual(health["total_reports"], 1)

    # ==============================================
    # TC03 - DEFAULT STATUS
    # ==============================================

    def test_03_default_pending(self):

        result = self.create_sample()

        self.assertEqual(result["status"], "pending")

    # ==============================================
    # TC04 - HIDE PENDING REPORT
    # ==============================================

    def test_04_pending_hidden(self):

        report = self.create_sample()

        result = service.get_report_by_id(
            report["id"]
        )

        self.assertIsNone(result)

        reports = service.list_reports()

        self.assertEqual(reports["total"], 0)

    # ==============================================
    # TC05 - ADMIN REPORT ACCESS
    # ==============================================

    def test_05_admin_access(self):

        report = self.create_sample()

        result = service.get_report_by_id(
            report["id"],
            approved_only=False,
        )

        self.assertIsNotNone(result)

        self.assertEqual(
            result["status"],
            "pending",
        )

    # ==============================================
    # TC06 - APPROVE REPORT
    # ==============================================

    def test_06_approve_report(self):

        report = self.create_sample()

        result = self.approve_sample(
            report["id"]
        )

        self.assertEqual(
            result["status"],
            "approved",
        )

    # ==============================================
    # TC07 - PUBLIC APPROVED REPORT
    # ==============================================

    def test_07_public_approved_report(self):

        report = self.create_sample()

        self.approve_sample(report["id"])

        result = service.get_report_by_id(
            report["id"]
        )

        self.assertIsNotNone(result)

        self.assertEqual(
            result["status"],
            "approved",
        )

        self.assertEqual(
            service.list_reports()["total"],
            1,
        )

    # ==============================================
    # TC08 - VERIFICATION HISTORY
    # ==============================================

    def test_08_verification_history(self):

        report = self.create_sample()

        self.approve_sample(report["id"])

        with database.database_session() as conn:

            row = conn.execute("""
                SELECT *
                FROM report_verifications
                WHERE report_id = ?
            """, (report["id"],)).fetchone()

            self.assertIsNotNone(row)

            self.assertEqual(
                row["decision"],
                "approved",
            )

    # ==============================================
    # TC09 - REJECT REPORT
    # ==============================================

    def test_09_reject_report(self):

        report = self.create_sample()

        self.approve_sample(report["id"])

        result = service.verify_report(
            report["id"],
            ReportVerificationRequest(
                decision="rejected",
                note="Test rejection",
            ),
        )

        self.assertEqual(
            result["status"],
            "rejected",
        )

        self.assertIsNone(
            service.get_report_by_id(
                report["id"]
            )
        )

    # ==============================================
    # TC10 - REPORT NOT FOUND
    # ==============================================

    def test_10_report_not_found(self):

        result = service.get_report_by_id(
            999999
        )

        self.assertIsNone(result)

        result = service.verify_report(
            999999,
            ReportVerificationRequest(
                decision="approved"
            ),
        )

        self.assertIsNone(result)

    # ==============================================
    # TC11 - PAGINATION
    # ==============================================

    def test_11_pagination(self):

        for _ in range(5):

            report = self.create_sample()

            self.approve_sample(
                report["id"]
            )

        page_one = service.list_reports(
            limit=2,
            offset=0,
        )

        page_two = service.list_reports(
            limit=2,
            offset=2,
        )

        self.assertEqual(
            page_one["total"],
            5,
        )

        self.assertEqual(
            len(page_one["reports"]),
            2,
        )

        self.assertEqual(
            len(page_two["reports"]),
            2,
        )

        ids_one = {
            row["id"]
            for row in page_one["reports"]
        }

        ids_two = {
            row["id"]
            for row in page_two["reports"]
        }

        self.assertTrue(
            ids_one.isdisjoint(ids_two)
        )

    # ==============================================
    # TC12 - INVALID PAGINATION
    # ==============================================

    def test_12_invalid_pagination(self):

        with self.assertRaises(ValueError):

            service.list_reports(limit=0)

        with self.assertRaises(ValueError):

            service.list_reports(limit=101)

        with self.assertRaises(ValueError):

            service.list_reports(offset=-1)

        with self.assertRaises(ValueError):

            service.list_reports(status="invalid")

    # ==============================================
    # TC13 - DUPLICATE VERIFICATION
    # ==============================================

    def test_13_duplicate_verification(self):

        report = self.create_sample()

        self.approve_sample(report["id"])

        self.approve_sample(report["id"])

        with database.database_session() as conn:

            count = conn.execute("""
                SELECT COUNT(*)
                FROM report_verifications
                WHERE report_id = ?
            """, (report["id"],)).fetchone()[0]

        self.assertEqual(count, 1)

    # ==============================================
    # TC14 - IMAGE METADATA
    # ==============================================

    def test_14_image_metadata(self):

        report = self.create_sample()

        with database.database_session() as conn:

            conn.execute("""
                INSERT INTO report_images (
                    report_id,
                    file_path,
                    mime_type,
                    file_size_bytes
                )
                VALUES (?, ?, ?, ?)
            """, (
                report["id"],
                "test_image.jpg",
                "image/jpeg",
                1024,
            ))

        self.approve_sample(report["id"])

        result = service.get_report_by_id(
            report["id"]
        )

        self.assertEqual(
            len(result["images"]),
            1,
        )

        image = result["images"][0]

        self.assertEqual(
            image["mime_type"],
            "image/jpeg",
        )

        self.assertTrue(
            image["image_url"].startswith(
                "/api/community/images/"
            )
        )

        self.assertNotIn(
            "file_path",
            image,
        )

    # ==============================================
    # TC15 - HISTORICAL VIDEO LIST
    # ==============================================

    def test_15_historical_videos(self):

        with database.database_session() as conn:

            conn.execute("""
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
                "Synthetic video metadata",
            ))

        result = service.list_historical_videos()

        self.assertEqual(result["total"], 1)

        self.assertEqual(
            result["videos"][0]["title"],
            "TEST_VIDEO",
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
