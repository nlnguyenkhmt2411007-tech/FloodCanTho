"""
FloodCanTho Google Challenge Service V1 - Unit Tests.

Coverage:
- Secure challenge creation.
- SHA-256 storage.
- Browser binding.
- Challenge expiration.
- Atomic challenge consumption.
- Google credential verification.
- Expired challenge cleanup.
- Concurrent replay protection.

All tests use isolated SQLite databases.
No real Google authentication is performed.
"""

import hashlib
import sqlite3
import unittest

from pathlib import Path
from datetime import datetime, timedelta, timezone
from tempfile import TemporaryDirectory
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from backend import google_challenge_service as service
from backend import database_migrations_v2 as migration

from backend.google_auth_service import (
    GoogleIdentity,
    GoogleAuthDisabledError,
    InvalidGoogleCredentialError,
    GoogleAuthUnavailableError,
)


# ==================================================
# 01. TEST CONFIGURATION
# ==================================================

FIXED_NOW = datetime(
    2026, 12, 12,
    9, 0, 0,
    tzinfo=timezone.utc,
)

TEST_CREDENTIAL = "test.header.signature"

TEST_IDENTITY = GoogleIdentity(
    subject="123456789012345678901",
    email="member@gmail.com",
    full_name="Test Member",
    email_verified=True,
)


# ==================================================
# 02. BASE TEST CASE
# ==================================================

class ChallengeTestCase(unittest.TestCase):

    def setUp(self):

        self.directory = TemporaryDirectory()

        self.addCleanup(
            self.directory.cleanup
        )

        self.database_path = (
            Path(self.directory.name)
            / "challenge_test.sqlite3"
        )

        with self.database_session() as connection:

            connection.execute(
                migration.CREATE_GOOGLE_AUTH_CHALLENGES
            )

            for statement in migration.INDEX_STATEMENTS:

                connection.execute(statement)

        patches = [
            patch.object(
                service,
                "database_session",
                self.database_session,
            ),

            patch.object(
                service,
                "load_google_auth_settings",
            ),

            patch.object(
                service,
                "utc_now",
                return_value=FIXED_NOW,
            ),

            patch.object(
                service,
                "verify_google_credential",
                return_value=TEST_IDENTITY,
            ),
        ]

        self.mocks = []

        for patcher in patches:

            mock = patcher.start()

            self.mocks.append(mock)

            self.addCleanup(patcher.stop)

        self.settings_loader = self.mocks[1]

        self.clock = self.mocks[2]

        self.verifier = self.mocks[3]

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

    def create_challenge(self):

        return service.create_google_challenge()

    def get_challenge_row(self, challenge):

        nonce_hash = service.hash_challenge_value(
            challenge.nonce
        )

        with self.database_session() as connection:

            return connection.execute("""
                SELECT *
                FROM google_auth_challenges
                WHERE nonce_hash = ?
            """, (
                nonce_hash,
            )).fetchone()

    def count_challenges(self):

        with self.database_session() as connection:

            return connection.execute("""
                SELECT COUNT(*)
                FROM google_auth_challenges
            """).fetchone()[0]

    def consume(self, challenge):

        return service.consume_google_challenge(
            challenge.nonce,
            challenge.browser_binding,
        )

    def validate(self, challenge):

        return service.validate_google_challenge(
            challenge.nonce,
            challenge.browser_binding,
        )

    def login(self, challenge):

        return service.verify_google_login_challenge(
            credential=TEST_CREDENTIAL,
            nonce=challenge.nonce,
            browser_binding=challenge.browser_binding,
        )


# ==================================================
# 03. CHALLENGE CREATION - 6 TESTS
# ==================================================

class TestChallengeCreation(ChallengeTestCase):

    def test_01_create_challenge(self):

        challenge = self.create_challenge()

        self.assertEqual(
            len(challenge.nonce),
            43,
        )

        self.assertEqual(
            len(challenge.browser_binding),
            43,
        )

        self.assertEqual(
            self.count_challenges(),
            1,
        )

    def test_02_unique_challenges(self):

        challenges = [
            self.create_challenge()
            for _ in range(20)
        ]

        nonces = {
            challenge.nonce
            for challenge in challenges
        }

        bindings = {
            challenge.browser_binding
            for challenge in challenges
        }

        self.assertEqual(len(nonces), 20)

        self.assertEqual(len(bindings), 20)

    def test_03_hash_only_storage(self):

        challenge = self.create_challenge()

        row = self.get_challenge_row(
            challenge
        )

        expected_nonce_hash = hashlib.sha256(
            challenge.nonce.encode("utf-8")
        ).hexdigest()

        expected_binding_hash = hashlib.sha256(
            challenge.browser_binding.encode("utf-8")
        ).hexdigest()

        self.assertEqual(
            row["nonce_hash"],
            expected_nonce_hash,
        )

        self.assertEqual(
            row["browser_binding_hash"],
            expected_binding_hash,
        )

        self.assertNotIn(
            challenge.nonce,
            tuple(row),
        )

        self.assertNotIn(
            challenge.browser_binding,
            tuple(row),
        )

    def test_04_secrets_hidden_from_repr(self):

        challenge = self.create_challenge()

        self.assertNotIn(
            challenge.nonce,
            repr(challenge),
        )

        self.assertNotIn(
            challenge.browser_binding,
            repr(challenge),
        )

    def test_05_five_minute_expiration(self):

        challenge = self.create_challenge()

        created = service.parse_utc(
            challenge.created_at
        )

        expires = service.parse_utc(
            challenge.expires_at
        )

        self.assertEqual(
            (expires - created).total_seconds(),
            300,
        )

    def test_06_google_auth_disabled(self):

        self.settings_loader.side_effect = (
            GoogleAuthDisabledError(
                "Google authentication disabled"
            )
        )

        with self.assertRaises(
            GoogleAuthDisabledError
        ):

            self.create_challenge()

        self.assertEqual(
            self.count_challenges(),
            0,
        )


# ==================================================
# 04. INPUT AND TIME VALIDATION - 6 TESTS
# ==================================================

class TestChallengeInput(ChallengeTestCase):

    def test_07_invalid_nonce_format(self):

        for value in (
            None,
            "",
            "A" * 42,
            "A" * 44,
            "!" * 43,
        ):

            with self.subTest(value=value):

                with self.assertRaises(
                    service.InvalidGoogleChallengeError
                ):

                    service.validate_nonce_format(
                        value
                    )

    def test_08_invalid_browser_binding(self):

        for value in (
            None,
            "",
            "B" * 42,
            "B" * 44,
            "!" * 43,
        ):

            with self.subTest(value=value):

                with self.assertRaises(
                    service.GoogleBrowserBindingError
                ):

                    service.validate_browser_binding_format(
                        value
                    )

    def test_09_sha256_hash(self):

        value = "A" * 43

        result = service.hash_challenge_value(
            value
        )

        self.assertEqual(
            result,
            hashlib.sha256(
                value.encode("utf-8")
            ).hexdigest(),
        )

        self.assertRegex(
            result,
            r"^[0-9a-f]{64}$",
        )

    def test_10_invalid_hash_input(self):

        with self.assertRaises(
            service.InvalidGoogleChallengeError
        ):

            service.hash_challenge_value(
                "invalid"
            )

    def test_11_utc_timestamp_roundtrip(self):

        formatted = service.format_utc(
            FIXED_NOW
        )

        self.assertEqual(
            service.parse_utc(formatted),
            FIXED_NOW,
        )

    def test_12_invalid_timestamp(self):

        for value in (
            None,
            "",
            "invalid",
            "2026-99-99T00:00:00Z",
            "2026-12-12T09:00:00",
        ):

            with self.subTest(value=value):

                with self.assertRaises(
                    service.InvalidGoogleChallengeError
                ):

                    service.parse_utc(value)


# ==================================================
# 05. CHALLENGE VALIDATION - 7 TESTS
# ==================================================

class TestChallengeValidation(ChallengeTestCase):

    def test_13_valid_challenge(self):

        challenge = self.create_challenge()

        state = self.validate(challenge)

        self.assertGreater(
            state.challenge_id,
            0,
        )

    def test_14_unknown_challenge(self):

        challenge = self.create_challenge()

        with self.assertRaises(
            service.InvalidGoogleChallengeError
        ):

            service.validate_google_challenge(
                service.generate_google_nonce(),
                challenge.browser_binding,
            )

    def test_15_wrong_browser_binding(self):

        challenge = self.create_challenge()

        with self.assertRaises(
            service.GoogleBrowserBindingError
        ):

            service.validate_google_challenge(
                challenge.nonce,
                service.generate_browser_binding(),
            )

    def test_16_expiration_boundary(self):

        challenge = self.create_challenge()

        self.clock.return_value = (
            FIXED_NOW + timedelta(minutes=5)
        )

        with self.assertRaises(
            service.ExpiredGoogleChallengeError
        ):

            self.validate(challenge)

    def test_17_valid_before_expiration(self):

        challenge = self.create_challenge()

        self.clock.return_value = (
            FIXED_NOW + timedelta(seconds=299)
        )

        self.validate(challenge)

    def test_18_future_creation_rejected(self):

        challenge = self.create_challenge()

        self.clock.return_value = (
            FIXED_NOW - timedelta(seconds=1)
        )

        with self.assertRaises(
            service.InvalidGoogleChallengeError
        ):

            self.validate(challenge)

    def test_19_invalid_stored_expiration(self):

        challenge = self.create_challenge()

        incorrect_expiration = service.format_utc(
            FIXED_NOW + timedelta(minutes=10)
        )

        with self.database_session() as connection:

            connection.execute("""
                UPDATE google_auth_challenges
                SET expires_at = ?
            """, (
                incorrect_expiration,
            ))

        with self.assertRaises(
            service.InvalidGoogleChallengeError
        ):

            self.validate(challenge)


# ==================================================
# 06. CHALLENGE CONSUMPTION - 4 TESTS
# ==================================================

class TestChallengeConsumption(ChallengeTestCase):

    def test_20_consume_challenge(self):

        challenge = self.create_challenge()

        self.consume(challenge)

        row = self.get_challenge_row(
            challenge
        )

        self.assertEqual(
            row["used_at"],
            service.format_utc(FIXED_NOW),
        )

    def test_21_reuse_rejected(self):

        challenge = self.create_challenge()

        self.consume(challenge)

        with self.assertRaises(
            service.UsedGoogleChallengeError
        ):

            self.consume(challenge)

    def test_22_expired_consumption_rejected(self):

        challenge = self.create_challenge()

        self.clock.return_value = (
            FIXED_NOW + timedelta(minutes=5)
        )

        with self.assertRaises(
            service.ExpiredGoogleChallengeError
        ):

            self.consume(challenge)

        row = self.get_challenge_row(
            challenge
        )

        self.assertIsNone(
            row["used_at"]
        )

    def test_23_wrong_binding_not_consumed(self):

        challenge = self.create_challenge()

        with self.assertRaises(
            service.GoogleBrowserBindingError
        ):

            service.consume_google_challenge(
                challenge.nonce,
                service.generate_browser_binding(),
            )

        row = self.get_challenge_row(
            challenge
        )

        self.assertIsNone(
            row["used_at"]
        )


# ==================================================
# 07. GOOGLE LOGIN VERIFICATION - 6 TESTS
# ==================================================

class TestGoogleLoginVerification(ChallengeTestCase):

    def test_24_successful_verification(self):

        challenge = self.create_challenge()

        identity = self.login(challenge)

        self.assertEqual(
            identity,
            TEST_IDENTITY,
        )

        self.verifier.assert_called_once_with(
            credential=TEST_CREDENTIAL,
            expected_nonce=challenge.nonce,
        )

        row = self.get_challenge_row(
            challenge
        )

        self.assertIsNotNone(
            row["used_at"]
        )

    def test_25_replay_before_google_request(self):

        challenge = self.create_challenge()

        self.login(challenge)

        with self.assertRaises(
            service.UsedGoogleChallengeError
        ):

            self.login(challenge)

        self.verifier.assert_called_once()

    def test_26_invalid_google_credential(self):

        challenge = self.create_challenge()

        self.verifier.side_effect = (
            InvalidGoogleCredentialError(
                "Invalid credential"
            )
        )

        with self.assertRaises(
            InvalidGoogleCredentialError
        ):

            self.login(challenge)

        self.validate(challenge)

    def test_27_google_service_unavailable(self):

        challenge = self.create_challenge()

        self.verifier.side_effect = (
            GoogleAuthUnavailableError(
                "Google unavailable"
            )
        )

        with self.assertRaises(
            GoogleAuthUnavailableError
        ):

            self.login(challenge)

        self.validate(challenge)

    def test_28_expired_before_verification(self):

        challenge = self.create_challenge()

        self.clock.return_value = (
            FIXED_NOW + timedelta(minutes=5)
        )

        with self.assertRaises(
            service.ExpiredGoogleChallengeError
        ):

            self.login(challenge)

        self.verifier.assert_not_called()

    def test_29_expired_during_verification(self):

        challenge = self.create_challenge()

        def slow_verification(**kwargs):

            self.clock.return_value = (
                FIXED_NOW + timedelta(minutes=5)
            )

            return TEST_IDENTITY

        self.verifier.side_effect = (
            slow_verification
        )

        with self.assertRaises(
            service.ExpiredGoogleChallengeError
        ):

            self.login(challenge)

        row = self.get_challenge_row(
            challenge
        )

        self.assertIsNone(
            row["used_at"]
        )


# ==================================================
# 08. CHALLENGE CLEANUP - 3 TESTS
# ==================================================

class TestChallengeCleanup(ChallengeTestCase):

    def test_30_delete_expired_challenges(self):

        self.create_challenge()

        self.create_challenge()

        self.clock.return_value = (
            FIXED_NOW + timedelta(minutes=5)
        )

        deleted = (
            service.cleanup_expired_challenges()
        )

        self.assertEqual(deleted, 2)

        self.assertEqual(
            self.count_challenges(),
            0,
        )

    def test_31_preserve_active_challenges(self):

        challenge = self.create_challenge()

        deleted = (
            service.cleanup_expired_challenges()
        )

        self.assertEqual(deleted, 0)

        self.validate(challenge)

    def test_32_preserve_newer_challenge(self):

        expired = self.create_challenge()

        self.clock.return_value = (
            FIXED_NOW + timedelta(minutes=4)
        )

        active = self.create_challenge()

        self.clock.return_value = (
            FIXED_NOW + timedelta(minutes=5)
        )

        deleted = (
            service.cleanup_expired_challenges()
        )

        self.assertEqual(deleted, 1)

        self.assertIsNone(
            self.get_challenge_row(expired)
        )

        self.validate(active)


# ==================================================
# 09. CONCURRENT REPLAY PROTECTION - 3 TESTS
# ==================================================

class TestConcurrentChallenge(ChallengeTestCase):

    def test_33_concurrent_consumption(self):

        challenge = self.create_challenge()

        workers = 8

        barrier = Barrier(workers)

        def attempt():

            barrier.wait(timeout=15)

            try:

                self.consume(challenge)

                return "success"

            except service.UsedGoogleChallengeError:

                return "rejected"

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
            results.count("success"),
            1,
        )

        self.assertEqual(
            results.count("rejected"),
            workers - 1,
        )

    def test_34_concurrent_google_login(self):

        challenge = self.create_challenge()

        workers = 4

        verification_barrier = Barrier(workers)

        def verify_concurrently(**kwargs):

            verification_barrier.wait(
                timeout=15
            )

            return TEST_IDENTITY

        self.verifier.side_effect = (
            verify_concurrently
        )

        def attempt():

            try:

                self.login(challenge)

                return "success"

            except service.UsedGoogleChallengeError:

                return "rejected"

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
            results.count("success"),
            1,
        )

        self.assertEqual(
            results.count("rejected"),
            workers - 1,
        )

        self.assertEqual(
            self.verifier.call_count,
            workers,
        )

    def test_35_independent_concurrent_challenges(self):

        workers = 6

        challenges = [
            self.create_challenge()
            for _ in range(workers)
        ]

        barrier = Barrier(workers)

        def attempt(challenge):

            barrier.wait(timeout=15)

            return self.consume(challenge)

        with ThreadPoolExecutor(
            max_workers=workers
        ) as executor:

            futures = [
                executor.submit(
                    attempt,
                    challenge,
                )
                for challenge in challenges
            ]

            states = [
                future.result(timeout=45)
                for future in futures
            ]

        challenge_ids = {
            state.challenge_id
            for state in states
        }

        self.assertEqual(
            len(challenge_ids),
            workers,
        )

        for challenge in challenges:

            row = self.get_challenge_row(
                challenge
            )

            self.assertIsNotNone(
                row["used_at"]
            )

        with self.database_session() as connection:

            integrity = connection.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

            self.assertEqual(
                integrity,
                "ok",
            )


# ==================================================
# 10. MAIN
# ==================================================

if __name__ == "__main__":

    unittest.main(verbosity=2)
