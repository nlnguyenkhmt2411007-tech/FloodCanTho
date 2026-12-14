"""
Authentication schema unit tests.

No database writes.
No real user accounts.
"""

import unittest

from pydantic import ValidationError

from backend.auth_schemas import (
    RegisterRequest,
    LoginRequest,
    GoogleLoginRequest,
    VerifyEmailRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    ChangePasswordRequest,
    UpdateProfileRequest,
    UserResponse,
)


class TestAuthSchemas(unittest.TestCase):

    def registration_data(self):

        return {
            "full_name": "Test Member",
            "email": "member@example.com",
            "accept_terms": True,
        }

    def test_01_valid_registration(self):

        result = RegisterRequest(
            **self.registration_data()
        )

        self.assertEqual(
            result.email,
            "member@example.com",
        )

    def test_02_normalize_full_name(self):

        data = self.registration_data()

        data["full_name"] = (
            "  Test   Member  "
        )

        result = RegisterRequest(**data)

        self.assertEqual(
            result.full_name,
            "Test Member",
        )

    def test_03_normalize_email(self):

        data = self.registration_data()

        data["email"] = "MEMBER@EXAMPLE.COM"

        result = RegisterRequest(**data)

        self.assertEqual(
            result.email,
            "member@example.com",
        )

    def test_04_invalid_email(self):

        data = self.registration_data()

        data["email"] = "invalid-email"

        with self.assertRaises(ValidationError):

            RegisterRequest(**data)

    def test_05_short_password(self):

        with self.assertRaises(ValidationError):
            VerifyEmailRequest(
                token="a" * 64,
                new_password="short",
                confirm_password="short",
            )

    def test_06_long_password(self):

        with self.assertRaises(ValidationError):
            VerifyEmailRequest(
                token="a" * 64,
                new_password="a" * 129,
                confirm_password="a" * 129,
            )

    def test_07_password_mismatch(self):

        with self.assertRaises(ValidationError):
            VerifyEmailRequest(
                token="a" * 64,
                new_password="TestPassword2026!",
                confirm_password="DifferentPassword2026!",
            )

    def test_08_terms_not_accepted(self):

        data = self.registration_data()

        data["accept_terms"] = False

        with self.assertRaises(ValidationError):

            RegisterRequest(**data)

    def test_09_role_injection_rejected(self):

        data = self.registration_data()

        data["role"] = "super_admin"

        with self.assertRaises(ValidationError):

            RegisterRequest(**data)

    def test_10_verification_injection_rejected(self):

        data = self.registration_data()

        data["email_verified"] = True

        with self.assertRaises(ValidationError):

            RegisterRequest(**data)

    def test_11_valid_login(self):

        result = LoginRequest(
            email="member@example.com",
            password="TestPassword2026!",
        )

        self.assertFalse(
            result.remember_me
        )

    def test_12_empty_login_password(self):

        with self.assertRaises(ValidationError):

            LoginRequest(
                email="member@example.com",
                password="",
            )

    def test_13_google_login_schema(self):

        result = GoogleLoginRequest(
            credential="synthetic-test-token",
        )

        self.assertFalse(
            result.remember_me
        )

    def test_14_empty_google_credential(self):

        with self.assertRaises(ValidationError):

            GoogleLoginRequest(
                credential="",
            )

    def test_15_valid_verification_token(self):

        result = VerifyEmailRequest(
            token="a" * 64,
            new_password="TestPassword2026!",
            confirm_password="TestPassword2026!",
        )

        self.assertEqual(
            len(result.token.get_secret_value()),
            64,
        )

    def test_16_invalid_verification_token(self):

        for token in (
            "short-token",
            "!" * 64,
            "a" * 65,
        ):

            with self.subTest(token=token):

                with self.assertRaises(ValidationError):
                    VerifyEmailRequest(
                        token=token,
                        new_password="TestPassword2026!",
                        confirm_password="TestPassword2026!",
                    )

    def test_17_forgot_password(self):

        result = ForgotPasswordRequest(
            email="member@example.com",
        )

        self.assertEqual(
            result.email,
            "member@example.com",
        )

    def test_18_reset_password(self):

        result = ResetPasswordRequest(
            token="a" * 64,
            new_password="NewPassword2026!",
            confirm_password="NewPassword2026!",
        )

        self.assertEqual(
            result.new_password.get_secret_value(),
            "NewPassword2026!",
        )

    def test_19_reset_password_mismatch(self):

        with self.assertRaises(ValidationError):

            ResetPasswordRequest(
                token="a" * 64,
                new_password="NewPassword2026!",
                confirm_password="OtherPassword2026!",
            )

    def test_20_change_password(self):

        result = ChangePasswordRequest(
            current_password="OldPassword2026!",
            new_password="NewPassword2026!",
            confirm_password="NewPassword2026!",
        )

        self.assertNotEqual(
            result.current_password.get_secret_value(),
            result.new_password.get_secret_value(),
        )

    def test_21_reused_current_password(self):

        with self.assertRaises(ValidationError):

            ChangePasswordRequest(
                current_password="SamePassword2026!",
                new_password="SamePassword2026!",
                confirm_password="SamePassword2026!",
            )

    def test_22_update_profile(self):

        result = UpdateProfileRequest(
            full_name="  Updated   Name  ",
        )

        self.assertEqual(
            result.full_name,
            "Updated Name",
        )

    def test_23_profile_role_injection(self):

        with self.assertRaises(ValidationError):

            UpdateProfileRequest(
                full_name="Test Member",
                role="super_admin",
            )

    def test_24_password_is_masked(self):

        result = VerifyEmailRequest(
            token="a" * 64,
            new_password="TestPassword2026!",
            confirm_password="TestPassword2026!",
        )

        for secret in (
            "TestPassword2026!",
            "a" * 64,
        ):

            self.assertNotIn(secret, repr(result))
            self.assertNotIn(
                secret,
                result.model_dump_json(),
            )

    def test_25_public_response_excludes_secrets(self):

        result = UserResponse(
            id=1,
            full_name="Test Member",
            email="member@example.com",
            role="member",
            email_verified=True,
            is_active=True,
            created_at="2026-01-01T00:00:00Z",
            updated_at="2026-01-01T00:00:00Z",
            password_hash="synthetic-secret",
        )

        data = result.model_dump()

        self.assertNotIn(
            "password_hash",
            data,
        )

        self.assertNotIn(
            "token_hash",
            data,
        )




    def test_26_registration_has_no_password(self):

        result = RegisterRequest(
            **self.registration_data()
        )

        self.assertNotIn(
            "password",
            result.model_dump(),
        )

        self.assertNotIn(
            "confirm_password",
            result.model_dump(),
        )

    def test_27_premature_password_rejected(self):

        data = self.registration_data()

        data["password"] = "TestPassword2026!"

        with self.assertRaises(ValidationError):
            RegisterRequest(**data)

    def test_28_premature_confirmation_rejected(self):

        data = self.registration_data()

        data["confirm_password"] = "TestPassword2026!"

        with self.assertRaises(ValidationError):
            RegisterRequest(**data)

    def test_29_token_only_verification_rejected(self):

        with self.assertRaises(ValidationError):
            VerifyEmailRequest(token="a" * 64)

    def test_30_strict_terms_acceptance(self):

        for value in (False, 1, "true", None):

            with self.subTest(value=value):

                data = self.registration_data()

                data["accept_terms"] = value

                with self.assertRaises(ValidationError):
                    RegisterRequest(**data)

    def test_31_verification_role_injection_rejected(self):

        with self.assertRaises(ValidationError):
            VerifyEmailRequest(
                token="a" * 64,
                new_password="TestPassword2026!",
                confirm_password="TestPassword2026!",
                role="super_admin",
            )

    def test_32_verification_requires_confirmation(self):

        with self.assertRaises(ValidationError):
            VerifyEmailRequest(
                token="a" * 64,
                new_password="TestPassword2026!",
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)
