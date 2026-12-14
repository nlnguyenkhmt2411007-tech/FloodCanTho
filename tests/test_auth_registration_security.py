"""
FloodCanTho Authentication V2
Registration Security Integration Tests.

Coverage:
- Account pre-hijacking prevention.
- Email ownership and password establishment.
- Verification token lifecycle.
- Account state protection.
- Transaction atomicity.
- Concurrent registration and verification.

All tests use isolated temporary SQLite databases.
No real user accounts or email deliveries.
"""

import io
import tempfile
import unittest

from pathlib import Path
from contextlib import redirect_stdout
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from unittest.mock import patch

from backend import database
from backend import database_migrations

from backend import auth_service as service
from backend import auth_security as security

from backend.auth_schemas import (
    RegisterRequest,
    VerifyEmailRequest,
    LoginRequest,
)


# ==================================================
# 01. TEST ENVIRONMENT
# ==================================================

class TestRegistrationSecurity(unittest.TestCase):

    EMAIL = "security.member@example.com"

    OWNER_PASSWORD = "VerifiedOwnerPassword2026!"

    LEGACY_PASSWORD = "LegacyPassword2026!"

    OTHER_PASSWORD = "OtherPassword2026!"

    def setUp(self):

        temporary = tempfile.TemporaryDirectory()

        self.addCleanup(temporary.cleanup)

        root = Path(temporary.name)

        patcher = patch.multiple(
            database,
            COMMUNITY_DIR=root,
            COMMUNITY_DB_PATH=root / "auth_security.db",
            COMMUNITY_UPLOADS_DIR=root / "uploads",
        )

        patcher.start()

        self.addCleanup(patcher.stop)

        with redirect_stdout(io.StringIO()):

            database_migrations.run_migrations()


    # ==============================================
    # 02. TEST HELPERS
    # ==============================================

    def register(self, email=None):

        return service.register_user(
            RegisterRequest(
                full_name="Security Test Member",
                email=email or self.EMAIL,
                accept_terms=True,
            )
        )

    def verify(self, token, password=None):

        password = password or self.OWNER_PASSWORD

        return service.verify_email(
            VerifyEmailRequest(
                token=token,
                new_password=password,
                confirm_password=password,
            )
        )

    def login(self, password=None):

        return service.login_user(
            LoginRequest(
                email=self.EMAIL,
                password=password or self.OWNER_PASSWORD,
            )
        )

    def user_row(self, user_id):

        with database.database_session() as conn:

            return conn.execute("""
                SELECT *
                FROM users
                WHERE id = ?
            """, (user_id,)).fetchone()

    def token_row(self, token):

        with database.database_session() as conn:

            return conn.execute("""
                SELECT *
                FROM auth_tokens
                WHERE token_hash = ?
            """, (
                security.hash_token(token),
            )).fetchone()

    def count_rows(self):

        tables = (
            "users",
            "auth_identities",
            "auth_tokens",
            "user_sessions",
            "audit_logs",
        )

        with database.database_session() as conn:

            return {
                table: conn.execute(
                    f"SELECT COUNT(*) FROM {table}"
                ).fetchone()[0]
                for table in tables
            }

    def create_legacy_password(self, user_id):

        password_hash = security.hash_password(
            self.LEGACY_PASSWORD
        )

        with database.database_session() as conn:

            conn.execute("""
                UPDATE users
                SET password_hash = ?
                WHERE id = ?
            """, (
                password_hash,
                user_id,
            ))


    # ==============================================
    # 03. ACCOUNT PRE-HIJACKING PROTECTION
    # ==============================================

    def test_01_no_password_before_verification(self):

        result = self.register()

        user = self.user_row(result.user.id)

        self.assertIsNone(
            user["password_hash"]
        )

        self.assertEqual(
            user["email_verified"],
            0,
        )


    def test_02_pending_account_cannot_login(self):

        self.register()

        with self.assertRaises(
            service.InvalidCredentialsError
        ):

            self.login()

        self.assertEqual(
            self.count_rows()["user_sessions"],
            0,
        )


    def test_03_token_only_activation_rejected(self):

        result = self.register()

        with self.assertRaises(
            service.InvalidAuthTokenError
        ):

            service.verify_email(
                result.verification_token
            )

        user = self.user_row(result.user.id)

        self.assertEqual(
            user["email_verified"],
            0,
        )

        self.assertIsNone(
            user["password_hash"]
        )

        self.assertIsNone(
            self.token_row(
                result.verification_token
            )["used_at"]
        )


    def test_04_owner_establishes_password(self):

        result = self.register()

        verified = self.verify(
            result.verification_token
        )

        self.assertTrue(
            verified.email_verified
        )

        user = self.user_row(result.user.id)

        self.assertTrue(
            user["password_hash"].startswith(
                "$argon2id$"
            )
        )

        self.assertTrue(
            security.verify_password(
                self.OWNER_PASSWORD,
                user["password_hash"],
            )
        )

        login = self.login()

        self.assertEqual(
            login.user.id,
            result.user.id,
        )


    def test_05_legacy_password_replaced(self):

        result = self.register()

        self.create_legacy_password(
            result.user.id
        )

        self.verify(
            result.verification_token
        )

        user = self.user_row(result.user.id)

        self.assertFalse(
            security.verify_password(
                self.LEGACY_PASSWORD,
                user["password_hash"],
            )
        )

        self.assertTrue(
            security.verify_password(
                self.OWNER_PASSWORD,
                user["password_hash"],
            )
        )


    def test_06_legacy_password_cannot_login(self):

        result = self.register()

        self.create_legacy_password(
            result.user.id
        )

        with self.assertRaises(
            service.EmailNotVerifiedError
        ):

            self.login(
                self.LEGACY_PASSWORD
            )

        self.verify(
            result.verification_token
        )

        with self.assertRaises(
            service.InvalidCredentialsError
        ):

            self.login(
                self.LEGACY_PASSWORD
            )

        self.assertEqual(
            self.login().user.id,
            result.user.id,
        )


    # ==============================================
    # 04. VERIFICATION TOKEN SECURITY
    # ==============================================

    def test_07_token_replay_rejected(self):

        result = self.register()

        self.verify(
            result.verification_token
        )

        with self.assertRaises(
            service.InvalidAuthTokenError
        ):

            self.verify(
                result.verification_token,
                self.OTHER_PASSWORD,
            )

        self.assertEqual(
            self.login().user.id,
            result.user.id,
        )


    def test_08_expired_token_rejected(self):

        result = self.register()

        with database.database_session() as conn:

            conn.execute("""
                UPDATE auth_tokens
                SET expires_at = ?
                WHERE user_id = ?
            """, (
                "2000-01-01T00:00:00Z",
                result.user.id,
            ))

        with self.assertRaises(
            service.InvalidAuthTokenError
        ):

            self.verify(
                result.verification_token
            )

        user = self.user_row(result.user.id)

        self.assertEqual(
            user["email_verified"],
            0,
        )

        self.assertIsNone(
            user["password_hash"]
        )


    def test_09_resend_invalidates_old_token(self):

        result = self.register()

        new_token = service.resend_verification(
            self.EMAIL
        )

        self.assertIsNotNone(new_token)

        self.assertNotEqual(
            result.verification_token,
            new_token,
        )

        with self.assertRaises(
            service.InvalidAuthTokenError
        ):

            self.verify(
                result.verification_token
            )

        self.assertTrue(
            self.verify(new_token).email_verified
        )


    def test_10_unknown_token_has_no_side_effects(self):

        result = self.register()

        before = self.count_rows()

        with self.assertRaises(
            service.InvalidAuthTokenError
        ):

            self.verify(
                security.generate_token()
            )

        self.assertEqual(
            before,
            self.count_rows(),
        )

        self.assertIsNone(
            self.user_row(
                result.user.id
            )["password_hash"]
        )


    def test_11_pending_account_cannot_reset_password(self):

        self.register()

        token = service.request_password_reset(
            self.EMAIL
        )

        self.assertIsNone(token)


    # ==============================================
    # 05. ACCOUNT STATE PROTECTION
    # ==============================================

    def test_12_disabled_account_rejected(self):

        result = self.register()

        with database.database_session() as conn:

            conn.execute("""
                UPDATE users
                SET is_active = 0
                WHERE id = ?
            """, (result.user.id,))

        with self.assertRaises(
            service.InvalidAuthTokenError
        ):

            self.verify(
                result.verification_token
            )

        self.assertIsNone(
            self.user_row(
                result.user.id
            )["password_hash"]
        )


    def test_13_privileged_account_rejected(self):

        result = self.register()

        for role in ("moderator", "super_admin"):

            with self.subTest(role=role):

                with database.database_session() as conn:

                    conn.execute("""
                        UPDATE users
                        SET role = ?
                        WHERE id = ?
                    """, (
                        role,
                        result.user.id,
                    ))

                with self.assertRaises(
                    service.InvalidAuthTokenError
                ):

                    self.verify(
                        result.verification_token
                    )


    def test_14_google_linked_account_rejected(self):

        result = self.register()

        with database.database_session() as conn:

            conn.execute("""
                INSERT INTO auth_identities (
                    user_id,
                    provider,
                    provider_subject,
                    provider_email
                )
                VALUES (?, 'google', ?, ?)
            """, (
                result.user.id,
                "synthetic-google-subject",
                self.EMAIL,
            ))

        with self.assertRaises(
            service.InvalidAuthTokenError
        ):

            self.verify(
                result.verification_token
            )

        self.assertIsNone(
            self.user_row(
                result.user.id
            )["password_hash"]
        )


    def test_15_verified_account_cannot_reactivate(self):

        result = self.register()

        self.verify(
            result.verification_token
        )

        with database.database_session() as conn:

            conn.execute("BEGIN IMMEDIATE")

            unexpected_token = (
                service._issue_auth_token(
                    conn,
                    result.user.id,
                    "email_verification",
                )
            )

        with self.assertRaises(
            service.InvalidAuthTokenError
        ):

            self.verify(
                unexpected_token,
                self.OTHER_PASSWORD,
            )

        self.assertEqual(
            self.login().user.id,
            result.user.id,
        )


    # ==============================================
    # 06. TRANSACTION SECURITY
    # ==============================================

    def test_16_activation_revokes_legacy_sessions(self):

        result = self.register()

        with database.database_session() as conn:

            conn.execute("BEGIN IMMEDIATE")

            legacy_session, _ = service._create_session(
                conn,
                result.user.id,
                "member",
                False,
            )

        self.verify(
            result.verification_token
        )

        with self.assertRaises(
            service.InvalidSessionError
        ):

            service.authenticate_session(
                legacy_session
            )

        with database.database_session() as conn:

            session = conn.execute("""
                SELECT revoked_at
                FROM user_sessions
                WHERE token_hash = ?
            """, (
                security.hash_token(
                    legacy_session
                ),
            )).fetchone()

        self.assertIsNotNone(
            session["revoked_at"]
        )


    def test_17_activation_transaction_rollback(self):

        result = self.register()

        before = self.count_rows()

        with patch.object(
            service,
            "_write_audit_log",
            side_effect=RuntimeError(
                "Simulated audit failure"
            ),
        ):

            with self.assertRaises(RuntimeError):

                self.verify(
                    result.verification_token
                )

        user = self.user_row(result.user.id)

        self.assertEqual(
            user["email_verified"],
            0,
        )

        self.assertIsNone(
            user["password_hash"]
        )

        self.assertIsNone(
            self.token_row(
                result.verification_token
            )["used_at"]
        )

        self.assertEqual(
            before,
            self.count_rows(),
        )

        verified = self.verify(
            result.verification_token
        )

        self.assertTrue(
            verified.email_verified
        )


    # ==============================================
    # 07. CONCURRENCY SECURITY
    # ==============================================

    def test_18_concurrent_same_token(self):

        result = self.register()

        token = result.verification_token

        workers = 2

        barrier = Barrier(workers)

        original_hash = service.hash_password

        passwords = (
            self.OWNER_PASSWORD,
            self.OTHER_PASSWORD,
        )

        def synchronized_hash(password):

            barrier.wait(timeout=20)

            return original_hash(password)

        def attempt(password):

            try:

                self.verify(token, password)

                return ("success", password)

            except service.InvalidAuthTokenError:

                return ("rejected", password)

        with patch.object(
            service,
            "hash_password",
            side_effect=synchronized_hash,
        ):

            with ThreadPoolExecutor(
                max_workers=workers
            ) as executor:

                futures = [
                    executor.submit(attempt, password)
                    for password in passwords
                ]

                results = [
                    future.result(timeout=60)
                    for future in futures
                ]

        successful = [
            password
            for status, password in results
            if status == "success"
        ]

        rejected = [
            password
            for status, password in results
            if status == "rejected"
        ]

        self.assertEqual(len(successful), 1)

        self.assertEqual(len(rejected), 1)

        user = self.user_row(result.user.id)

        self.assertEqual(
            user["email_verified"],
            1,
        )

        self.assertTrue(
            security.verify_password(
                successful[0],
                user["password_hash"],
            )
        )

        self.assertFalse(
            security.verify_password(
                rejected[0],
                user["password_hash"],
            )
        )

        self.assertIsNotNone(
            self.token_row(token)["used_at"]
        )

        with database.database_session() as conn:

            activations = conn.execute("""
                SELECT COUNT(*)
                FROM audit_logs
                WHERE actor_id = ?
                  AND action = 'email_verified'
            """, (result.user.id,)).fetchone()[0]

        self.assertEqual(activations, 1)


    def test_19_resend_during_password_hashing(self):

        result = self.register()

        old_token = result.verification_token

        hash_started = Event()

        allow_hash = Event()

        original_hash = service.hash_password

        def delayed_hash(password):

            hash_started.set()

            if not allow_hash.wait(timeout=20):

                raise TimeoutError(
                    "Verification synchronization failed"
                )

            return original_hash(password)

        with patch.object(
            service,
            "hash_password",
            side_effect=delayed_hash,
        ):

            with ThreadPoolExecutor(
                max_workers=1
            ) as executor:

                future = executor.submit(
                    self.verify,
                    old_token,
                )

                try:

                    self.assertTrue(
                        hash_started.wait(timeout=20)
                    )

                    new_token = (
                        service.resend_verification(
                            self.EMAIL
                        )
                    )

                    self.assertIsNotNone(new_token)

                    self.assertNotEqual(
                        old_token,
                        new_token,
                    )

                finally:

                    allow_hash.set()

                with self.assertRaises(
                    service.InvalidAuthTokenError
                ):

                    future.result(timeout=60)

        user = self.user_row(result.user.id)

        self.assertEqual(
            user["email_verified"],
            0,
        )

        self.assertIsNone(
            user["password_hash"]
        )

        self.assertTrue(
            self.verify(new_token).email_verified
        )


    def test_20_concurrent_duplicate_registration(self):

        workers = 4

        barrier = Barrier(workers)

        def attempt():

            barrier.wait(timeout=20)

            try:

                self.register()

                return "success"

            except service.DuplicateEmailError:

                return "duplicate"

        with ThreadPoolExecutor(
            max_workers=workers
        ) as executor:

            futures = [
                executor.submit(attempt)
                for _ in range(workers)
            ]

            results = [
                future.result(timeout=60)
                for future in futures
            ]

        self.assertEqual(
            results.count("success"),
            1,
        )

        self.assertEqual(
            results.count("duplicate"),
            workers - 1,
        )

        counts = self.count_rows()

        self.assertEqual(counts["users"], 1)

        self.assertEqual(counts["auth_tokens"], 1)

        self.assertEqual(counts["user_sessions"], 0)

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


# ==================================================
# 08. MAIN
# ==================================================

if __name__ == "__main__":

    unittest.main(verbosity=2)
