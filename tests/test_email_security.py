"""
FloodCanTho Email Service V4.1 Security Tests.

Validate trusted frontend URLs, token fragments
and email header injection protection.

No real email is sent.
"""

import unittest

from unittest.mock import patch

from backend import email_service as service


# ==================================================
# TEST CONFIGURATION
# ==================================================

BASE_URL = "http://localhost:3000"

TOKEN = "A" * 64

TEST_ENV = {
    "APP_NAME": "FloodCanTho",
    "APP_ENV": "development",
    "FRONTEND_BASE_URL": BASE_URL,

    "SMTP_ENABLED": "true",
    "SMTP_HOST": "smtp.gmail.com",
    "SMTP_PORT": "465",
    "SMTP_SSL": "true",
    "SMTP_STARTTLS": "false",

    "SMTP_USERNAME": "sender@example.com",
    "SMTP_PASSWORD": "abcdefghijklmnop",
    "SMTP_FROM_EMAIL": "sender@example.com",
    "SMTP_FROM_NAME": "FloodCanTho",
    "SMTP_TIMEOUT": "30",
}


# ==================================================
# BASE TEST CASE
# ==================================================

class EmailSecurityTestCase(unittest.TestCase):

    def setUp(self):

        self.environment = dict(TEST_ENV)

        patcher = patch.object(
            service,
            "load_environment",
            return_value=self.environment,
        )

        patcher.start()

        self.addCleanup(patcher.stop)

    def assert_invalid_url(self, url):

        with self.assertRaises(
            service.EmailTemplateError
        ):
            service.validate_action_url(url)


# ==================================================
# 1. VALID ACTION LINKS - 4 TESTS
# ==================================================

class TestValidActionLinks(EmailSecurityTestCase):

    def test_01_valid_verification_link(self):

        service.validate_action_url(
            BASE_URL + "/verify-email#token=" + TOKEN
        )

    def test_02_valid_password_reset_link(self):

        service.validate_action_url(
            BASE_URL + "/reset-password#token=" + TOKEN
        )

    def test_03_valid_homepage(self):

        service.validate_action_url(
            BASE_URL + "/"
        )

    def test_04_valid_account_reports(self):

        service.validate_action_url(
            BASE_URL + "/account/reports"
        )


# ==================================================
# 2. INVALID ACTION LINKS - 12 TESTS
# ==================================================

class TestInvalidActionLinks(EmailSecurityTestCase):

    def test_05_missing_verification_token(self):

        self.assert_invalid_url(
            BASE_URL + "/verify-email"
        )

    def test_06_invalid_token_length(self):

        for length in (0, 1, 63, 65, 128):

            with self.subTest(length=length):

                self.assert_invalid_url(
                    BASE_URL
                    + "/verify-email#token="
                    + "A" * length
                )

    def test_07_missing_password_reset_token(self):

        self.assert_invalid_url(
            BASE_URL + "/reset-password"
        )

    def test_08_duplicate_fragment_token(self):

        self.assert_invalid_url(
            BASE_URL
            + "/verify-email#token="
            + TOKEN
            + "&token="
            + TOKEN
        )

    def test_09_unexpected_fragment_parameter(self):

        self.assert_invalid_url(
            BASE_URL
            + "/verify-email#token="
            + TOKEN
            + "&redirect=evil"
        )

    def test_10_token_on_homepage(self):

        self.assert_invalid_url(
            BASE_URL + "/#token=" + TOKEN
        )

    def test_11_untrusted_external_domain(self):

        self.assert_invalid_url(
            "https://evil.example/verify-email#token="
            + TOKEN
        )

    def test_12_token_in_query_string(self):

        self.assert_invalid_url(
            BASE_URL + "/verify-email?token=" + TOKEN
        )

    def test_13_invalid_url_scheme(self):

        for url in (
            "javascript:alert(1)",
            "file:///example",
            "ftp://localhost/login",
        ):

            with self.subTest(url=url):

                self.assert_invalid_url(url)

    def test_14_invalid_token_characters(self):

        self.assert_invalid_url(
            BASE_URL
            + "/verify-email#token="
            + "!" * 64
        )

    def test_15_invalid_frontend_port(self):

        self.assert_invalid_url(
            "http://localhost:3001/login"
        )

    def test_16_unexpected_homepage_fragment(self):

        self.assert_invalid_url(
            BASE_URL + "/#unexpected"
        )


# ==================================================
# 3. HEADER INJECTION PROTECTION - 3 TESTS
# ==================================================

class TestHeaderInjection(EmailSecurityTestCase):

    def assert_invalid_subject(self, subject):

        settings = service.load_smtp_settings()

        with self.assertRaises(
            service.EmailServiceError
        ):

            service.build_email_message(
                recipient="member@example.com",
                subject=subject,
                text_body="Security test",
                settings=settings,
            )

    def test_17_bcc_header_injection(self):

        self.assert_invalid_subject(
            "Test\r\nBcc: other@example.com"
        )

    def test_18_cc_header_injection(self):

        self.assert_invalid_subject(
            "Test\nCc: other@example.com"
        )

    def test_19_null_character_injection(self):

        self.assert_invalid_subject(
            "Test\x00Message"
        )


# ==================================================
# MAIN
# ==================================================

if __name__ == "__main__":
    unittest.main(verbosity=2)
