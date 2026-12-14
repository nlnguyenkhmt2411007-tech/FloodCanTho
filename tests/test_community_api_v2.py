"""
FloodCanTho Community API V2 integration tests.

Uses an isolated SQLite V3 database, actual session
authentication, middleware, service modules and image storage.

Email delivery is mocked.
"""

import io
import json
import secrets
import tempfile
import unittest

from pathlib import Path
from datetime import datetime, timezone, timedelta
from contextlib import redirect_stdout, ExitStack
from unittest.mock import patch

from PIL import Image

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import database
from backend import community_api_v2 as api
from backend import community_rate_limit as rate
from backend import community_images as images
from backend import email_service

from backend.community_middleware import (
    CommunitySecurityMiddleware,
    MAX_JSON_BODY_BYTES,
)

from backend.database_migrations_v2 import (
    run_all_migrations,
)

from backend.database_migrations_v3 import (
    run_migration_v3,
)

from backend.auth_config import (
    load_auth_api_settings,
)

from backend.auth_security import (
    hash_token,
    utc_now_string,
)

from backend.auth_rate_limit import (
    SlidingWindowRateLimiter,
)


class TestCommunityAPIV2(unittest.TestCase):

    PREFIX = "/api/community"

    # ==============================================
    # 01. ISOLATED TEST ENVIRONMENT
    # ==============================================

    def setUp(self):

        self.stack = ExitStack()

        self.addCleanup(self.stack.close)

        directory = self.stack.enter_context(
            tempfile.TemporaryDirectory()
        )

        self.root = Path(directory)

        self.uploads = self.root / "uploads"

        self.stack.enter_context(
            patch.multiple(
                database,
                COMMUNITY_DIR=self.root,
                COMMUNITY_DB_PATH=self.root / "test.db",
                COMMUNITY_UPLOADS_DIR=self.uploads,
            )
        )

        self.stack.enter_context(
            patch.object(
                images,
                "COMMUNITY_UPLOADS_DIR",
                self.uploads,
            )
        )

        self.clock = [1000.0]

        limiter = SlidingWindowRateLimiter(
            clock=lambda: self.clock[0]
        )

        self.stack.enter_context(
            patch.object(
                api,
                "auth_rate_limiter",
                limiter,
            )
        )

        self.stack.enter_context(
            patch.object(
                rate,
                "auth_rate_limiter",
                limiter,
            )
        )

        self.approved_email = self.stack.enter_context(
            patch.object(
                email_service,
                "send_report_approved_email",
            )
        )

        self.rejected_email = self.stack.enter_context(
            patch.object(
                email_service,
                "send_report_rejected_email",
            )
        )

        with redirect_stdout(io.StringIO()):

            run_all_migrations()

            run_migration_v3()

        self.settings = load_auth_api_settings()

        self.origin = self.settings.frontend_origin

        self.cookie_name = (
            self.settings.session_cookie_name
        )

        self.app = FastAPI()

        self.app.include_router(api.router)

        self.app.add_middleware(
            CommunitySecurityMiddleware
        )

        self.client = self.stack.enter_context(
            TestClient(
                self.app,
                base_url="https://testserver",
            )
        )

        self.accounts = {}

        self.create_account("member_a", "member")
        self.create_account("member_b", "member")
        self.create_account("moderator", "moderator")
        self.create_account("admin", "super_admin")

        self.payload = {
            "latitude": 10.045,
            "longitude": 105.751,
            "location_name": "Synthetic Flood Location",
            "severity": "high",
            "estimated_depth_cm": 35,
            "description": "Synthetic integration test",
            "observed_at": utc_now_string(),
        }

        self.video_payload = {
            "title": "Synthetic Historical Video",
            "location_name": "Can Tho Test Location",
            "source_name": "Test News Source",
            "source_url": "https://example.com/flood",
            "embed_url": (
                "https://www.youtube.com/embed/"
                "abcdefghijk"
            ),
        }

    # ==============================================
    # 02. TEST HELPERS
    # ==============================================

    def create_account(self, name, role):

        token = secrets.token_urlsafe(48)

        expiration = (
            datetime.now(timezone.utc)
            + timedelta(hours=1)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

        with database.database_session() as conn:

            user_id = conn.execute("""
                INSERT INTO users(
                    full_name,
                    email,
                    role,
                    email_verified,
                    is_active
                )
                VALUES (?, ?, ?, 1, 1)
            """, (
                "Test " + name,
                name + "@example.com",
                role,
            )).lastrowid

            conn.execute("""
                INSERT INTO user_sessions(
                    user_id,
                    token_hash,
                    created_at,
                    expires_at,
                    last_seen_at
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                user_id,
                hash_token(token),
                utc_now_string(),
                expiration,
                utc_now_string(),
            ))

        self.accounts[name] = {
            "id": user_id,
            "token": token,
        }

    def request(
        self,
        method,
        path,
        actor=None,
        trusted=True,
        headers=None,
        **kwargs,
    ):

        request_headers = dict(headers or {})

        if method.upper() in {
            "POST", "PATCH", "PUT", "DELETE"
        }:

            if trusted:

                request_headers["Origin"] = self.origin

        if actor is not None:

            token = self.accounts[actor]["token"]

            request_headers["Cookie"] = (
                f"{self.cookie_name}={token}"
            )

        return self.client.request(
            method,
            self.PREFIX + path,
            headers=request_headers,
            **kwargs,
        )

    def assert_status(self, response, expected):

        self.assertEqual(
            response.status_code,
            expected,
            response.text[:500],
        )

        self.assertEqual(
            response.headers.get("cache-control"),
            "no-store, private",
        )

    def create_report(self, actor="member_a"):

        response = self.request(
            "POST",
            "/reports",
            actor,
            json=self.payload,
        )

        self.assert_status(response, 201)

        return response.json()["id"]

    def approve_report(
        self,
        report_id,
        actor="moderator",
        revision=1,
    ):

        response = self.request(
            "PATCH",
            f"/admin/reports/{report_id}",
            actor,
            json={
                "expected_revision": revision,
                "decision": "approved",
            },
        )

        self.assert_status(response, 200)

        return response.json()

    def set_visibility(
        self,
        report_id,
        hidden,
        revision=1,
        actor="moderator",
    ):

        return self.request(
            "PATCH",
            f"/admin/reports/{report_id}/visibility",
            actor,
            json={
                "expected_revision": revision,
                "is_hidden": hidden,
                "reason": "Integration test moderation",
            },
        )

    def create_video(self):

        response = self.request(
            "POST",
            "/admin/videos",
            "moderator",
            json=self.video_payload,
        )

        self.assert_status(response, 201)

        return response.json()["video"]["id"]

    def make_image(self):

        buffer = io.BytesIO()

        with Image.new(
            "RGB",
            (100, 100),
            "blue",
        ) as image:

            image.save(
                buffer,
                format="JPEG",
            )

        return buffer.getvalue()

    def upload_report(self, actor="member_a"):

        response = self.request(
            "POST",
            "/reports/with-images",
            actor,
            data={
                "report_json": json.dumps(
                    self.payload
                ),
            },
            files=[
                (
                    "images",
                    (
                        "test.jpg",
                        self.make_image(),
                        "image/jpeg",
                    ),
                )
            ],
        )

        self.assert_status(response, 201)

        report_id = response.json()["id"]

        detail = self.request(
            "GET",
            f"/me/reports/{report_id}",
            actor,
        )

        self.assert_status(detail, 200)

        image_id = detail.json()["images"][0]["id"]

        return report_id, image_id

    # ==============================================
    # 03. PUBLIC AND AUTHENTICATION TESTS
    # ==============================================

    def test_01_public_health(self):

        response = self.request(
            "GET",
            "/health",
        )

        self.assert_status(response, 200)

        self.assertFalse(
            response.json()["is_realtime_forecast"]
        )

    def test_02_anonymous_submission_rejected(self):

        response = self.request(
            "POST",
            "/reports",
            json=self.payload,
        )

        self.assert_status(response, 401)

    def test_03_anonymous_private_access(self):

        response = self.request(
            "GET",
            "/me/reports",
        )

        self.assert_status(response, 401)

    def test_04_legacy_admin_key_rejected(self):

        response = self.request(
            "GET",
            "/admin/reports",
            headers={
                "X-Admin-Key": "synthetic-key",
            },
        )

        self.assert_status(response, 401)

    def test_05_member_cannot_access_admin(self):

        response = self.request(
            "GET",
            "/admin/reports",
            "member_a",
        )

        self.assert_status(response, 403)

    def test_06_revoked_session(self):

        with database.database_session() as conn:

            conn.execute("""
                UPDATE user_sessions
                SET revoked_at = ?
                WHERE user_id = ?
            """, (
                utc_now_string(),
                self.accounts["member_a"]["id"],
            ))

        response = self.request(
            "GET",
            "/me/reports",
            "member_a",
        )

        self.assert_status(response, 401)

    def test_07_locked_account(self):

        with database.database_session() as conn:

            conn.execute("""
                UPDATE users
                SET is_active = 0
                WHERE id = ?
            """, (
                self.accounts["member_a"]["id"],
            ))

        response = self.request(
            "GET",
            "/me/reports",
            "member_a",
        )

        self.assert_status(response, 401)

    # ==============================================
    # 04. REPORT OWNERSHIP
    # ==============================================

    def test_08_report_owner_assigned(self):

        report_id = self.create_report()

        with database.database_session() as conn:

            row = conn.execute("""
                SELECT user_id, status, revision
                FROM flood_reports
                WHERE id = ?
            """, (report_id,)).fetchone()

            self.assertEqual(
                row["user_id"],
                self.accounts["member_a"]["id"],
            )

            self.assertEqual(row["status"], "pending")

            self.assertEqual(row["revision"], 1)

    def test_09_owner_list_isolation(self):

        self.create_report("member_a")

        self.create_report("member_b")

        response = self.request(
            "GET",
            "/me/reports",
            "member_a",
        )

        self.assert_status(response, 200)

        self.assertEqual(
            response.json()["total"],
            1,
        )

    def test_10_cross_account_detail(self):

        report_id = self.create_report()

        response = self.request(
            "GET",
            f"/me/reports/{report_id}",
            "member_b",
        )

        self.assert_status(response, 404)

    def test_11_cross_account_update(self):

        report_id = self.create_report()

        response = self.request(
            "PATCH",
            f"/me/reports/{report_id}",
            "member_b",
            json={
                **self.payload,
                "expected_revision": 1,
            },
        )

        self.assert_status(response, 404)

    def test_12_pending_report_not_public(self):

        report_id = self.create_report()

        response = self.request(
            "GET",
            f"/reports/{report_id}",
        )

        self.assert_status(response, 404)

    def test_13_owner_update_revision(self):

        report_id = self.create_report()

        response = self.request(
            "PATCH",
            f"/me/reports/{report_id}",
            "member_a",
            json={
                **self.payload,
                "estimated_depth_cm": 45,
                "expected_revision": 1,
            },
        )

        self.assert_status(response, 200)

        self.assertEqual(
            response.json()["revision"],
            2,
        )

        self.assertEqual(
            response.json()["status"],
            "pending",
        )

    def test_14_stale_revision_rejected(self):

        report_id = self.create_report()

        response = self.request(
            "PATCH",
            f"/me/reports/{report_id}",
            "member_a",
            json={
                **self.payload,
                "expected_revision": 99,
            },
        )

        self.assert_status(response, 409)

    def test_15_owner_injection_rejected(self):

        response = self.request(
            "POST",
            "/reports",
            "member_a",
            json={
                **self.payload,
                "user_id": self.accounts["member_b"]["id"],
                "status": "approved",
            },
        )

        self.assert_status(response, 422)

    # ==============================================
    # 05. REPORT MODERATION
    # ==============================================

    def test_16_approved_report_public(self):

        report_id = self.create_report()

        self.approve_report(report_id)

        response = self.request(
            "GET",
            f"/reports/{report_id}",
        )

        self.assert_status(response, 200)

        self.assertEqual(
            response.json()["status"],
            "approved",
        )

        self.approved_email.assert_called_once()

        self.assertNotIn(
            "user_id",
            response.json(),
        )

    def test_17_rejected_report_hidden(self):

        report_id = self.create_report()

        response = self.request(
            "PATCH",
            f"/admin/reports/{report_id}",
            "moderator",
            json={
                "expected_revision": 1,
                "decision": "rejected",
                "note": "Insufficient report evidence",
            },
        )

        self.assert_status(response, 200)

        self.rejected_email.assert_called_once()

        response = self.request(
            "GET",
            f"/reports/{report_id}",
        )

        self.assert_status(response, 404)

    def test_18_rejection_reason_required(self):

        report_id = self.create_report()

        response = self.request(
            "PATCH",
            f"/admin/reports/{report_id}",
            "moderator",
            json={
                "expected_revision": 1,
                "decision": "rejected",
            },
        )

        self.assert_status(response, 422)

    def test_19_self_moderation_rejected(self):

        report_id = self.create_report(
            "moderator"
        )

        response = self.request(
            "PATCH",
            f"/admin/reports/{report_id}",
            "moderator",
            json={
                "expected_revision": 1,
                "decision": "approved",
            },
        )

        self.assert_status(response, 403)

    def test_20_hide_and_restore_report(self):

        report_id = self.create_report()

        self.approve_report(report_id)

        response = self.set_visibility(
            report_id, True
        )

        self.assert_status(response, 200)

        self.assert_status(
            self.request(
                "GET",
                f"/reports/{report_id}",
            ),
            404,
        )

        response = self.set_visibility(
            report_id, False
        )

        self.assert_status(response, 200)

        self.assert_status(
            self.request(
                "GET",
                f"/reports/{report_id}",
            ),
            200,
        )

    def test_21_approved_edit_requires_review(self):

        report_id = self.create_report()

        self.approve_report(report_id)

        response = self.request(
            "PATCH",
            f"/me/reports/{report_id}",
            "member_a",
            json={
                **self.payload,
                "estimated_depth_cm": 45,
                "expected_revision": 1,
            },
        )

        self.assert_status(response, 200)

        self.assertEqual(
            response.json()["status"],
            "pending",
        )

        self.assert_status(
            self.request(
                "GET",
                f"/reports/{report_id}",
            ),
            404,
        )

    def test_22_admin_filtering(self):

        self.create_report()

        response = self.request(
            "GET",
            "/admin/reports",
            "admin",
            params={
                "status": "pending",
                "severity": "high",
                "limit": 10,
            },
        )

        self.assert_status(response, 200)

        self.assertEqual(
            response.json()["total"],
            1,
        )

    # ==============================================
    # 06. IMAGE UPLOAD AND ACCESS
    # ==============================================

    def test_23_valid_image_upload(self):

        self.upload_report()

        self.assertEqual(
            len(list(self.uploads.glob("*.jpg"))),
            1,
        )

    def test_24_owner_private_image(self):

        _, image_id = self.upload_report()

        response = self.request(
            "GET",
            f"/me/images/{image_id}",
            "member_a",
        )

        self.assert_status(response, 200)

        self.assertEqual(
            response.headers["content-type"],
            "image/jpeg",
        )

        with Image.open(
            io.BytesIO(response.content)
        ) as image:

            self.assertEqual(
                image.format,
                "JPEG",
            )

    def test_25_cross_account_image(self):

        _, image_id = self.upload_report()

        response = self.request(
            "GET",
            f"/me/images/{image_id}",
            "member_b",
        )

        self.assert_status(response, 404)

    def test_26_public_image_visibility(self):

        report_id, image_id = self.upload_report()

        self.assert_status(
            self.request(
                "GET",
                f"/images/{image_id}",
            ),
            404,
        )

        self.approve_report(report_id)

        self.assert_status(
            self.request(
                "GET",
                f"/images/{image_id}",
            ),
            200,
        )

        self.assert_status(
            self.set_visibility(report_id, True),
            200,
        )

        self.assert_status(
            self.request(
                "GET",
                f"/images/{image_id}",
            ),
            404,
        )

    def test_27_admin_private_image(self):

        _, image_id = self.upload_report()

        self.assert_status(
            self.request(
                "GET",
                f"/admin/images/{image_id}",
                "moderator",
            ),
            200,
        )

        self.assert_status(
            self.request(
                "GET",
                f"/admin/images/{image_id}",
                "member_a",
            ),
            403,
        )

    def test_28_invalid_image_rollback(self):

        response = self.request(
            "POST",
            "/reports/with-images",
            "member_a",
            data={
                "report_json": json.dumps(
                    self.payload
                ),
            },
            files=[
                (
                    "images",
                    (
                        "valid.jpg",
                        self.make_image(),
                        "image/jpeg",
                    ),
                ),
                (
                    "images",
                    (
                        "invalid.jpg",
                        b"invalid-image",
                        "image/jpeg",
                    ),
                ),
            ],
        )

        self.assert_status(response, 422)

        self.assertEqual(
            len(list(self.uploads.glob("*.jpg"))),
            0,
        )

        with database.database_session() as conn:

            self.assertEqual(
                conn.execute("""
                    SELECT COUNT(*) FROM flood_reports
                """).fetchone()[0],
                0,
            )

    def test_29_oversized_image(self):

        response = self.request(
            "POST",
            "/reports/with-images",
            "member_a",
            data={
                "report_json": json.dumps(
                    self.payload
                ),
            },
            files={
                "images": (
                    "large.jpg",
                    b"x" * (
                        images.MAX_IMAGE_SIZE_BYTES + 1
                    ),
                    "image/jpeg",
                ),
            },
        )

        self.assert_status(response, 413)

    # ==============================================
    # 07. VIDEO MANAGEMENT
    # ==============================================

    def test_30_video_creation_and_detail(self):

        video_id = self.create_video()

        response = self.request(
            "GET",
            f"/admin/videos/{video_id}",
            "admin",
        )

        self.assert_status(response, 200)

        self.assertEqual(
            response.json()["created_by"],
            self.accounts["moderator"]["id"],
        )

    def test_31_duplicate_video(self):

        self.create_video()

        response = self.request(
            "POST",
            "/admin/videos",
            "moderator",
            json=self.video_payload,
        )

        self.assert_status(response, 409)

    def test_32_video_update(self):

        video_id = self.create_video()

        response = self.request(
            "PATCH",
            f"/admin/videos/{video_id}",
            "admin",
            json={
                **self.video_payload,
                "title": "Updated Historical Video",
            },
        )

        self.assert_status(response, 200)

        self.assertEqual(
            response.json()["video"]["title"],
            "Updated Historical Video",
        )

    def test_33_video_visibility(self):

        video_id = self.create_video()

        response = self.request(
            "PATCH",
            f"/admin/videos/{video_id}/status",
            "admin",
            json={
                "is_active": False,
                "reason": "Test hidden video",
            },
        )

        self.assert_status(response, 200)

        response = self.request(
            "GET",
            "/videos",
        )

        self.assert_status(response, 200)

        self.assertNotIn(
            video_id,
            [
                video["id"]
                for video in response.json()["videos"]
            ],
        )

        response = self.request(
            "PATCH",
            f"/admin/videos/{video_id}/status",
            "admin",
            json={
                "is_active": True,
                "reason": "Test restored video",
            },
        )

        self.assert_status(response, 200)

        response = self.request(
            "GET",
            "/videos",
        )

        self.assertIn(
            video_id,
            [
                video["id"]
                for video in response.json()["videos"]
            ],
        )

    def test_34_member_cannot_create_video(self):

        response = self.request(
            "POST",
            "/admin/videos",
            "member_a",
            json=self.video_payload,
        )

        self.assert_status(response, 403)

    def test_35_unsafe_embed_rejected(self):

        response = self.request(
            "POST",
            "/admin/videos",
            "moderator",
            json={
                **self.video_payload,
                "embed_url": (
                    "https://unsafe.example/embed/test"
                ),
            },
        )

        self.assert_status(response, 422)

    # ==============================================
    # 08. HTTP SECURITY
    # ==============================================

    def test_36_missing_origin(self):

        response = self.request(
            "POST",
            "/reports",
            "member_a",
            trusted=False,
            json=self.payload,
        )

        self.assert_status(response, 403)

    def test_37_untrusted_origin(self):

        response = self.request(
            "POST",
            "/reports",
            "member_a",
            trusted=False,
            headers={
                "Origin": "https://untrusted.example",
            },
            json=self.payload,
        )

        self.assert_status(response, 403)

    def test_38_oversized_json(self):

        response = self.request(
            "POST",
            "/reports",
            "member_a",
            headers={
                "Content-Type": "application/json",
            },
            content=b"x" * (
                MAX_JSON_BODY_BYTES + 1
            ),
        )

        self.assert_status(response, 413)

    def test_39_invalid_content_type(self):

        response = self.request(
            "POST",
            "/reports",
            "member_a",
            headers={
                "Content-Type": "text/plain",
            },
            content=b"{}",
        )

        self.assert_status(response, 415)

    def test_40_account_rate_limit(self):

        for _ in range(5):

            self.create_report()

        response = self.request(
            "POST",
            "/reports",
            "member_a",
            json=self.payload,
        )

        self.assert_status(response, 429)

        self.assertGreater(
            int(response.headers["retry-after"]),
            0,
        )

        self.clock[0] += 301

        self.create_report()

    # ==============================================
    # 09. DATABASE AND AUDIT
    # ==============================================

    def test_41_audit_attribution(self):

        report_id = self.create_report()

        self.approve_report(report_id)

        with database.database_session() as conn:

            rows = conn.execute("""
                SELECT actor_id, action
                FROM audit_logs
                WHERE target_type = 'report'
                  AND target_id = ?
                ORDER BY id
            """, (report_id,)).fetchall()

            self.assertEqual(len(rows), 2)

            self.assertEqual(
                rows[0]["actor_id"],
                self.accounts["member_a"]["id"],
            )

            self.assertEqual(
                rows[1]["actor_id"],
                self.accounts["moderator"]["id"],
            )

            self.assertEqual(
                rows[1]["action"],
                "report_approved",
            )

    def test_42_database_integrity(self):

        self.create_report()

        self.upload_report()

        self.create_video()

        with database.database_session() as conn:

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

    def test_43_public_health_consistency(self):

        report_id = self.create_report()

        self.approve_report(report_id)

        self.create_report("member_b")

        response = self.request(
            "GET",
            "/health",
        )

        self.assert_status(response, 200)

        self.assertEqual(
            response.json()["total_reports"],
            1,
        )

        self.assertEqual(
            response.json()["approved_reports"],
            1,
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
