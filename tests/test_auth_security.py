"""
Authentication security unit tests.

Tests use synthetic passwords and tokens.
No real credentials or database writes.
"""

import unittest

from datetime import (
    datetime,
    timedelta,
    timezone,
)

from backend import auth_security as security


class TestAuthSecurity(unittest.TestCase):

    def setUp(self):

        self.password = "TestPassword2026!"

    def test_01_argon2id_hash(self):

        result = security.hash_password(
            self.password
        )

        self.assertTrue(
            result.startswith("$argon2id$")
        )

        self.assertNotEqual(
            result,
            self.password,
        )

    def test_02_correct_password(self):

        result = security.hash_password(
            self.password
        )

        self.assertTrue(
            security.verify_password(
                self.password,
                result,
            )
        )

    def test_03_incorrect_password(self):

        result = security.hash_password(
            self.password
        )

        self.assertFalse(
            security.verify_password(
                "WrongPassword2026!",
                result,
            )
        )

    def test_04_random_salt(self):

        first = security.hash_password(
            self.password
        )

        second = security.hash_password(
            self.password
        )

        self.assertNotEqual(
            first,
            second,
        )

    def test_05_short_password_rejected(self):

        with self.assertRaises(ValueError):

            security.hash_password(
                "short"
            )

    def test_06_long_password_rejected(self):

        with self.assertRaises(ValueError):

            security.hash_password(
                "a" * 129
            )

    def test_07_missing_password_hash(self):

        self.assertFalse(
            security.verify_password(
                self.password,
                None,
            )
        )

    def test_08_invalid_password_hash(self):

        self.assertFalse(
            security.verify_password(
                self.password,
                "invalid-hash",
            )
        )

    def test_09_verify_and_update(self):

        result = security.hash_password(
            self.password
        )

        verified, updated_hash = (
            security.verify_and_update_password(
                self.password,
                result,
            )
        )

        self.assertTrue(verified)

        self.assertIsNone(updated_hash)

    def test_10_token_length(self):

        token = security.generate_token()

        self.assertEqual(
            len(token),
            64,
        )

        self.assertTrue(
            security.is_valid_token_format(token)
        )

    def test_11_token_uniqueness(self):

        tokens = {
            security.generate_token()
            for _ in range(100)
        }

        self.assertEqual(
            len(tokens),
            100,
        )

    def test_12_token_hash(self):

        token = security.generate_token()

        token_hash = security.hash_token(
            token
        )

        self.assertEqual(
            len(token_hash),
            64,
        )

        self.assertNotEqual(
            token,
            token_hash,
        )

    def test_13_correct_token(self):

        token, token_hash = (
            security.create_token_pair()
        )

        self.assertTrue(
            security.verify_token(
                token,
                token_hash,
            )
        )

    def test_14_incorrect_token(self):

        token, token_hash = (
            security.create_token_pair()
        )

        another_token = (
            security.generate_token()
        )

        self.assertFalse(
            security.verify_token(
                another_token,
                token_hash,
            )
        )

    def test_15_invalid_token_format(self):

        for token in (
            "",
            "short",
            "!" * 64,
            "a" * 65,
        ):

            with self.subTest(token=token):

                self.assertFalse(
                    security.is_valid_token_format(
                        token
                    )
                )

                with self.assertRaises(
                    ValueError
                ):

                    security.hash_token(
                        token
                    )

    def test_16_normal_session_expiration(self):

        expiration = datetime.fromisoformat(
            security.session_expiration()
        )

        remaining = (
            expiration - security.utc_now()
        ).total_seconds()

        self.assertAlmostEqual(
            remaining,
            86400,
            delta=5,
        )

    def test_17_remember_session_expiration(self):

        expiration = datetime.fromisoformat(
            security.session_expiration(
                remember_me=True,
            )
        )

        remaining = (
            expiration - security.utc_now()
        ).total_seconds()

        self.assertAlmostEqual(
            remaining,
            30 * 86400,
            delta=5,
        )

    def test_18_admin_session_expiration(self):

        for role in (
            "moderator",
            "super_admin",
        ):

            with self.subTest(role=role):

                expiration = datetime.fromisoformat(
                    security.session_expiration(
                        remember_me=True,
                        role=role,
                    )
                )

                remaining = (
                    expiration - security.utc_now()
                ).total_seconds()

                self.assertAlmostEqual(
                    remaining,
                    8 * 3600,
                    delta=5,
                )

    def test_19_email_token_expiration(self):

        expiration = datetime.fromisoformat(
            security.auth_token_expiration(
                "email_verification"
            )
        )

        remaining = (
            expiration - security.utc_now()
        ).total_seconds()

        self.assertAlmostEqual(
            remaining,
            86400,
            delta=5,
        )

    def test_20_password_reset_expiration(self):

        expiration = datetime.fromisoformat(
            security.auth_token_expiration(
                "password_reset"
            )
        )

        remaining = (
            expiration - security.utc_now()
        ).total_seconds()

        self.assertAlmostEqual(
            remaining,
            1800,
            delta=5,
        )

    def test_21_invalid_token_purpose(self):

        with self.assertRaises(ValueError):

            security.auth_token_expiration(
                "invalid-purpose"
            )

    def test_22_expired_token(self):

        expiration = security.format_utc(
            security.utc_now()
            - timedelta(minutes=1)
        )

        self.assertTrue(
            security.is_expired(
                expiration
            )
        )

    def test_23_active_token(self):

        expiration = security.format_utc(
            security.utc_now()
            + timedelta(minutes=1)
        )

        self.assertFalse(
            security.is_expired(
                expiration
            )
        )

    def test_24_invalid_timestamp(self):

        for value in (
            "",
            "invalid-date",
            "2099-01-01T00:00:00",
        ):

            with self.subTest(value=value):

                self.assertTrue(
                    security.is_expired(value)
                )

    def test_25_utc_format(self):

        value = datetime(
            2026,
            1,
            1,
            7,
            0,
            0,
            tzinfo=timezone(
                timedelta(hours=7)
            ),
        )

        self.assertEqual(
            security.format_utc(value),
            "2026-01-01T00:00:00Z",
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
