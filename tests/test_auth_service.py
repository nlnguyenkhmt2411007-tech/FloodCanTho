"""
FloodCanTho UI 2.2
Authentication Service integration tests.

All tests use temporary SQLite databases.
No real accounts are created.
"""

import io
import tempfile
import unittest

from pathlib import Path
from contextlib import redirect_stdout
from unittest.mock import patch

from backend import database
from backend import database_migrations
from backend import auth_service as service

from backend.auth_security import (
    hash_token,
    generate_token,
    verify_password,
)

from backend.auth_schemas import (
    RegisterRequest,
    VerifyEmailRequest,
    LoginRequest,
    ResetPasswordRequest,
    ChangePasswordRequest,
    UpdateProfileRequest,
)


class TestAuthService(unittest.TestCase):

    PASSWORD = "TestPassword2026!"
    NEW_PASSWORD = "NewPassword2026!"
    EMAIL = "member@example.com"

    # ==============================================
    # TEST ENVIRONMENT
    # ==============================================

    def setUp(self):

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        root = Path(temp.name)

        patcher = patch.multiple(
            database,
            COMMUNITY_DIR=root,
            COMMUNITY_DB_PATH=root / "auth_test.db",
            COMMUNITY_UPLOADS_DIR=root / "uploads",
        )

        patcher.start()
        self.addCleanup(patcher.stop)

        with redirect_stdout(io.StringIO()):
            database_migrations.run_migrations()

    # ==============================================
    # HELPERS
    # ==============================================

    def register(self, email=None):

        request = RegisterRequest(
            full_name="Test Member",
            email=email or self.EMAIL,
            accept_terms=True,
        )

        return service.register_user(request)


    def verify(self, token, password=None):

        password = password or self.PASSWORD

        return service.verify_email(
            VerifyEmailRequest(
                token=token,
                new_password=password,
                confirm_password=password,
            )
        )


    def verified_user(self):

        result = self.register()

        return self.verify(
            result.verification_token
        )

    def login(self, password=None):

        return service.login_user(
            LoginRequest(
                email=self.EMAIL,
                password=password or self.PASSWORD,
            )
        )

    def reset_request(self, token):

        return ResetPasswordRequest(
            token=token,
            new_password=self.NEW_PASSWORD,
            confirm_password=self.NEW_PASSWORD,
        )

    # ==============================================
    # TC01 - REGISTER USER
    # ==============================================

    def test_01_register_user(self):

        result = self.register()

        self.assertEqual(
            result.user.email,
            self.EMAIL,
        )

        self.assertEqual(
            result.user.role,
            "member",
        )

        self.assertFalse(
            result.user.email_verified
        )

    # ==============================================
    # TC02 - PASSWORD STORAGE
    # ==============================================

    def test_02_password_hash_storage(self):

        result = self.register()

        with database.database_session() as conn:

            row = conn.execute("""
                SELECT password_hash, email_verified
                FROM users
                WHERE id = ?
            """, (result.user.id,)).fetchone()

        self.assertIsNone(row["password_hash"])

        self.assertEqual(row["email_verified"], 0)

        self.verify(result.verification_token)

        with database.database_session() as conn:

            row = conn.execute("""
                SELECT password_hash, email_verified
                FROM users
                WHERE id = ?
            """, (result.user.id,)).fetchone()

        self.assertEqual(row["email_verified"], 1)

        self.assertTrue(
            row["password_hash"].startswith("$argon2id$")
        )

        self.assertNotEqual(
            row["password_hash"],
            self.PASSWORD,
        )

        self.assertTrue(
            verify_password(
                self.PASSWORD,
                row["password_hash"],
            )
        )

    # ==============================================
    # TC03 - TOKEN HASH STORAGE
    # ==============================================

    def test_03_token_hash_storage(self):

        result = self.register()

        with database.database_session() as conn:

            row = conn.execute("""
                SELECT token_hash
                FROM auth_tokens
                WHERE user_id = ?
            """, (
                result.user.id,
            )).fetchone()

        self.assertEqual(
            row["token_hash"],
            hash_token(
                result.verification_token
            ),
        )

        self.assertNotEqual(
            row["token_hash"],
            result.verification_token,
        )

    # ==============================================
    # TC04 - DUPLICATE EMAIL
    # ==============================================

    def test_04_duplicate_email(self):

        self.register()

        with self.assertRaises(
            service.DuplicateEmailError
        ):

            self.register(
                email="MEMBER@example.com"
            )

    # ==============================================
    # TC05 - EMAIL VERIFICATION
    # ==============================================

    def test_05_verify_email(self):

        user = self.verified_user()

        self.assertTrue(
            user.email_verified
        )

    # ==============================================
    # TC06 - ONE-TIME TOKEN
    # ==============================================

    def test_06_verification_token_reuse(self):

        result = self.register()

        self.verify(
            result.verification_token
        )

        with self.assertRaises(
            service.InvalidAuthTokenError
        ):

            self.verify(
                result.verification_token
            )

    # ==============================================
    # TC07 - INVALID VERIFICATION TOKEN
    # ==============================================

    def test_07_invalid_verification_token(self):

        with self.assertRaises(
            service.InvalidAuthTokenError
        ):

            self.verify(
                generate_token()
            )

    # ==============================================
    # TC08 - EXPIRED TOKEN
    # ==============================================

    def test_08_expired_verification_token(self):

        result = self.register()

        with database.database_session() as conn:

            conn.execute("""
                UPDATE auth_tokens
                SET expires_at = ?
            """, (
                "2000-01-01T00:00:00Z",
            ))

        with self.assertRaises(
            service.InvalidAuthTokenError
        ):

            self.verify(
                result.verification_token
            )

    # ==============================================
    # TC09 - RESEND VERIFICATION
    # ==============================================

    def test_09_resend_verification(self):

        result = self.register()

        new_token = service.resend_verification(
            self.EMAIL
        )

        self.assertIsNotNone(new_token)

        with self.assertRaises(
            service.InvalidAuthTokenError
        ):

            self.verify(
                result.verification_token
            )

        user = self.verify(
            new_token
        )

        self.assertTrue(
            user.email_verified
        )

    # ==============================================
    # TC10 - UNVERIFIED LOGIN
    # ==============================================

    def test_10_unverified_login(self):

        self.register()

        with self.assertRaises(
            service.InvalidCredentialsError
        ):

            self.login()

    # ==============================================
    # TC11 - SUCCESSFUL LOGIN
    # ==============================================

    def test_11_login_success(self):

        user = self.verified_user()
        result = self.login()

        self.assertEqual(
            result.user.id,
            user.id,
        )

        self.assertEqual(
            len(result.session_token),
            64,
        )

    # ==============================================
    # TC12 - WRONG PASSWORD
    # ==============================================

    def test_12_wrong_password(self):

        self.verified_user()

        with self.assertRaises(
            service.InvalidCredentialsError
        ):

            self.login(
                password="WrongPassword2026!"
            )

    # ==============================================
    # TC13 - UNKNOWN ACCOUNT
    # ==============================================

    def test_13_unknown_account(self):

        with self.assertRaises(
            service.InvalidCredentialsError
        ):

            self.login()

    # ==============================================
    # TC14 - DISABLED ACCOUNT
    # ==============================================

    def test_14_disabled_account(self):

        user = self.verified_user()

        with database.database_session() as conn:

            conn.execute("""
                UPDATE users
                SET is_active = 0
                WHERE id = ?
            """, (user.id,))

        with self.assertRaises(
            service.AccountDisabledError
        ):

            self.login()

    # ==============================================
    # TC15 - AUTHENTICATE SESSION
    # ==============================================

    def test_15_authenticate_session(self):

        user = self.verified_user()
        login = self.login()

        current = service.authenticate_session(
            login.session_token
        )

        self.assertEqual(
            current.id,
            user.id,
        )

    # ==============================================
    # TC16 - SESSION HASH STORAGE
    # ==============================================

    def test_16_session_hash_storage(self):

        self.verified_user()

        result = self.login()

        with database.database_session() as conn:

            row = conn.execute("""
                SELECT token_hash
                FROM user_sessions
            """).fetchone()

        self.assertEqual(
            row["token_hash"],
            hash_token(
                result.session_token
            ),
        )

    # ==============================================
    # TC17 - INVALID SESSION
    # ==============================================

    def test_17_invalid_session(self):

        with self.assertRaises(
            service.InvalidSessionError
        ):

            service.authenticate_session(
                generate_token()
            )

    # ==============================================
    # TC18 - EXPIRED SESSION
    # ==============================================

    def test_18_expired_session(self):

        self.verified_user()

        result = self.login()

        with database.database_session() as conn:

            conn.execute("""
                UPDATE user_sessions
                SET expires_at = ?
            """, (
                "2000-01-01T00:00:00Z",
            ))

        with self.assertRaises(
            service.InvalidSessionError
        ):

            service.authenticate_session(
                result.session_token
            )

    # ==============================================
    # TC19 - LOGOUT
    # ==============================================

    def test_19_logout(self):

        self.verified_user()

        result = self.login()

        self.assertTrue(
            service.logout_user(
                result.session_token
            )
        )

        with self.assertRaises(
            service.InvalidSessionError
        ):

            service.authenticate_session(
                result.session_token
            )

    # ==============================================
    # TC20 - DISABLED USER SESSION
    # ==============================================

    def test_20_disabled_user_session(self):

        user = self.verified_user()
        result = self.login()

        with database.database_session() as conn:

            conn.execute("""
                UPDATE users
                SET is_active = 0
                WHERE id = ?
            """, (user.id,))

        with self.assertRaises(
            service.InvalidSessionError
        ):

            service.authenticate_session(
                result.session_token
            )

    # ==============================================
    # TC21 - PASSWORD RESET
    # ==============================================

    def test_21_password_reset(self):

        self.verified_user()

        token = service.request_password_reset(
            self.EMAIL
        )

        self.assertIsNotNone(token)

        service.reset_password(
            self.reset_request(token)
        )

        result = self.login(
            self.NEW_PASSWORD
        )

        self.assertEqual(
            result.user.email,
            self.EMAIL,
        )

    # ==============================================
    # TC22 - OLD PASSWORD REJECTED
    # ==============================================

    def test_22_old_password_rejected(self):

        self.verified_user()

        token = service.request_password_reset(
            self.EMAIL
        )

        service.reset_password(
            self.reset_request(token)
        )

        with self.assertRaises(
            service.InvalidCredentialsError
        ):

            self.login(
                self.PASSWORD
            )

    # ==============================================
    # TC23 - RESET TOKEN REUSE
    # ==============================================

    def test_23_reset_token_reuse(self):

        self.verified_user()

        token = service.request_password_reset(
            self.EMAIL
        )

        service.reset_password(
            self.reset_request(token)
        )

        with self.assertRaises(
            service.InvalidAuthTokenError
        ):

            service.reset_password(
                self.reset_request(token)
            )

    # ==============================================
    # TC24 - RESET REVOKES SESSIONS
    # ==============================================

    def test_24_reset_revokes_sessions(self):

        self.verified_user()

        first = self.login()
        second = self.login()

        token = service.request_password_reset(
            self.EMAIL
        )

        service.reset_password(
            self.reset_request(token)
        )

        for session in (first, second):

            with self.assertRaises(
                service.InvalidSessionError
            ):

                service.authenticate_session(
                    session.session_token
                )

    # ==============================================
    # TC25 - UNKNOWN EMAIL RESET
    # ==============================================

    def test_25_unknown_email_reset(self):

        result = service.request_password_reset(
            "unknown@example.com"
        )

        self.assertIsNone(result)

    # ==============================================
    # TC26 - CHANGE PASSWORD
    # ==============================================

    def test_26_change_password(self):

        user = self.verified_user()
        login = self.login()

        request = ChangePasswordRequest(
            current_password=self.PASSWORD,
            new_password=self.NEW_PASSWORD,
            confirm_password=self.NEW_PASSWORD,
        )

        service.change_password(
            user.id,
            request,
        )

        with self.assertRaises(
            service.InvalidSessionError
        ):

            service.authenticate_session(
                login.session_token
            )

        new_login = self.login(
            self.NEW_PASSWORD
        )

        self.assertEqual(
            new_login.user.id,
            user.id,
        )

    # ==============================================
    # TC27 - WRONG CURRENT PASSWORD
    # ==============================================

    def test_27_wrong_current_password(self):

        user = self.verified_user()

        request = ChangePasswordRequest(
            current_password="WrongPassword2026!",
            new_password=self.NEW_PASSWORD,
            confirm_password=self.NEW_PASSWORD,
        )

        with self.assertRaises(
            service.InvalidCredentialsError
        ):

            service.change_password(
                user.id,
                request,
            )

    # ==============================================
    # TC28 - UPDATE PROFILE
    # ==============================================

    def test_28_update_profile(self):

        user = self.verified_user()

        updated = service.update_profile(
            user.id,
            UpdateProfileRequest(
                full_name="Updated Test Name"
            ),
        )

        self.assertEqual(
            updated.full_name,
            "Updated Test Name",
        )

        self.assertEqual(
            updated.role,
            "member",
        )

    # ==============================================
    # TC29 - TOKEN PURPOSE ISOLATION
    # ==============================================

    def test_29_token_purpose_isolation(self):

        result = self.register()

        with self.assertRaises(
            service.InvalidAuthTokenError
        ):

            service.reset_password(
                self.reset_request(
                    result.verification_token
                )
            )

    # ==============================================
    # TC30 - AUDIT LOG
    # ==============================================

    def test_30_audit_log(self):

        user = self.verified_user()
        login = self.login()

        service.logout_user(
            login.session_token
        )

        with database.database_session() as conn:

            rows = conn.execute("""
                SELECT action
                FROM audit_logs
                WHERE actor_id = ?
                ORDER BY id
            """, (
                user.id,
            )).fetchall()

        actions = [
            row["action"]
            for row in rows
        ]

        self.assertEqual(
            actions,
            [
                "account_registered",
                "terms_accepted",
                "password_established",
                "email_verified",
                "login_success",
                "logout",
            ],
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
