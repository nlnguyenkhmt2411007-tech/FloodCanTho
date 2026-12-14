"""
FloodCanTho Community
HTTP API integration and security tests.

All tests use a temporary SQLite database.
No production records are modified.
"""

import os
import tempfile
import unittest

from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import database
from backend.community_api import router


class TestCommunityAPI(unittest.TestCase):

    # ==============================================
    # TEST ENVIRONMENT
    # ==============================================

    def setUp(self):

        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        root = Path(self.temp_dir.name)

        self.db_patcher = patch.multiple(
            database,
            COMMUNITY_DIR=root,
            COMMUNITY_UPLOADS_DIR=root / "uploads",
            COMMUNITY_DB_PATH=root / "test_api.db",
        )

        self.db_patcher.start()
        self.addCleanup(self.db_patcher.stop)

        self.admin_key = "TEST_ONLY_ADMIN_KEY"

        self.env_patcher = patch.dict(
            os.environ,
            {
                "COMMUNITY_ADMIN_KEY": self.admin_key
            },
        )

        self.env_patcher.start()
        self.addCleanup(self.env_patcher.stop)

        database.initialize_database()

        app = FastAPI()
        app.include_router(router)

        self.client = TestClient(app)
        self.addCleanup(self.client.close)

        self.base = "/api/community"

        self.admin_headers = {
            "X-Admin-Key": self.admin_key
        }

        self.payload = {
            "latitude": 10.045,
            "longitude": 105.750,
            "location_name": "TEST_LOCATION",
            "severity": "medium",
            "estimated_depth_cm": 35,
            "description": "Synthetic API test",
            "observed_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

    # ==============================================
    # TEST HELPERS
    # ==============================================

    def create_report(self):

        response = self.client.post(
            f"{self.base}/reports",
            json=self.payload,
        )

        self.assertEqual(
            response.status_code,
            201,
        )

        return response.json()["id"]

    def approve_report(self, report_id):

        response = self.client.patch(
            f"{self.base}/admin/reports/{report_id}",
            headers=self.admin_headers,
            json={
                "decision": "approved",
                "note": "Test approval",
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        return response

    # ==============================================
    # TC01 - HEALTH
    # ==============================================

    def test_01_health(self):

        response = self.client.get(
            f"{self.base}/health"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ready")
        self.assertEqual(response.json()["total_reports"], 0)

    # ==============================================
    # TC02 - CREATE REPORT
    # ==============================================

    def test_02_create_report(self):

        response = self.client.post(
            f"{self.base}/reports",
            json=self.payload,
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["status"], "pending")
        self.assertGreater(response.json()["id"], 0)

    # ==============================================
    # TC03 - INVALID COORDINATES
    # ==============================================

    def test_03_invalid_coordinates(self):

        payload = {
            **self.payload,
            "latitude": 999,
        }

        response = self.client.post(
            f"{self.base}/reports",
            json=payload,
        )

        self.assertEqual(response.status_code, 422)

    # ==============================================
    # TC04 - UNAUTHORIZED STATUS
    # ==============================================

    def test_04_unauthorized_status(self):

        payload = {
            **self.payload,
            "status": "approved",
        }

        response = self.client.post(
            f"{self.base}/reports",
            json=payload,
        )

        self.assertEqual(response.status_code, 422)

    # ==============================================
    # TC05 - HIDE PENDING REPORTS
    # ==============================================

    def test_05_pending_hidden_from_list(self):

        self.create_report()

        response = self.client.get(
            f"{self.base}/reports"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total"], 0)

    # ==============================================
    # TC06 - HIDE PENDING REPORT DETAIL
    # ==============================================

    def test_06_pending_detail_hidden(self):

        report_id = self.create_report()

        response = self.client.get(
            f"{self.base}/reports/{report_id}"
        )

        self.assertEqual(response.status_code, 404)

    # ==============================================
    # TC07 - MISSING ADMIN KEY
    # ==============================================

    def test_07_admin_without_key(self):

        response = self.client.get(
            f"{self.base}/admin/reports"
        )

        self.assertEqual(response.status_code, 401)

    # ==============================================
    # TC08 - INVALID ADMIN KEY
    # ==============================================

    def test_08_admin_invalid_key(self):

        response = self.client.get(
            f"{self.base}/admin/reports",
            headers={
                "X-Admin-Key": "WRONG_TEST_KEY"
            },
        )

        self.assertEqual(response.status_code, 401)

    # ==============================================
    # TC09 - VALID ADMIN KEY
    # ==============================================

    def test_09_admin_valid_key(self):

        report_id = self.create_report()

        response = self.client.get(
            f"{self.base}/admin/reports",
            headers=self.admin_headers,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total"], 1)

        detail = self.client.get(
            f"{self.base}/admin/reports/{report_id}",
            headers=self.admin_headers,
        )

        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["status"], "pending")

    # ==============================================
    # TC10 - UNAUTHORIZED MODERATION
    # ==============================================

    def test_10_unauthorized_moderation(self):

        report_id = self.create_report()

        response = self.client.patch(
            f"{self.base}/admin/reports/{report_id}",
            json={
                "decision": "approved"
            },
        )

        self.assertEqual(response.status_code, 401)

    # ==============================================
    # TC11 - APPROVE REPORT
    # ==============================================

    def test_11_approve_report(self):

        report_id = self.create_report()

        response = self.approve_report(report_id)

        self.assertEqual(
            response.json()["status"],
            "approved",
        )

    # ==============================================
    # TC12 - PUBLIC APPROVED REPORT
    # ==============================================

    def test_12_public_approved_report(self):

        report_id = self.create_report()

        self.approve_report(report_id)

        response = self.client.get(
            f"{self.base}/reports/{report_id}"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json()["status"],
            "approved",
        )

        reports = self.client.get(
            f"{self.base}/reports"
        )

        self.assertEqual(reports.json()["total"], 1)

    # ==============================================
    # TC13 - REJECT REPORT
    # ==============================================

    def test_13_reject_report(self):

        report_id = self.create_report()

        response = self.client.patch(
            f"{self.base}/admin/reports/{report_id}",
            headers=self.admin_headers,
            json={
                "decision": "rejected",
                "note": "Test rejection",
            },
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json()["status"],
            "rejected",
        )

    # ==============================================
    # TC14 - HIDE REJECTED REPORT
    # ==============================================

    def test_14_rejected_report_hidden(self):

        report_id = self.create_report()

        self.approve_report(report_id)

        rejected = self.client.patch(
            f"{self.base}/admin/reports/{report_id}",
            headers=self.admin_headers,
            json={
                "decision": "rejected"
            },
        )

        self.assertEqual(rejected.status_code, 200)

        response = self.client.get(
            f"{self.base}/reports/{report_id}"
        )

        self.assertEqual(response.status_code, 404)

        reports = self.client.get(
            f"{self.base}/reports"
        )

        self.assertEqual(reports.json()["total"], 0)

    # ==============================================
    # TC15 - REPORT NOT FOUND
    # ==============================================

    def test_15_report_not_found(self):

        response = self.client.get(
            f"{self.base}/reports/999999"
        )

        self.assertEqual(response.status_code, 404)

        response = self.client.patch(
            f"{self.base}/admin/reports/999999",
            headers=self.admin_headers,
            json={
                "decision": "approved"
            },
        )

        self.assertEqual(response.status_code, 404)

    # ==============================================
    # TC16 - INVALID PAGINATION
    # ==============================================

    def test_16_invalid_pagination(self):

        for query in (
            "limit=0",
            "limit=101",
            "offset=-1",
        ):

            response = self.client.get(
                f"{self.base}/reports?{query}"
            )

            self.assertEqual(
                response.status_code,
                422,
            )

    # ==============================================
    # TC17 - HISTORICAL VIDEOS
    # ==============================================

    def test_17_historical_videos(self):

        response = self.client.get(
            f"{self.base}/videos"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(response.json()["total"], 0)
        self.assertEqual(response.json()["videos"], [])

    # ==============================================
    # TC18 - ADMIN KEY NOT CONFIGURED
    # ==============================================

    def test_18_admin_not_configured(self):

        with patch.dict(
            os.environ,
            {"COMMUNITY_ADMIN_KEY": ""},
        ):

            response = self.client.get(
                f"{self.base}/admin/reports",
                headers=self.admin_headers,
            )

            self.assertEqual(
                response.status_code,
                503,
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)
