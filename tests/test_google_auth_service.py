"""
FloodCanTho Google Authentication Service V1.

Unit tests for:
- Google configuration.
- Credential validation.
- Nonce security.
- Verified identity claims.
- Email ownership policy.
- Profile normalization.
- Google verification failures.

No external network requests.
No real Google accounts.
No database modifications.
"""

import unittest

from dataclasses import replace
from unittest.mock import patch

from backend import google_auth_service as service


# ==================================================
# 1. TEST CONFIGURATION
# ==================================================

CLIENT_ID = (
    "123456789012-testclient"
    ".apps.googleusercontent.com"
)

CREDENTIAL = "test.header.signature"

NONCE = "A" * 43

TEST_ENV = {
    "GOOGLE_AUTH_ENABLED": "true",
    "GOOGLE_CLIENT_ID": CLIENT_ID,
}

TEST_CLAIMS = {
    "iss": "https://accounts.google.com",
    "aud": CLIENT_ID,
    "azp": CLIENT_ID,

    "sub": "123456789012345678901",

    "email": "member@gmail.com",
    "email_verified": True,

    "name": "Nguyễn Văn A",

    "picture": (
        "https://lh3.googleusercontent.com/test"
    ),

    "nonce": NONCE,
}


# ==================================================
# 2. BASE TEST CASE
# ==================================================

class GoogleAuthTestCase(unittest.TestCase):

    def setUp(self):

        self.environment = dict(TEST_ENV)

        self.claims = dict(TEST_CLAIMS)

        patcher = patch.object(
            service,
            "load_environment",
            return_value=self.environment,
        )

        patcher.start()

        self.addCleanup(patcher.stop)

        self.settings = (
            service.load_google_auth_settings()
        )

        verifier = patch.object(
            service.id_token,
            "verify_oauth2_token",
            return_value=self.claims,
        )

        self.verifier = verifier.start()

        self.addCleanup(verifier.stop)

    def verify(self, changes=None):

        self.verifier.return_value = {
            **self.claims,
            **(changes or {}),
        }

        return service.verify_google_credential(
            credential=CREDENTIAL,
            expected_nonce=NONCE,
            settings=self.settings,
        )

    def assert_invalid_claim(
        self,
        changes,
        error=service.InvalidGoogleCredentialError,
    ):

        with self.assertRaises(error):

            self.verify(changes)


# ==================================================
# 3. GOOGLE CONFIGURATION - 5 TESTS
# ==================================================

class TestGoogleConfiguration(GoogleAuthTestCase):

    def test_01_valid_configuration(self):

        self.assertTrue(self.settings.enabled)

        self.assertEqual(
            self.settings.client_id,
            CLIENT_ID,
        )

    def test_02_disabled_authentication(self):

        self.environment[
            "GOOGLE_AUTH_ENABLED"
        ] = "false"

        with self.assertRaises(
            service.GoogleAuthDisabledError
        ):

            service.load_google_auth_settings()

    def test_03_missing_client_id(self):

        self.environment.pop(
            "GOOGLE_CLIENT_ID"
        )

        with self.assertRaises(
            service.GoogleAuthConfigurationError
        ):

            service.load_google_auth_settings()

    def test_04_invalid_client_id(self):

        for client_id in (
            "",
            "invalid",
            "123456",
            "123-test.example.com",
        ):

            with self.subTest(client_id=client_id):

                settings = replace(
                    self.settings,
                    client_id=client_id,
                )

                with self.assertRaises(
                    service.GoogleAuthConfigurationError
                ):

                    service.validate_google_settings(
                        settings
                    )

    def test_05_invalid_boolean(self):

        with self.assertRaises(
            service.GoogleAuthConfigurationError
        ):

            service.parse_bool("invalid")


# ==================================================
# 4. NONCE SECURITY - 5 TESTS
# ==================================================

class TestGoogleNonce(GoogleAuthTestCase):

    def test_06_nonce_format(self):

        nonce = service.generate_google_nonce()

        self.assertEqual(len(nonce), 43)

        self.assertRegex(
            nonce,
            r"^[A-Za-z0-9_-]{43}$",
        )

    def test_07_nonce_uniqueness(self):

        nonces = {
            service.generate_google_nonce()
            for _ in range(100)
        }

        self.assertEqual(len(nonces), 100)

    def test_08_matching_nonce(self):

        service.validate_nonce(
            NONCE,
            NONCE,
        )

    def test_09_nonce_mismatch(self):

        with self.assertRaises(
            service.InvalidGoogleCredentialError
        ):

            service.validate_nonce(
                NONCE,
                "B" * 43,
            )

    def test_10_invalid_nonce_format(self):

        for nonce in (
            None,
            "",
            "A" * 42,
            "A" * 44,
            "!" * 43,
        ):

            with self.subTest(nonce=nonce):

                with self.assertRaises(
                    service.InvalidGoogleCredentialError
                ):

                    service.validate_nonce(
                        nonce,
                        NONCE,
                    )


# ==================================================
# 5. CREDENTIAL FORMAT - 4 TESTS
# ==================================================

class TestGoogleCredential(GoogleAuthTestCase):

    def test_11_valid_credential_format(self):

        service.validate_credential_format(
            CREDENTIAL
        )

    def test_12_empty_credential(self):

        for credential in ("", None):

            with self.subTest(
                credential=credential
            ):

                with self.assertRaises(
                    service.InvalidGoogleCredentialError
                ):

                    service.validate_credential_format(
                        credential
                    )

    def test_13_malformed_credential(self):

        for credential in (
            "invalid",
            "header.payload",
            "header..signature",
            "header.payload.signature.extra",
            "header.payload.!signature",
            "header.payload.signature\n",
        ):

            with self.subTest(
                credential=credential
            ):

                with self.assertRaises(
                    service.InvalidGoogleCredentialError
                ):

                    service.validate_credential_format(
                        credential
                    )

    def test_14_oversized_credential(self):

        credential = (
            "A" * 16384
            + ".payload.signature"
        )

        with self.assertRaises(
            service.InvalidGoogleCredentialError
        ):

            service.validate_credential_format(
                credential
            )


# ==================================================
# 6. VERIFIED IDENTITY CLAIMS - 10 TESTS
# ==================================================

class TestGoogleIdentity(GoogleAuthTestCase):

    def test_15_valid_google_identity(self):

        identity = self.verify()

        self.assertEqual(
            identity.subject,
            TEST_CLAIMS["sub"],
        )

        self.assertEqual(
            identity.email,
            "member@gmail.com",
        )

        self.assertEqual(
            identity.full_name,
            "Nguyễn Văn A",
        )

        self.assertTrue(
            identity.email_verified
        )

    def test_16_valid_google_issuers(self):

        for issuer in (
            "accounts.google.com",
            "https://accounts.google.com",
        ):

            with self.subTest(issuer=issuer):

                identity = self.verify({
                    "iss": issuer,
                })

                self.assertTrue(
                    identity.email_verified
                )

    def test_17_invalid_issuer(self):

        self.assert_invalid_claim({
            "iss": "https://evil.example",
        })

    def test_18_invalid_audience(self):

        self.assert_invalid_claim({
            "aud": "invalid-client-id",
        })

    def test_19_invalid_authorized_party(self):

        self.assert_invalid_claim({
            "azp": "invalid-client-id",
        })

    def test_20_missing_subject(self):

        for subject in (None, ""):

            with self.subTest(subject=subject):

                self.assert_invalid_claim({
                    "sub": subject,
                })

    def test_21_invalid_subject(self):

        for subject in (
            123456,
            "A" * 256,
            "subject with spaces",
            "subject\nvalue",
        ):

            with self.subTest(subject=subject):

                self.assert_invalid_claim({
                    "sub": subject,
                })

    def test_22_unverified_email(self):

        for value in (
            False,
            None,
            "true",
            1,
        ):

            with self.subTest(value=value):

                self.assert_invalid_claim(
                    {"email_verified": value},
                    service.GoogleEmailNotVerifiedError,
                )

    def test_23_missing_nonce(self):

        self.assert_invalid_claim({
            "nonce": None,
        })

    def test_24_incorrect_nonce(self):

        self.assert_invalid_claim({
            "nonce": "B" * 43,
        })


# ==================================================
# 7. EMAIL OWNERSHIP POLICY - 5 TESTS
# ==================================================

class TestGoogleEmailPolicy(GoogleAuthTestCase):

    def test_25_gmail_identity(self):

        identity = self.verify({
            "email": "member@gmail.com",
        })

        self.assertTrue(
            identity.email_verified
        )

    def test_26_workspace_identity(self):

        identity = self.verify({
            "email": "student@university.example.com",
            "hd": "university.example.com",
        })

        self.assertEqual(
            identity.hosted_domain,
            "university.example.com",
        )

    def test_27_non_authoritative_email(self):

        self.assert_invalid_claim(
            {"email": "member@example.com"},
            service.GoogleEmailNotAuthoritativeError,
        )

    def test_28_invalid_hosted_domain(self):

        self.assert_invalid_claim(
            {
                "email": "member@example.com",
                "hd": "invalid domain!",
            },
            service.GoogleEmailNotAuthoritativeError,
        )

    def test_29_invalid_email(self):

        self.assert_invalid_claim({
            "email": "invalid-email",
        })


# ==================================================
# 8. PROFILE NORMALIZATION - 5 TESTS
# ==================================================

class TestGoogleProfile(GoogleAuthTestCase):

    def test_30_normalize_email(self):

        identity = self.verify({
            "email": "MEMBER@GMAIL.COM",
        })

        self.assertEqual(
            identity.email,
            "member@gmail.com",
        )

    def test_31_normalize_full_name(self):

        identity = self.verify({
            "name": "  Nguyễn   Văn   A  ",
        })

        self.assertEqual(
            identity.full_name,
            "Nguyễn Văn A",
        )

    def test_32_fallback_full_name(self):

        identity = self.verify({
            "name": "",
        })

        self.assertEqual(
            identity.full_name,
            "member",
        )

    def test_33_valid_avatar_url(self):

        identity = self.verify()

        self.assertEqual(
            identity.avatar_url,
            TEST_CLAIMS["picture"],
        )

    def test_34_unsafe_avatar_urls(self):

        invalid_urls = (
            None,
            "javascript:alert(1)",
            "http://lh3.googleusercontent.com/avatar",
            "https://evil.example/avatar.png",
            "https://googleusercontent.com.evil.example/avatar",
            "https://user@lh3.googleusercontent.com/avatar",
            "https://lh3.googleusercontent.com:8443/avatar",
            "https://lh3.googleusercontent.com/avatar\n",
        )

        for url in invalid_urls:

            with self.subTest(url=url):

                identity = self.verify({
                    "picture": url,
                })

                self.assertIsNone(
                    identity.avatar_url
                )


# ==================================================
# 9. GOOGLE VERIFICATION - 6 TESTS
# ==================================================

class TestGoogleVerification(GoogleAuthTestCase):

    def test_35_google_library_invocation(self):

        self.verify()

        self.verifier.assert_called_once()

        self.assertEqual(
            self.verifier.call_args.args[0],
            CREDENTIAL,
        )

        self.assertEqual(
            self.verifier.call_args.kwargs[
                "audience"
            ],
            CLIENT_ID,
        )

        self.assertEqual(
            self.verifier.call_args.kwargs[
                "clock_skew_in_seconds"
            ],
            0,
        )

    def test_36_expired_credential(self):

        self.verifier.side_effect = ValueError(
            "Token expired"
        )

        with self.assertRaises(
            service.InvalidGoogleCredentialError
        ):

            self.verify()

    def test_37_google_authentication_error(self):

        self.verifier.side_effect = (
            service.GoogleAuthError(
                "Invalid token signature"
            )
        )

        with self.assertRaises(
            service.InvalidGoogleCredentialError
        ):

            self.verify()

    def test_38_google_transport_error(self):

        self.verifier.side_effect = (
            service.TransportError(
                "Connection unavailable"
            )
        )

        with self.assertRaises(
            service.GoogleAuthUnavailableError
        ):

            self.verify()

    def test_39_invalid_credential_no_network(self):

        with self.assertRaises(
            service.InvalidGoogleCredentialError
        ):

            service.verify_google_credential(
                credential="invalid",
                expected_nonce=NONCE,
                settings=self.settings,
            )

        self.verifier.assert_not_called()

    def test_40_invalid_nonce_no_network(self):

        with self.assertRaises(
            service.InvalidGoogleCredentialError
        ):

            service.verify_google_credential(
                credential=CREDENTIAL,
                expected_nonce="invalid-nonce",
                settings=self.settings,
            )

        self.verifier.assert_not_called()


# ==================================================
# 10. MAIN
# ==================================================

if __name__ == "__main__":

    unittest.main(verbosity=2)
