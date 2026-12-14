"""
FloodCanTho Authentication API Integration Tests.

Version: 1.0

35 integration tests covering:
- Registration and email verification.
- Login and session management.
- Password recovery and password changes.
- Google authentication API integration.
- HTTP security controls.

Uses the actual FastAPI application and authentication
services with an isolated temporary SQLite database.

Email deliveries and external Google verification
are mocked. No real accounts are created.
"""

import io
import tempfile
import unittest

from pathlib import Path
from contextlib import redirect_stdout
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import database
from backend import auth_api as api
from backend import auth_rate_limit as rate
from backend import auth_security as security
from backend import google_auth_service
from backend import google_challenge_service

from backend.main import (
    app,
    AUTH_API_SETTINGS,
)

from backend.auth_middleware import (
    MAX_AUTH_BODY_BYTES,
)


# ==================================================
# 01. TEST ENVIRONMENT
# ==================================================

class TestAuthAPIIntegration(unittest.TestCase):

    EMAIL = "integration.member@example.com"

    NAME = "Integration Test Member"

    PASSWORD = "TestPassword2026!"

    NEW_PASSWORD = "NewPassword2026!"

    OTHER_PASSWORD = "OtherPassword2026!"

    PREFIX = "/api/auth"

    def setUp(self):

        temporary = tempfile.TemporaryDirectory()

        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)

        self.db_path = (
            self.root / "auth_integration.db"
        )

        database_patch = patch.multiple(
            database,
            COMMUNITY_DIR=self.root,
            COMMUNITY_DB_PATH=self.db_path,
            COMMUNITY_UPLOADS_DIR=(
                self.root / "uploads"
            ),
        )

        database_patch.start()

        self.addCleanup(database_patch.stop)

        rate_patch = patch.object(
            rate,
            "auth_rate_limiter",
            rate.SlidingWindowRateLimiter(),
        )

        rate_patch.start()

        self.addCleanup(rate_patch.stop)

        # Mock email deliveries only.

        self.email_mocks = {}

        for name in (
            "send_verification_email",
            "send_welcome_email",
            "send_password_reset_email",
            "send_password_changed_email",
        ):

            patcher = patch.object(
                api.email,
                name,
            )

            self.email_mocks[name] = (
                patcher.start()
            )

            self.addCleanup(patcher.stop)

        # Prevent any external Google HTTP request.

        google_settings = (
            google_auth_service.GoogleAuthSettings(
                enabled=True,
                client_id=(
                    "123456789-test"
                    ".apps.googleusercontent.com"
                ),
            )
        )

        google_config_patch = patch.object(
            google_challenge_service,
            "load_google_auth_settings",
            return_value=google_settings,
        )

        google_config_patch.start()

        self.addCleanup(
            google_config_patch.stop
        )

        google_verification_patch = patch.object(
            google_challenge_service,
            "verify_google_credential",
        )

        self.google_verification = (
            google_verification_patch.start()
        )

        self.addCleanup(
            google_verification_patch.stop
        )

        self.google_identity = (
            google_auth_service.GoogleIdentity(
                subject="synthetic-google-subject",
                email="google.member@example.com",
                full_name="Google Test Member",
                email_verified=True,
            )
        )

        self.google_verification.return_value = (
            self.google_identity
        )

        self.origin = (
            AUTH_API_SETTINGS.frontend_origin
        )

        self.headers = {
            "Origin": self.origin,
        }

        self.session_cookie = (
            AUTH_API_SETTINGS.session_cookie_name
        )

        self.google_cookie = (
            AUTH_API_SETTINGS
            .google_challenge_cookie_name
        )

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
            self.db_path.is_file()
        )


    # ==============================================
    # 02. TEST HELPERS
    # ==============================================

    def post(self, endpoint, data=None):

        arguments = {
            "headers": self.headers,
        }

        if data is not None:

            arguments["json"] = data

        return self.client.post(
            self.PREFIX + endpoint,
            **arguments,
        )

    def registration_data(self, email=None):

        return {
            "full_name": self.NAME,
            "email": email or self.EMAIL,
            "accept_terms": True,
        }

    def register(self, email=None):

        response = self.post(
            "/register",
            self.registration_data(email),
        )

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        return response

    def verification_token(self):

        sender = self.email_mocks[
            "send_verification_email"
        ]

        self.assertTrue(sender.called)

        return sender.call_args.args[2]

    def verify(self, token, password=None):

        password = (
            password or self.PASSWORD
        )

        return self.post(
            "/verify-email",
            {
                "token": token,
                "new_password": password,
                "confirm_password": password,
            },
        )

    def verified_account(self):

        self.register()

        response = self.verify(
            self.verification_token()
        )

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        return self.user_row()

    def login(
        self,
        password=None,
        remember_me=False,
    ):

        return self.post(
            "/login",
            {
                "email": self.EMAIL,
                "password": (
                    password or self.PASSWORD
                ),
                "remember_me": remember_me,
            },
        )

    def authenticated_account(self):

        self.verified_account()

        response = self.login()

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        return self.client.cookies.get(
            self.session_cookie
        )

    def user_row(self, email=None):

        with database.database_session() as conn:

            return conn.execute("""
                SELECT *
                FROM users
                WHERE email = ?
            """, (
                email or self.EMAIL,
            )).fetchone()

    def count(self, table):

        allowed = {
            "users",
            "auth_tokens",
            "user_sessions",
            "auth_identities",
            "google_auth_challenges",
        }

        if table not in allowed:

            raise ValueError(
                "Unsupported test table"
            )

        with database.database_session() as conn:

            return conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

    def password_reset_token(self):

        response = self.post(
            "/forgot-password",
            {"email": self.EMAIL},
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        sender = self.email_mocks[
            "send_password_reset_email"
        ]

        self.assertTrue(sender.called)

        return sender.call_args.args[2]

    def reset_password(self, token):

        return self.post(
            "/reset-password",
            {
                "token": token,
                "new_password": self.NEW_PASSWORD,
                "confirm_password": self.NEW_PASSWORD,
            },
        )

    def google_challenge(self):

        response = self.post(
            "/google/challenge"
        )

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        return response.json()["nonce"]

    def google_login(
        self,
        nonce,
        accept_terms=True,
    ):

        return self.post(
            "/google/login",
            {
                "credential": "test.header.signature",
                "nonce": nonce,
                "accept_terms": accept_terms,
            },
        )


    # ==============================================
    # 03. REGISTRATION AND VERIFICATION
    # 10 TESTS
    # ==============================================

    def test_01_register_pending_account(self):

        response = self.register()

        user = self.user_row()

        self.assertIsNotNone(user)

        self.assertEqual(
            user["role"],
            "member",
        )

        self.assertEqual(
            user["email_verified"],
            0,
        )

        self.assertIsNone(
            user["password_hash"]
        )

        self.assertEqual(
            self.count("users"),
            1,
        )

        self.assertEqual(
            self.count("auth_tokens"),
            1,
        )

        self.assertNotIn(
            self.verification_token(),
            response.text,
        )


    def test_02_registration_sends_verification(self):

        self.register()

        sender = self.email_mocks[
            "send_verification_email"
        ]

        sender.assert_called_once()

        recipient, name, token = (
            sender.call_args.args
        )

        self.assertEqual(
            recipient,
            self.EMAIL,
        )

        self.assertEqual(
            name,
            self.NAME,
        )

        self.assertEqual(len(token), 64)

        with database.database_session() as conn:

            row = conn.execute("""
                SELECT token_hash, purpose
                FROM auth_tokens
            """).fetchone()

        self.assertEqual(
            row["token_hash"],
            security.hash_token(token),
        )

        self.assertEqual(
            row["purpose"],
            "email_verification",
        )


    def test_03_duplicate_registration_generic_response(self):

        first = self.register()

        second = self.register()

        self.assertEqual(
            first.json(),
            second.json(),
        )

        self.assertEqual(
            self.count("users"),
            1,
        )

        self.email_mocks[
            "send_verification_email"
        ].assert_called_once()


    def test_04_registration_password_injection(self):

        data = self.registration_data()

        data["password"] = self.PASSWORD

        response = self.post(
            "/register",
            data,
        )

        self.assertEqual(
            response.status_code,
            422,
        )

        self.assertNotIn(
            self.PASSWORD,
            response.text,
        )

        self.assertEqual(
            self.count("users"),
            0,
        )


    def test_05_registration_role_injection(self):

        data = self.registration_data()

        data["role"] = "super_admin"

        response = self.post(
            "/register",
            data,
        )

        self.assertEqual(
            response.status_code,
            422,
        )

        self.assertEqual(
            self.count("users"),
            0,
        )


    def test_06_verify_and_establish_password(self):

        self.register()

        token = self.verification_token()

        response = self.verify(token)

        self.assertEqual(
            response.status_code,
            200,
        )

        user = self.user_row()

        self.assertEqual(
            user["email_verified"],
            1,
        )

        self.assertTrue(
            security.verify_password(
                self.PASSWORD,
                user["password_hash"],
            )
        )

        self.email_mocks[
            "send_welcome_email"
        ].assert_called_once()

        self.assertIsNone(
            self.client.cookies.get(
                self.session_cookie
            )
        )


    def test_07_verification_token_replay(self):

        self.register()

        token = self.verification_token()

        self.assertEqual(
            self.verify(token).status_code,
            200,
        )

        response = self.verify(
            token,
            self.OTHER_PASSWORD,
        )

        self.assertEqual(
            response.status_code,
            400,
        )

        self.assertTrue(
            security.verify_password(
                self.PASSWORD,
                self.user_row()["password_hash"],
            )
        )


    def test_08_expired_verification_token(self):

        self.register()

        token = self.verification_token()

        with database.database_session() as conn:

            conn.execute("""
                UPDATE auth_tokens
                SET expires_at = ?
            """, (
                "2000-01-01T00:00:00Z",
            ))

        response = self.verify(token)

        self.assertEqual(
            response.status_code,
            400,
        )

        self.assertIsNone(
            self.user_row()["password_hash"]
        )


    def test_09_resend_invalidates_previous_token(self):

        self.register()

        original_token = (
            self.verification_token()
        )

        response = self.post(
            "/resend-verification",
            {"email": self.EMAIL},
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        new_token = self.verification_token()

        self.assertNotEqual(
            original_token,
            new_token,
        )

        self.assertEqual(
            self.verify(
                original_token
            ).status_code,
            400,
        )

        self.assertEqual(
            self.verify(
                new_token
            ).status_code,
            200,
        )


    def test_10_email_delivery_failure_safe_response(self):

        self.email_mocks[
            "send_verification_email"
        ].side_effect = (
            api.email.EmailDeliveryError(
                "Synthetic SMTP error"
            )
        )

        response = self.register()

        self.assertNotIn(
            "Synthetic SMTP error",
            response.text,
        )

        user = self.user_row()

        self.assertEqual(
            user["email_verified"],
            0,
        )

        self.assertIsNone(
            user["password_hash"]
        )


    # ==============================================
    # 04. LOGIN AND SESSION MANAGEMENT
    # 8 TESTS
    # ==============================================

    def test_11_pending_account_login_rejected(self):

        self.register()

        response = self.login()

        self.assertEqual(
            response.status_code,
            401,
        )

        self.assertEqual(
            self.count("user_sessions"),
            0,
        )


    def test_12_login_success(self):

        self.verified_account()

        response = self.login()

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.json()["user"]["email"],
            self.EMAIL,
        )

        cookie = response.headers[
            "set-cookie"
        ].lower()

        self.assertIn("httponly", cookie)

        self.assertIn("samesite=lax", cookie)

        token = self.client.cookies.get(
            self.session_cookie
        )

        self.assertIsNotNone(token)

        self.assertNotIn(
            token,
            response.text,
        )

        self.assertNotIn(
            "password_hash",
            response.text,
        )


    def test_13_invalid_login_generic_error(self):

        unknown = self.login()

        self.verified_account()

        incorrect = self.login(
            self.OTHER_PASSWORD
        )

        self.assertEqual(
            unknown.status_code,
            401,
        )

        self.assertEqual(
            incorrect.status_code,
            401,
        )

        self.assertEqual(
            unknown.json(),
            incorrect.json(),
        )


    def test_14_current_account(self):

        self.authenticated_account()

        response = self.client.get(
            self.PREFIX + "/me"
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.json()["email"],
            self.EMAIL,
        )

        self.assertEqual(
            response.json()["role"],
            "member",
        )

        self.assertNotIn(
            "password_hash",
            response.json(),
        )


    def test_15_update_profile(self):

        self.authenticated_account()

        response = self.client.patch(
            self.PREFIX + "/profile",
            headers=self.headers,
            json={
                "full_name": "Updated Member",
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.json()["full_name"],
            "Updated Member",
        )

        self.assertEqual(
            self.user_row()["full_name"],
            "Updated Member",
        )


    def test_16_remember_me_cookie(self):

        self.verified_account()

        response = self.login(
            remember_me=True
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "max-age=",
            response.headers[
                "set-cookie"
            ].lower(),
        )


    def test_17_logout_revokes_session(self):

        token = self.authenticated_account()

        response = self.post(
            "/logout"
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIsNone(
            self.client.cookies.get(
                self.session_cookie
            )
        )

        response = self.client.get(
            self.PREFIX + "/me",
            headers={
                "Cookie": (
                    self.session_cookie
                    + "=" + token
                ),
            },
        )

        self.assertEqual(
            response.status_code,
            401,
        )

        with database.database_session() as conn:

            row = conn.execute("""
                SELECT revoked_at
                FROM user_sessions
                WHERE token_hash = ?
            """, (
                security.hash_token(token),
            )).fetchone()

        self.assertIsNotNone(
            row["revoked_at"]
        )


    def test_18_disabled_account_session_rejected(self):

        self.authenticated_account()

        with database.database_session() as conn:

            conn.execute("""
                UPDATE users
                SET is_active = 0
                WHERE email = ?
            """, (self.EMAIL,))

        response = self.client.get(
            self.PREFIX + "/me"
        )

        self.assertEqual(
            response.status_code,
            401,
        )


    # ==============================================
    # 05. PASSWORD RECOVERY AND CHANGE
    # 7 TESTS
    # ==============================================

    def test_19_forgot_password_generic_response(self):

        unknown = self.post(
            "/forgot-password",
            {
                "email": "unknown@example.com",
            },
        )

        self.verified_account()

        existing = self.post(
            "/forgot-password",
            {"email": self.EMAIL},
        )

        self.assertEqual(
            unknown.status_code,
            200,
        )

        self.assertEqual(
            existing.status_code,
            200,
        )

        self.assertEqual(
            unknown.json(),
            existing.json(),
        )

        self.email_mocks[
            "send_password_reset_email"
        ].assert_called_once()


    def test_20_reset_password_success(self):

        self.verified_account()

        token = self.password_reset_token()

        response = self.reset_password(
            token
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            self.login(
                self.NEW_PASSWORD
            ).status_code,
            200,
        )


    def test_21_old_password_rejected_after_reset(self):

        self.verified_account()

        token = self.password_reset_token()

        self.assertEqual(
            self.reset_password(
                token
            ).status_code,
            200,
        )

        self.assertEqual(
            self.login().status_code,
            401,
        )


    def test_22_reset_token_replay(self):

        self.verified_account()

        token = self.password_reset_token()

        self.assertEqual(
            self.reset_password(
                token
            ).status_code,
            200,
        )

        self.assertEqual(
            self.reset_password(
                token
            ).status_code,
            400,
        )


    def test_23_reset_revokes_existing_session(self):

        session = self.authenticated_account()

        token = self.password_reset_token()

        self.assertEqual(
            self.reset_password(
                token
            ).status_code,
            200,
        )

        response = self.client.get(
            self.PREFIX + "/me",
            headers={
                "Cookie": (
                    self.session_cookie
                    + "=" + session
                ),
            },
        )

        self.assertEqual(
            response.status_code,
            401,
        )


    def test_24_change_password(self):

        self.authenticated_account()

        response = self.post(
            "/change-password",
            {
                "current_password": self.PASSWORD,
                "new_password": self.NEW_PASSWORD,
                "confirm_password": self.NEW_PASSWORD,
            },
        )

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        self.assertEqual(
            self.client.get(
                self.PREFIX + "/me"
            ).status_code,
            401,
        )

        self.assertEqual(
            self.login(
                self.NEW_PASSWORD
            ).status_code,
            200,
        )

        self.email_mocks[
            "send_password_changed_email"
        ].assert_called_once()


    def test_25_wrong_current_password(self):

        self.authenticated_account()

        response = self.post(
            "/change-password",
            {
                "current_password": self.OTHER_PASSWORD,
                "new_password": self.NEW_PASSWORD,
                "confirm_password": self.NEW_PASSWORD,
            },
        )

        self.assertEqual(
            response.status_code,
            400,
        )

        self.assertTrue(
            security.verify_password(
                self.PASSWORD,
                self.user_row()["password_hash"],
            )
        )


    # ==============================================
    # 06. GOOGLE AUTHENTICATION
    # 5 TESTS
    # ==============================================

    def test_26_google_challenge_cookie(self):

        nonce = self.google_challenge()

        self.assertEqual(
            len(nonce),
            43,
        )

        binding = self.client.cookies.get(
            self.google_cookie
        )

        self.assertIsNotNone(binding)

        self.assertNotEqual(
            binding,
            nonce,
        )

        self.assertEqual(
            self.count(
                "google_auth_challenges"
            ),
            1,
        )


    def test_27_google_account_registration(self):

        nonce = self.google_challenge()

        response = self.google_login(
            nonce
        )

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        user = response.json()["user"]

        self.assertEqual(
            user["email"],
            self.google_identity.email,
        )

        self.assertTrue(
            user["email_verified"]
        )

        self.assertEqual(
            user["role"],
            "member",
        )

        self.assertEqual(
            self.count("auth_identities"),
            1,
        )

        self.assertIsNone(
            self.user_row(
                self.google_identity.email
            )["password_hash"]
        )


    def test_28_google_requires_terms(self):

        nonce = self.google_challenge()

        response = self.google_login(
            nonce,
            accept_terms=False,
        )

        self.assertEqual(
            response.status_code,
            400,
        )

        self.assertEqual(
            self.count("users"),
            0,
        )

        self.assertEqual(
            self.count("auth_identities"),
            0,
        )


    def test_29_google_challenge_replay_rejected(self):

        nonce = self.google_challenge()

        binding = self.client.cookies.get(
            self.google_cookie
        )

        response = self.google_login(
            nonce
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.client.cookies.set(
            self.google_cookie,
            binding,
            path="/api/auth/google",
        )

        response = self.google_login(
            nonce
        )

        self.assertEqual(
            response.status_code,
            401,
        )

        self.assertEqual(
            self.count("users"),
            1,
        )

        self.assertEqual(
            self.count("user_sessions"),
            1,
        )


    def test_30_google_email_collision_rejected(self):

        self.register(
            self.google_identity.email
        )

        nonce = self.google_challenge()

        response = self.google_login(
            nonce
        )

        self.assertEqual(
            response.status_code,
            409,
        )

        self.assertEqual(
            self.count("auth_identities"),
            0,
        )

        self.assertEqual(
            self.count("users"),
            1,
        )


    # ==============================================
    # 07. HTTP SECURITY
    # 5 TESTS
    # ==============================================

    def test_31_untrusted_origin_rejected(self):

        response = self.client.post(
            self.PREFIX + "/register",
            headers={
                "Origin": "https://evil.example.com",
            },
            json=self.registration_data(),
        )

        self.assertEqual(
            response.status_code,
            403,
        )

        self.assertEqual(
            self.count("users"),
            0,
        )


    def test_32_sensitive_validation_errors(self):

        secret = "SyntheticSensitivePassword!"

        response = self.post(
            "/login",
            {
                "email": "invalid-email",
                "password": secret,
            },
        )

        self.assertEqual(
            response.status_code,
            422,
        )

        self.assertNotIn(
            secret,
            response.text,
        )

        self.assertNotIn(
            "invalid-email",
            response.text,
        )

        self.assertIn(
            "no-store",
            response.headers[
                "Cache-Control"
            ],
        )


    def test_33_oversized_authentication_body(self):

        response = self.client.post(
            self.PREFIX + "/register",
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

        self.assertEqual(
            self.count("users"),
            0,
        )


    def test_34_account_email_rate_limit(self):

        for _ in range(3):

            response = self.register()

            self.assertEqual(
                response.status_code,
                200,
            )

        response = self.post(
            "/resend-verification",
            {"email": self.EMAIL},
        )

        self.assertEqual(
            response.status_code,
            429,
        )

        self.assertGreater(
            int(
                response.headers[
                    "Retry-After"
                ]
            ),
            0,
        )


    def test_35_profile_role_injection_rejected(self):

        self.authenticated_account()

        response = self.client.patch(
            self.PREFIX + "/profile",
            headers=self.headers,
            json={
                "full_name": "Modified Name",
                "role": "super_admin",
            },
        )

        self.assertEqual(
            response.status_code,
            422,
        )

        self.assertEqual(
            self.user_row()["role"],
            "member",
        )


# ==================================================
# 08. MAIN
# ==================================================

if __name__ == "__main__":

    unittest.main(verbosity=2)
