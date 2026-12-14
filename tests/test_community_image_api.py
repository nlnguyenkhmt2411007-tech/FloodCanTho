"""
FloodCanTho Community
Image upload API integration and security tests.

All tests use temporary SQLite and image storage.
"""

import io
import os
import json
import sqlite3
import tempfile
import unittest

from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch

from PIL import Image

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import database
from backend import community_images
from backend.community_api import router


class TestCommunityImageAPI(unittest.TestCase):

    # ==============================================
    # 01. TEST ENVIRONMENT
    # ==============================================

    def setUp(self):

        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.root = Path(self.temp_dir.name)

        self.upload_dir = self.root / "uploads"

        self.db_patcher = patch.multiple(
            database,
            COMMUNITY_DIR=self.root,
            COMMUNITY_UPLOADS_DIR=self.upload_dir,
            COMMUNITY_DB_PATH=self.root / "test_images.db",
        )

        self.db_patcher.start()
        self.addCleanup(self.db_patcher.stop)

        self.image_patcher = patch.object(
            community_images,
            "COMMUNITY_UPLOADS_DIR",
            self.upload_dir,
        )

        self.image_patcher.start()
        self.addCleanup(self.image_patcher.stop)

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
            "description": "Synthetic image API test",
            "observed_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

    # ==============================================
    # 02. TEST HELPERS
    # ==============================================

    def make_image(self):

        image = Image.new(
            "RGB",
            (640, 480),
            (30, 100, 150),
        )

        output = io.BytesIO()

        image.save(
            output,
            format="JPEG",
        )

        return output.getvalue()

    def submit_images(
        self,
        contents=None,
        payload=None,
        raw_json=None,
    ):

        if contents is None:
            contents = [self.make_image()]

        if payload is None:
            payload = self.payload

        if raw_json is None:
            raw_json = json.dumps(payload)

        files = [
            (
                "images",
                (
                    f"test_{index}.jpg",
                    content,
                    "image/jpeg",
                ),
            )
            for index, content in enumerate(contents)
        ]

        return self.client.post(
            f"{self.base}/reports/with-images",
            data={
                "report_json": raw_json,
            },
            files=files,
        )

    def create_sample(self):

        response = self.submit_images()

        self.assertEqual(
            response.status_code,
            201,
            response.text,
        )

        report_id = response.json()["id"]

        detail = self.client.get(
            f"{self.base}/admin/reports/{report_id}",
            headers=self.admin_headers,
        )

        self.assertEqual(detail.status_code, 200)

        image_id = detail.json()["images"][0]["id"]

        return report_id, image_id

    def moderate_report(
        self,
        report_id,
        decision="approved",
    ):

        response = self.client.patch(
            f"{self.base}/admin/reports/{report_id}",
            headers=self.admin_headers,
            json={
                "decision": decision,
                "note": "Synthetic moderation test",
            },
        )

        self.assertEqual(response.status_code, 200)

    def count_rows(self, table):

        allowed_tables = {
            "flood_reports",
            "report_images",
        }

        if table not in allowed_tables:
            raise ValueError("Invalid test table")

        with database.database_session() as conn:

            return conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

    def count_files(self):

        return len([
            path
            for path in self.upload_dir.rglob("*")
            if path.is_file()
        ])

    # ==============================================
    # TC01 - UPLOAD ONE IMAGE
    # ==============================================

    def test_01_upload_one_image(self):

        response = self.submit_images()

        self.assertEqual(
            response.status_code,
            201,
            response.text,
        )

        self.assertEqual(
            response.json()["status"],
            "pending",
        )

        self.assertEqual(
            self.count_rows("flood_reports"),
            1,
        )

        self.assertEqual(
            self.count_rows("report_images"),
            1,
        )

        self.assertEqual(self.count_files(), 1)

    # ==============================================
    # TC02 - UPLOAD THREE IMAGES
    # ==============================================

    def test_02_upload_three_images(self):

        content = self.make_image()

        response = self.submit_images(
            contents=[content] * 3
        )

        self.assertEqual(response.status_code, 201)

        self.assertEqual(
            self.count_rows("report_images"),
            3,
        )

        self.assertEqual(self.count_files(), 3)

    # ==============================================
    # TC03 - TOO MANY IMAGES
    # ==============================================

    def test_03_too_many_images(self):

        response = self.submit_images(
            contents=[self.make_image()] * 4
        )

        self.assertEqual(response.status_code, 422)

        self.assertEqual(
            self.count_rows("flood_reports"),
            0,
        )

        self.assertEqual(self.count_files(), 0)

    # ==============================================
    # TC04 - FAKE IMAGE
    # ==============================================

    def test_04_fake_image(self):

        response = self.submit_images(
            contents=[b"Not an actual image"]
        )

        self.assertEqual(response.status_code, 422)

        self.assertEqual(
            self.count_rows("flood_reports"),
            0,
        )

    # ==============================================
    # TC05 - OVERSIZED IMAGE
    # ==============================================

    def test_05_oversized_image(self):

        content = b"x" * (
            community_images.MAX_IMAGE_SIZE_BYTES + 1
        )

        response = self.submit_images(
            contents=[content]
        )

        self.assertEqual(response.status_code, 413)

        self.assertEqual(self.count_files(), 0)

    # ==============================================
    # TC06 - INVALID REPORT JSON
    # ==============================================

    def test_06_invalid_json(self):

        response = self.submit_images(
            raw_json="{invalid_json"
        )

        self.assertEqual(response.status_code, 422)

        self.assertEqual(self.count_files(), 0)

    # ==============================================
    # TC07 - UNAUTHORIZED STATUS
    # ==============================================

    def test_07_unauthorized_status(self):

        response = self.submit_images(
            payload={
                **self.payload,
                "status": "approved",
            }
        )

        self.assertEqual(response.status_code, 422)

        self.assertEqual(
            self.count_rows("flood_reports"),
            0,
        )

    # ==============================================
    # TC08 - PUBLIC PENDING IMAGE
    # ==============================================

    def test_08_pending_image_hidden(self):

        _, image_id = self.create_sample()

        response = self.client.get(
            f"{self.base}/images/{image_id}"
        )

        self.assertEqual(response.status_code, 404)

    # ==============================================
    # TC09 - ADMIN WITHOUT KEY
    # ==============================================

    def test_09_admin_image_without_key(self):

        _, image_id = self.create_sample()

        response = self.client.get(
            f"{self.base}/admin/images/{image_id}"
        )

        self.assertEqual(response.status_code, 401)

    # ==============================================
    # TC10 - AUTHORIZED ADMIN IMAGE
    # ==============================================

    def test_10_admin_image_access(self):

        _, image_id = self.create_sample()

        response = self.client.get(
            f"{self.base}/admin/images/{image_id}",
            headers=self.admin_headers,
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.headers["content-type"],
            "image/jpeg",
        )

        with Image.open(
            io.BytesIO(response.content)
        ) as image:

            self.assertEqual(image.format, "JPEG")

    # ==============================================
    # TC11 - PUBLIC APPROVED IMAGE
    # ==============================================

    def test_11_approved_image_public(self):

        report_id, image_id = self.create_sample()

        self.moderate_report(
            report_id,
            "approved",
        )

        response = self.client.get(
            f"{self.base}/images/{image_id}"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.headers["content-type"],
            "image/jpeg",
        )

        self.assertEqual(
            response.headers["x-content-type-options"],
            "nosniff",
        )

        self.assertIn(
            "no-store",
            response.headers["cache-control"],
        )

    # ==============================================
    # TC12 - REJECTED IMAGE
    # ==============================================

    def test_12_rejected_image_hidden(self):

        report_id, image_id = self.create_sample()

        self.moderate_report(
            report_id,
            "approved",
        )

        self.moderate_report(
            report_id,
            "rejected",
        )

        response = self.client.get(
            f"{self.base}/images/{image_id}"
        )

        self.assertEqual(response.status_code, 404)

    # ==============================================
    # TC13 - CLEANUP AFTER INVALID IMAGE
    # ==============================================

    def test_13_cleanup_invalid_image(self):

        response = self.submit_images(
            contents=[
                self.make_image(),
                b"Invalid image content",
            ]
        )

        self.assertEqual(response.status_code, 422)

        self.assertEqual(
            self.count_rows("flood_reports"),
            0,
        )

        self.assertEqual(
            self.count_rows("report_images"),
            0,
        )

        self.assertEqual(self.count_files(), 0)

    # ==============================================
    # TC14 - DATABASE ROLLBACK
    # ==============================================

    def test_14_database_rollback(self):

        # Force an SQLite error when inserting image
        # metadata, after the report insert.

        with database.database_session() as conn:

            conn.executescript("""
                CREATE TRIGGER test_image_insert_failure
                BEFORE INSERT ON report_images
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        'Forced test failure'
                    );
                END;
            """)

        try:

            with self.assertRaises(
                sqlite3.IntegrityError
            ):

                self.submit_images()

        finally:

            with database.database_session() as conn:

                conn.execute("""
                    DROP TRIGGER IF EXISTS
                    test_image_insert_failure
                """)

        self.assertEqual(
            self.count_rows("flood_reports"),
            0,
        )

        self.assertEqual(
            self.count_rows("report_images"),
            0,
        )

        self.assertEqual(self.count_files(), 0)

    # ==============================================
    # TC15 - IMAGE NOT FOUND
    # ==============================================

    def test_15_image_not_found(self):

        response = self.client.get(
            f"{self.base}/images/999999"
        )

        self.assertEqual(response.status_code, 404)

        admin_response = self.client.get(
            f"{self.base}/admin/images/999999",
            headers=self.admin_headers,
        )

        self.assertEqual(
            admin_response.status_code,
            404,
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
