"""
FloodCanTho Google Account Service V1 - Unit Tests.

Coverage:
- Google account registration and login.
- Terms acceptance.
- Google Subject identity management.
- Account collision protection.
- Account status and role enforcement.
- Session expiration and token security.
- Audit logs.
- Transaction rollback.
- Concurrent account registration.

All tests use isolated SQLite databases.
No real Google authentication is performed.
"""

import sqlite3
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from backend import database
from backend import database_migrations as migration_v1
from backend import database_migrations_v2 as migration_v2

from backend import auth_service
from backend import auth_security
from backend import google_account_service as service

from backend.google_auth_service import (
    GoogleIdentity,
    InvalidGoogleCredentialError,
    GoogleAuthUnavailableError,
)

from backend.google_challenge_service import (
    UsedGoogleChallengeError,
)


# ==================================================
# 01. TEST CONFIGURATION
# ==================================================

TEST_IDENTITY = GoogleIdentity(
    subject="123456789012345678901",
    email="google.test@gmail.com",
    full_name="Google Test Member",
    email_verified=True,
    avatar_url="https://lh3.googleusercontent.com/test",
)

TEST_CREDENTIAL = "test.header.signature"

TEST_NONCE = "A" * 43

TEST_BROWSER_BINDING = "B" * 43

FIXED_NOW = datetime(
    2026, 12, 12,
    9, 0, 0,
    tzinfo=timezone.utc,
)


# ==================================================
# 02. BASE TEST CASE
# ==================================================

class GoogleAccountTestCase(unittest.TestCase):

    def setUp(self):

        self.directory = TemporaryDirectory()

        self.addCleanup(
            self.directory.cleanup
        )

        self.database_path = (
            Path(self.directory.name)
            / "google_account_test.sqlite3"
        )

        patches = [

            patch.object(
                database,
                "database_session",
                self.database_session,
            ),

            patch.object(
                migration_v1,
                "database_session",
                self.database_session,
            ),

            patch.object(
                migration_v1,
                "initialize_database",
                self.initialize_database,
            ),

            patch.object(
                migration_v2,
                "database_session",
                self.database_session,
            ),

            patch.object(
                auth_service,
                "database_session",
                self.database_session,
            ),

            patch.object(
                service,
                "database_session",
                self.database_session,
            ),

            patch.object(
                service,
                "verify_google_login_challenge",
                return_value=TEST_IDENTITY,
            ),

            patch.object(
                auth_security,
                "utc_now",
                return_value=FIXED_NOW,
            ),

        ]

        self.mocks = []

        for patcher in patches:

            mock = patcher.start()

            self.mocks.append(mock)

            self.addCleanup(patcher.stop)

        self.verifier = self.mocks[6]

        migration_v2.run_all_migrations()

    @contextmanager
    def database_session(self):

        connection = sqlite3.connect(
            self.database_path,
            timeout=30,
        )

        connection.row_factory = sqlite3.Row

        connection.execute(
            "PRAGMA foreign_keys = ON"
        )

        connection.execute(
            "PRAGMA busy_timeout = 30000"
        )

        try:

            yield connection

            connection.commit()

        except Exception:

            connection.rollback()

            raise

        finally:

            connection.close()

    def initialize_database(self):

        with self.database_session() as connection:

            connection.executescript(
                database.SCHEMA_SQL
            )

    def login(self, **kwargs):

        arguments = {
            "credential": TEST_CREDENTIAL,
            "nonce": TEST_NONCE,
            "browser_binding": TEST_BROWSER_BINDING,
        }

        arguments.update(kwargs)

        return service.login_with_google(
            **arguments
        )

    def register(self):

        return self.login(
            accept_terms=True
        )

    def get_user(self, user_id):

        with self.database_session() as connection:

            return connection.execute("""
                SELECT *
                FROM users
                WHERE id = ?
            """, (
                user_id,
            )).fetchone()

    def counts(self):

        tables = (
            "users",
            "auth_identities",
            "user_sessions",
            "audit_logs",
        )

        with self.database_session() as connection:

            return {
                table: connection.execute(
                    f"SELECT COUNT(*) FROM {table}"
                ).fetchone()[0]

                for table in tables
            }

    def set_user_state(
        self,
        user_id,
        *,
        is_active=1,
        email_verified=1,
        role="member",
    ):

        with self.database_session() as connection:

            connection.execute("""
                UPDATE users

                SET is_active = ?,
                    email_verified = ?,
                    role = ?

                WHERE id = ?
            """, (
                is_active,
                email_verified,
                role,
                user_id,
            ))

    def insert_local_user(
        self,
        email,
        email_verified=1,
    ):

        with self.database_session() as connection:

            return connection.execute("""
                INSERT INTO users (
                    full_name,
                    email,
                    password_hash,
                    role,
                    email_verified,
                    is_active
                )
                VALUES (?, ?, ?, 'member', ?, 1)
            """, (
                "Local Test Member",
                email,
                "test-placeholder-not-a-real-hash",
                email_verified,
            )).lastrowid


# ==================================================
# 03. GOOGLE ACCOUNT REGISTRATION - 6 TESTS
# ==================================================

class TestGoogleRegistration(GoogleAccountTestCase):

    def test_01_register_new_account(self):

        result = self.register()

        self.assertTrue(
            result.account_created
        )

        self.assertEqual(
            result.user.email,
            TEST_IDENTITY.email,
        )

        self.assertEqual(
            result.user.full_name,
            TEST_IDENTITY.full_name,
        )

        self.assertTrue(
            result.user.email_verified
        )

        self.assertTrue(
            result.user.is_active
        )

    def test_02_terms_required(self):

        before = self.counts()

        with self.assertRaises(
            service.GoogleTermsRequiredError
        ):

            self.login()

        self.assertEqual(
            before,
            self.counts(),
        )

    def test_03_default_member_role(self):

        result = self.register()

        self.assertEqual(
            result.user.role,
            "member",
        )

    def test_04_no_local_password(self):

        result = self.register()

        user = self.get_user(
            result.user.id
        )

        self.assertIsNone(
            user["password_hash"]
        )

    def test_05_google_subject_linked(self):

        result = self.register()

        with self.database_session() as connection:

            linked = connection.execute("""
                SELECT *
                FROM auth_identities
                WHERE user_id = ?
            """, (
                result.user.id,
            )).fetchone()

            self.assertEqual(
                linked["provider"],
                "google",
            )

            self.assertEqual(
                linked["provider_subject"],
                TEST_IDENTITY.subject,
            )

            self.assertEqual(
                linked["provider_email"],
                TEST_IDENTITY.email,
            )

    def test_06_google_avatar_preserved(self):

        result = self.register()

        self.assertEqual(
            result.user.avatar_url,
            TEST_IDENTITY.avatar_url,
        )


# ==================================================
# 04. EXISTING ACCOUNT LOGIN - 5 TESTS
# ==================================================

class TestExistingGoogleAccount(GoogleAccountTestCase):

    def test_07_existing_account_login(self):

        first = self.register()

        second = self.login()

        self.assertFalse(
            second.account_created
        )

        self.assertEqual(
            first.user.id,
            second.user.id,
        )

    def test_08_duplicate_account_prevented(self):

        self.register()

        for _ in range(5):

            self.login()

        counts = self.counts()

        self.assertEqual(
            counts["users"],
            1,
        )

        self.assertEqual(
            counts["auth_identities"],
            1,
        )

        self.assertEqual(
            counts["user_sessions"],
            6,
        )

    def test_09_independent_sessions(self):

        first = self.register()

        second = self.login()

        self.assertNotEqual(
            first.session_token,
            second.session_token,
        )

    def test_10_provider_email_changed(self):

        first = self.register()

        new_email = (
            "changed.google.test@gmail.com"
        )

        self.verifier.return_value = replace(
            TEST_IDENTITY,
            email=new_email,
        )

        second = self.login()

        self.assertEqual(
            second.user.id,
            first.user.id,
        )

        self.assertEqual(
            second.user.email,
            TEST_IDENTITY.email,
        )

        with self.database_session() as connection:

            row = connection.execute("""
                SELECT provider_email
                FROM auth_identities
                WHERE user_id = ?
            """, (
                first.user.id,
            )).fetchone()

            self.assertEqual(
                row["provider_email"],
                new_email,
            )

    def test_11_profile_not_overwritten(self):

        first = self.register()

        with self.database_session() as connection:

            connection.execute("""
                UPDATE users
                SET full_name = ?
                WHERE id = ?
            """, (
                "Custom FloodCanTho Name",
                first.user.id,
            ))

        self.verifier.return_value = replace(
            TEST_IDENTITY,
            full_name="Changed Google Name",
        )

        second = self.login()

        self.assertEqual(
            second.user.full_name,
            "Custom FloodCanTho Name",
        )


# ==================================================
# 05. ACCOUNT COLLISION AND STATUS - 6 TESTS
# ==================================================

class TestGoogleAccountProtection(GoogleAccountTestCase):

    def test_12_different_subject_same_email(self):

        self.register()

        self.verifier.return_value = replace(
            TEST_IDENTITY,
            subject="987654321",
        )

        before = self.counts()

        with self.assertRaises(
            service.GoogleAccountConflictError
        ):

            self.register()

        self.assertEqual(
            before,
            self.counts(),
        )

    def test_13_verified_local_account_collision(self):

        self.insert_local_user(
            TEST_IDENTITY.email,
            email_verified=1,
        )

        before = self.counts()

        with self.assertRaises(
            service.GoogleAccountConflictError
        ):

            self.register()

        self.assertEqual(
            before,
            self.counts(),
        )

    def test_14_unverified_local_account_collision(self):

        self.insert_local_user(
            TEST_IDENTITY.email,
            email_verified=0,
        )

        before = self.counts()

        with self.assertRaises(
            service.GoogleAccountConflictError
        ):

            self.register()

        self.assertEqual(
            before,
            self.counts(),
        )

    def test_15_disabled_account_rejected(self):

        result = self.register()

        self.set_user_state(
            result.user.id,
            is_active=0,
        )

        before = self.counts()

        with self.assertRaises(
            auth_service.AccountDisabledError
        ):

            self.login()

        self.assertEqual(
            before,
            self.counts(),
        )

    def test_16_unverified_account_rejected(self):

        result = self.register()

        self.set_user_state(
            result.user.id,
            email_verified=0,
        )

        with self.assertRaises(
            auth_service.EmailNotVerifiedError
        ):

            self.login()

    def test_17_unverified_google_identity_rejected(self):

        self.verifier.return_value = replace(
            TEST_IDENTITY,
            email_verified=False,
        )

        before = self.counts()

        with self.assertRaises(
            service.InvalidGoogleIdentityError
        ):

            self.register()

        self.assertEqual(
            before,
            self.counts(),
        )


# ==================================================
# 06. SESSION SECURITY - 6 TESTS
# ==================================================

class TestGoogleSessionSecurity(GoogleAccountTestCase):

    def test_18_session_hash_storage(self):

        result = self.register()

        expected_hash = auth_security.hash_token(
            result.session_token
        )

        with self.database_session() as connection:

            row = connection.execute("""
                SELECT *
                FROM user_sessions
                WHERE user_id = ?
            """, (
                result.user.id,
            )).fetchone()

            self.assertEqual(
                row["token_hash"],
                expected_hash,
            )

            self.assertNotIn(
                result.session_token,
                tuple(row),
            )

    def test_19_session_token_hidden_from_repr(self):

        result = self.register()

        self.assertNotIn(
            result.session_token,
            repr(result),
        )

    def test_20_session_authentication(self):

        result = self.register()

        authenticated = (
            auth_service.authenticate_session(
                result.session_token
            )
        )

        self.assertEqual(
            authenticated.id,
            result.user.id,
        )

    def test_21_standard_session_duration(self):

        result = self.register()

        self.assertEqual(
            result.expires_at,
            auth_security.format_utc(
                FIXED_NOW + timedelta(hours=24)
            ),
        )

    def test_22_remember_me_duration(self):

        result = self.login(
            accept_terms=True,
            remember_me=True,
        )

        self.assertEqual(
            result.expires_at,
            auth_security.format_utc(
                FIXED_NOW + timedelta(days=30)
            ),
        )

    def test_23_privileged_session_duration(self):

        result = self.register()

        for role in (
            "moderator",
            "super_admin",
        ):

            with self.subTest(role=role):

                self.set_user_state(
                    result.user.id,
                    role=role,
                )

                privileged = self.login(
                    remember_me=True
                )

                self.assertEqual(
                    privileged.user.role,
                    role,
                )

                self.assertEqual(
                    privileged.expires_at,
                    auth_security.format_utc(
                        FIXED_NOW
                        + timedelta(hours=8)
                    ),
                )


# ==================================================
# 07. VERIFICATION AND TRANSACTIONS - 5 TESTS
# ==================================================

class TestGoogleAccountTransactions(
    GoogleAccountTestCase
):

    def test_24_audit_logs(self):

        result = self.register()

        with self.database_session() as connection:

            actions = [
                row["action"]
                for row in connection.execute("""
                    SELECT action
                    FROM audit_logs
                    WHERE actor_id = ?
                    ORDER BY id
                """, (
                    result.user.id,
                )).fetchall()
            ]

            self.assertEqual(
                actions,
                [
                    "google_account_registered",
                    "terms_accepted",
                    "google_login_success",
                ],
            )

    def test_25_invalid_credential(self):

        self.verifier.side_effect = (
            InvalidGoogleCredentialError(
                "Invalid credential"
            )
        )

        before = self.counts()

        with self.assertRaises(
            InvalidGoogleCredentialError
        ):

            self.register()

        self.assertEqual(
            before,
            self.counts(),
        )

    def test_26_google_unavailable(self):

        self.verifier.side_effect = (
            GoogleAuthUnavailableError(
                "Google unavailable"
            )
        )

        before = self.counts()

        with self.assertRaises(
            GoogleAuthUnavailableError
        ):

            self.register()

        self.assertEqual(
            before,
            self.counts(),
        )

    def test_27_used_challenge_rejected(self):

        self.verifier.side_effect = (
            UsedGoogleChallengeError(
                "Challenge already used"
            )
        )

        before = self.counts()

        with self.assertRaises(
            UsedGoogleChallengeError
        ):

            self.register()

        self.assertEqual(
            before,
            self.counts(),
        )

    def test_28_transaction_rollback(self):

        before = self.counts()

        with patch.object(
            service,
            "_create_session",
            side_effect=RuntimeError(
                "Simulated session failure"
            ),
        ):

            with self.assertRaises(
                RuntimeError
            ):

                self.register()

        self.assertEqual(
            before,
            self.counts(),
        )

        result = self.register()

        self.assertTrue(
            result.account_created
        )


# ==================================================
# 08. CONCURRENT REGISTRATION - 2 TESTS
# ==================================================

class TestConcurrentGoogleAccounts(
    GoogleAccountTestCase
):

    def test_29_concurrent_same_subject(self):

        workers = 6

        barrier = Barrier(workers)

        def attempt():

            barrier.wait(timeout=15)

            return (
                service._authenticate_verified_google_identity(
                    TEST_IDENTITY,
                    accept_terms=True,
                )
            )

        with ThreadPoolExecutor(
            max_workers=workers
        ) as executor:

            futures = [
                executor.submit(attempt)
                for _ in range(workers)
            ]

            results = [
                future.result(timeout=45)
                for future in futures
            ]

        self.assertEqual(
            len({
                result.user.id
                for result in results
            }),
            1,
        )

        self.assertEqual(
            sum(
                result.account_created
                for result in results
            ),
            1,
        )

        self.assertEqual(
            len({
                result.session_token
                for result in results
            }),
            workers,
        )

        counts = self.counts()

        self.assertEqual(
            counts["users"],
            1,
        )

        self.assertEqual(
            counts["auth_identities"],
            1,
        )

        self.assertEqual(
            counts["user_sessions"],
            workers,
        )

    def test_30_concurrent_email_collision(self):

        workers = 4

        barrier = Barrier(workers)

        identities = [
            replace(
                TEST_IDENTITY,
                subject=f"google-subject-{index}",
            )
            for index in range(workers)
        ]

        def attempt(identity):

            barrier.wait(timeout=15)

            try:

                service._authenticate_verified_google_identity(
                    identity,
                    accept_terms=True,
                )

                return "success"

            except service.GoogleAccountConflictError:

                return "conflict"

        with ThreadPoolExecutor(
            max_workers=workers
        ) as executor:

            futures = [
                executor.submit(
                    attempt,
                    identity,
                )
                for identity in identities
            ]

            results = [
                future.result(timeout=45)
                for future in futures
            ]

        self.assertEqual(
            results.count("success"),
            1,
        )

        self.assertEqual(
            results.count("conflict"),
            workers - 1,
        )

        counts = self.counts()

        self.assertEqual(
            counts["users"],
            1,
        )

        self.assertEqual(
            counts["auth_identities"],
            1,
        )

        self.assertEqual(
            counts["user_sessions"],
            1,
        )

        with self.database_session() as connection:

            self.assertEqual(
                connection.execute(
                    "PRAGMA integrity_check"
                ).fetchone()[0],
                "ok",
            )

            self.assertFalse(
                connection.execute(
                    "PRAGMA foreign_key_check"
                ).fetchall()
            )


# ==================================================
# 09. MAIN
# ==================================================

if __name__ == "__main__":

    unittest.main(verbosity=2)
