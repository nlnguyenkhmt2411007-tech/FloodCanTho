"""
FloodCanTho RBAC Security Integration Tests.

Version: 1.0

35 automated tests using the actual FastAPI application
and isolated temporary SQLite databases.

Production accounts and databases are never modified.
"""

import io
import tempfile
import unittest

from pathlib import Path
from contextlib import redirect_stdout
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend import database
from backend import auth_service as auth
from backend import admin_service as admin
from backend import auth_rate_limit as rate

from backend.main import app, AUTH_API_SETTINGS

from backend.auth_middleware import MAX_AUTH_BODY_BYTES

from backend.auth_schemas import (
    RegisterRequest,
    VerifyEmailRequest,
    LoginRequest,
)

from backend.admin_schemas import (
    AdminUserFilter,
    AdminRoleUpdateRequest,
    AdminAccountStatusRequest,
    AdminAuditLogFilter,
)

from tools import bootstrap_super_admin as bootstrap


class TestAdminRBAC(unittest.TestCase):

    PASSWORD = "SyntheticTestPassword2026!"

    ADMIN_EMAIL = "admin@example.com"

    MEMBER_EMAIL = "member@example.com"

    TARGET_EMAIL = "target@example.com"

    REASON = "Administrative security verification"

    # ==============================================
    # 01. ISOLATED TEST ENVIRONMENT
    # ==============================================

    def setUp(self):

        temporary = tempfile.TemporaryDirectory()

        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)

        patcher = patch.multiple(
            database,
            COMMUNITY_DIR=self.root,
            COMMUNITY_DB_PATH=self.root / "rbac_test.db",
            COMMUNITY_UPLOADS_DIR=self.root / "uploads",
        )

        patcher.start()

        self.addCleanup(patcher.stop)

        limiter_patch = patch.object(
            rate,
            "auth_rate_limiter",
            rate.SlidingWindowRateLimiter(),
        )

        limiter_patch.start()

        self.addCleanup(limiter_patch.stop)

        self.origin = AUTH_API_SETTINGS.frontend_origin

        self.headers = {
            "Origin": self.origin,
        }

        self.client = TestClient(
            app,
            base_url=self.origin,
        )

        with redirect_stdout(io.StringIO()):

            self.client.__enter__()

        self.addCleanup(
            self.client.__exit__,
            None,
            None,
            None,
        )

        self.assertTrue(
            (self.root / "rbac_test.db").is_file()
        )


    # ==============================================
    # 02. TEST HELPERS
    # ==============================================

    def bootstrap_request(
        self,
        email=None,
    ):

        return bootstrap.BootstrapRequest(
            full_name="Test Super Administrator",
            email=email or self.ADMIN_EMAIL,
            password=self.PASSWORD,
            confirm_password=self.PASSWORD,
        )

    def create_admin(self):

        return bootstrap.bootstrap_super_admin(
            self.bootstrap_request()
        ).user_id

    def create_member(
        self,
        email=None,
        verified=True,
    ):

        result = auth.register_user(
            RegisterRequest(
                email=email or self.MEMBER_EMAIL,
                full_name="Test Member",
                accept_terms=True,
            )
        )

        if verified:

            auth.verify_email(
                VerifyEmailRequest(
                    token=result.verification_token,
                    new_password=self.PASSWORD,
                    confirm_password=self.PASSWORD,
                )
            )

        return result.user.id

    def login(
        self,
        email,
        remember_me=False,
    ):

        response = self.client.post(
            "/api/auth/login",
            headers=self.headers,
            json={
                "email": email,
                "password": self.PASSWORD,
                "remember_me": remember_me,
            },
        )

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        return response

    def login_admin(self):

        actor_id = self.create_admin()

        self.login(self.ADMIN_EMAIL)

        return actor_id

    def role_request(self, role):

        return AdminRoleUpdateRequest(
            role=role,
            reason=self.REASON,
        )

    def status_request(self, active):

        return AdminAccountStatusRequest(
            is_active=active,
            reason=self.REASON,
        )

    def patch_role(
        self,
        user_id,
        role,
    ):

        return self.client.patch(
            f"/api/admin/users/{user_id}/role",
            headers=self.headers,
            json={
                "role": role,
                "reason": self.REASON,
            },
        )

    def patch_status(
        self,
        user_id,
        active,
    ):

        return self.client.patch(
            f"/api/admin/users/{user_id}/status",
            headers=self.headers,
            json={
                "is_active": active,
                "reason": self.REASON,
            },
        )

    def create_member_session(self):

        return auth.login_user(
            LoginRequest(
                email=self.MEMBER_EMAIL,
                password=self.PASSWORD,
            )
        ).session_token

    def get_role(self, user_id):

        with database.database_session() as conn:

            return conn.execute("""
                SELECT role
                FROM users
                WHERE id = ?
            """, (user_id,)).fetchone()["role"]


    # ==============================================
    # 03. SUPER ADMIN BOOTSTRAP
    # 5 TESTS
    # ==============================================

    def test_01_initial_bootstrap_available(self):

        self.assertEqual(
            bootstrap.inspect_bootstrap_status(),
            0,
        )

    def test_02_create_super_admin(self):

        actor_id = self.create_admin()

        self.assertEqual(
            self.get_role(actor_id),
            "super_admin",
        )

        self.assertEqual(
            bootstrap.inspect_bootstrap_status(),
            1,
        )

    def test_03_second_super_admin_rejected(self):

        self.create_admin()

        with self.assertRaises(
            bootstrap.SuperAdminAlreadyExistsError
        ):

            bootstrap.bootstrap_super_admin(
                self.bootstrap_request(
                    "second@example.com"
                )
            )

    def test_04_existing_member_email_rejected(self):

        member_id = self.create_member(
            self.ADMIN_EMAIL
        )

        with self.assertRaises(
            bootstrap.BootstrapEmailConflictError
        ):

            self.create_admin()

        self.assertEqual(
            self.get_role(member_id),
            "member",
        )

    def test_05_admin_password_hash_storage(self):

        actor_id = self.create_admin()

        with database.database_session() as conn:

            row = conn.execute("""
                SELECT password_hash
                FROM users
                WHERE id = ?
            """, (actor_id,)).fetchone()

        self.assertNotEqual(
            row["password_hash"],
            self.PASSWORD,
        )

        self.assertTrue(
            row["password_hash"].startswith(
                "$argon2id$"
            )
        )


    # ==============================================
    # 04. ADMIN SCHEMA VALIDATION
    # 5 TESTS
    # ==============================================

    def test_06_super_admin_role_injection(self):

        with self.assertRaises(ValidationError):

            self.role_request("super_admin")

    def test_07_status_strict_boolean(self):

        for invalid in (
            1,
            0,
            "true",
            "false",
        ):

            with self.subTest(value=invalid):

                with self.assertRaises(
                    ValidationError
                ):

                    self.status_request(invalid)

    def test_08_short_reason_rejected(self):

        with self.assertRaises(ValidationError):

            AdminRoleUpdateRequest(
                role="moderator",
                reason="abc",
            )

    def test_09_actor_id_injection(self):

        with self.assertRaises(ValidationError):

            AdminRoleUpdateRequest(
                role="moderator",
                reason=self.REASON,
                actor_id=1,
            )

    def test_10_invalid_pagination(self):

        for invalid in (0, -1, 101):

            with self.subTest(value=invalid):

                with self.assertRaises(
                    ValidationError
                ):

                    AdminUserFilter(
                        limit=invalid
                    )


    # ==============================================
    # 05. ADMINISTRATIVE ACCESS CONTROL
    # 6 TESTS
    # ==============================================

    def test_11_anonymous_access_rejected(self):

        for endpoint in (
            "/api/admin/dashboard",
            "/api/admin/users",
            "/api/admin/users/1",
            "/api/admin/audit-logs",
        ):

            with self.subTest(endpoint=endpoint):

                response = self.client.get(
                    endpoint
                )

                self.assertEqual(
                    response.status_code,
                    401,
                )

    def test_12_member_read_access_rejected(self):

        self.create_member()

        self.login(self.MEMBER_EMAIL)

        for endpoint in (
            "/api/admin/dashboard",
            "/api/admin/users",
            "/api/admin/users/1",
            "/api/admin/audit-logs",
        ):

            self.assertEqual(
                self.client.get(
                    endpoint
                ).status_code,
                403,
            )

    def test_13_member_mutation_rejected(self):

        member_id = self.create_member()

        self.login(self.MEMBER_EMAIL)

        response = self.patch_role(
            member_id,
            "moderator",
        )

        self.assertEqual(
            response.status_code,
            403,
        )

        self.assertEqual(
            self.get_role(member_id),
            "member",
        )

    def test_14_moderator_admin_access_rejected(self):

        actor_id = self.create_admin()

        member_id = self.create_member()

        admin.update_user_role(
            actor_id,
            member_id,
            self.role_request("moderator"),
        )

        self.login(self.MEMBER_EMAIL)

        self.assertEqual(
            self.client.get(
                "/api/admin/users"
            ).status_code,
            403,
        )

        self.assertEqual(
            self.patch_status(
                member_id,
                False,
            ).status_code,
            403,
        )

    def test_15_super_admin_dashboard_access(self):

        self.login_admin()

        self.create_member()

        response = self.client.get(
            "/api/admin/dashboard"
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.json()["total_users"],
            2,
        )

        self.assertEqual(
            response.json()["super_admins"],
            1,
        )

    def test_16_service_rechecks_admin_permission(self):

        member_id = self.create_member()

        with self.assertRaises(
            admin.AdminPermissionError
        ):

            admin.list_users(
                member_id,
                AdminUserFilter(),
            )


    # ==============================================
    # 06. ROLE MANAGEMENT
    # 5 TESTS
    # ==============================================

    def test_17_promote_member(self):

        self.login_admin()

        member_id = self.create_member()

        response = self.patch_role(
            member_id,
            "moderator",
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            self.get_role(member_id),
            "moderator",
        )

    def test_18_demote_moderator(self):

        self.login_admin()

        member_id = self.create_member()

        self.assertEqual(
            self.patch_role(
                member_id,
                "moderator",
            ).status_code,
            200,
        )

        self.assertEqual(
            self.patch_role(
                member_id,
                "member",
            ).status_code,
            200,
        )

        self.assertEqual(
            self.get_role(member_id),
            "member",
        )

    def test_19_unverified_promotion_rejected(self):

        self.login_admin()

        member_id = self.create_member(
            verified=False
        )

        self.assertEqual(
            self.patch_role(
                member_id,
                "moderator",
            ).status_code,
            400,
        )

    def test_20_super_admin_demotion_rejected(self):

        actor_id = self.login_admin()

        self.assertEqual(
            self.patch_role(
                actor_id,
                "member",
            ).status_code,
            403,
        )

        self.assertEqual(
            self.get_role(actor_id),
            "super_admin",
        )

    def test_21_role_update_revokes_session_and_token(self):

        actor_id = self.create_admin()

        member_id = self.create_member()

        token = self.create_member_session()

        reset_token = auth.request_password_reset(
            self.MEMBER_EMAIL
        )

        self.assertIsNotNone(reset_token)

        result = admin.update_user_role(
            actor_id,
            member_id,
            self.role_request("moderator"),
        )

        self.assertEqual(
            result.sessions_revoked,
            1,
        )

        with self.assertRaises(
            auth.InvalidSessionError
        ):

            auth.authenticate_session(token)

        with database.database_session() as conn:

            unused = conn.execute("""
                SELECT COUNT(*)
                FROM auth_tokens
                WHERE user_id = ?
                  AND used_at IS NULL
            """, (member_id,)).fetchone()[0]

        self.assertEqual(unused, 0)


    # ==============================================
    # 07. ACCOUNT STATUS MANAGEMENT
    # 5 TESTS
    # ==============================================

    def test_22_lock_account(self):

        self.login_admin()

        member_id = self.create_member()

        response = self.patch_status(
            member_id,
            False,
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertFalse(
            response.json()["user"]["is_active"]
        )

    def test_23_lock_revokes_existing_session(self):

        actor_id = self.create_admin()

        member_id = self.create_member()

        token = self.create_member_session()

        admin.update_account_status(
            actor_id,
            member_id,
            self.status_request(False),
        )

        with self.assertRaises(
            auth.InvalidSessionError
        ):

            auth.authenticate_session(token)

    def test_24_locked_account_login_rejected(self):

        actor_id = self.create_admin()

        member_id = self.create_member()

        admin.update_account_status(
            actor_id,
            member_id,
            self.status_request(False),
        )

        response = self.client.post(
            "/api/auth/login",
            headers=self.headers,
            json={
                "email": self.MEMBER_EMAIL,
                "password": self.PASSWORD,
            },
        )

        self.assertEqual(
            response.status_code,
            401,
        )

    def test_25_unlock_does_not_restore_old_session(self):

        actor_id = self.create_admin()

        member_id = self.create_member()

        token = self.create_member_session()

        for active in (False, True):

            admin.update_account_status(
                actor_id,
                member_id,
                self.status_request(active),
            )

        with self.assertRaises(
            auth.InvalidSessionError
        ):

            auth.authenticate_session(token)

        self.login(self.MEMBER_EMAIL)

    def test_26_super_admin_lock_rejected(self):

        actor_id = self.login_admin()

        response = self.patch_status(
            actor_id,
            False,
        )

        self.assertEqual(
            response.status_code,
            403,
        )


    # ==============================================
    # 08. AUDIT AND TRANSACTION SECURITY
    # 4 TESTS
    # ==============================================

    def test_27_role_update_audit_recorded(self):

        actor_id = self.create_admin()

        member_id = self.create_member()

        admin.update_user_role(
            actor_id,
            member_id,
            self.role_request("moderator"),
        )

        logs = admin.list_audit_logs(
            actor_id,
            AdminAuditLogFilter(
                action="role_updated",
                target_id=member_id,
            ),
        )

        self.assertEqual(logs.total, 1)

        self.assertEqual(
            logs.items[0].previous_role,
            "member",
        )

        self.assertEqual(
            logs.items[0].new_role,
            "moderator",
        )

        self.assertEqual(
            logs.items[0].actor_id,
            actor_id,
        )

    def test_28_audit_failure_rolls_back_mutation(self):

        actor_id = self.create_admin()

        member_id = self.create_member()

        token = self.create_member_session()

        with patch.object(
            admin,
            "write_admin_audit",
            side_effect=RuntimeError(
                "Synthetic audit failure"
            ),
        ):

            with self.assertRaises(RuntimeError):

                admin.update_user_role(
                    actor_id,
                    member_id,
                    self.role_request("moderator"),
                )

        self.assertEqual(
            self.get_role(member_id),
            "member",
        )

        self.assertEqual(
            auth.authenticate_session(token).id,
            member_id,
        )

    def test_29_sensitive_audit_details_excluded(self):

        result = admin.parse_audit_details(
            '{"password_hash":"secret",'
            '"raw_token":"secret",'
            '"previous_role":"member"}'
        )

        self.assertEqual(
            result,
            {"previous_role": "member"},
        )

    def test_30_idempotent_role_update(self):

        actor_id = self.create_admin()

        member_id = self.create_member()

        token = self.create_member_session()

        result = admin.update_user_role(
            actor_id,
            member_id,
            self.role_request("member"),
        )

        self.assertEqual(
            result.action,
            "no_change",
        )

        self.assertEqual(
            result.sessions_revoked,
            0,
        )

        self.assertEqual(
            auth.authenticate_session(token).id,
            member_id,
        )

        logs = admin.list_audit_logs(
            actor_id,
            AdminAuditLogFilter(
                action="role_updated"
            ),
        )

        self.assertEqual(logs.total, 0)


    # ==============================================
    # 09. HTTP SECURITY
    # 5 TESTS
    # ==============================================

    def test_31_untrusted_origin_rejected(self):

        self.login_admin()

        member_id = self.create_member()

        response = self.client.patch(
            f"/api/admin/users/{member_id}/role",
            headers={
                "Origin": "https://evil.example.com",
            },
            json={
                "role": "moderator",
                "reason": self.REASON,
            },
        )

        self.assertEqual(
            response.status_code,
            403,
        )

        self.assertEqual(
            self.get_role(member_id),
            "member",
        )

    def test_32_oversized_request_rejected(self):

        self.login_admin()

        member_id = self.create_member()

        response = self.client.patch(
            f"/api/admin/users/{member_id}/role",
            headers={
                **self.headers,
                "Content-Type": "application/json",
            },
            content=b"A" * (
                MAX_AUTH_BODY_BYTES + 1
            ),
        )

        self.assertEqual(
            response.status_code,
            413,
        )

        self.assertIn(
            "no-store",
            response.headers["Cache-Control"],
        )

    def test_33_admin_cookie_not_persistent(self):

        self.create_admin()

        response = self.login(
            self.ADMIN_EMAIL,
            remember_me=True,
        )

        cookie = response.headers[
            "set-cookie"
        ].lower()

        self.assertIn("httponly", cookie)

        self.assertNotIn("max-age=", cookie)

    def test_34_admin_mutation_rate_limit(self):

        self.login_admin()

        member_id = self.create_member()

        for _ in range(20):

            self.assertEqual(
                self.patch_role(
                    member_id,
                    "member",
                ).status_code,
                200,
            )

        response = self.patch_role(
            member_id,
            "member",
        )

        self.assertEqual(
            response.status_code,
            429,
        )

        self.assertGreater(
            int(response.headers["Retry-After"]),
            0,
        )

    def test_35_logout_removes_admin_access(self):

        self.login_admin()

        response = self.client.post(
            "/api/auth/logout",
            headers=self.headers,
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            self.client.get(
                "/api/admin/dashboard"
            ).status_code,
            401,
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
