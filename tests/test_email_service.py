"""
FloodCanTho Email Service V4 - Unit Tests.

All SMTP connections are mocked.
No real email is sent.
"""

import smtplib
import unittest

from dataclasses import replace
from email import policy
from email.parser import BytesParser
from unittest.mock import patch

from backend import email_service as service


# ==================================================
# TEST CONFIGURATION
# ==================================================

TEST_EMAIL = "member@example.com"

TEST_TOKEN = "A" * 64

TEST_FRONTEND = "http://localhost:3000"

TEST_ENV = {
    "APP_NAME": "FloodCanTho",
    "APP_ENV": "development",
    "FRONTEND_BASE_URL": TEST_FRONTEND,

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


class EmailServiceTestCase(unittest.TestCase):

    def setUp(self):

        self.environment = dict(TEST_ENV)

        patcher = patch.object(
            service,
            "load_environment",
            return_value=self.environment,
        )

        patcher.start()

        self.addCleanup(patcher.stop)

        self.settings = service.load_smtp_settings()

    def make_context(self):

        return {
            "title": "Xác minh tài khoản",
            "full_name": "Nguyễn Văn A",
            "message": "Chào mừng đến với FloodCanTho.",

            "action_url": service.build_action_url(
                "/verify-email",
                TEST_TOKEN,
            ),

            "action_label": "Xác minh tài khoản",
            "information": "Liên kết có hiệu lực trong 24 giờ.",
            "security_notice": "Đây là email kiểm thử.",
            "year": 2026,
        }

    def make_branded_message(self):

        return service.build_branded_email(
            recipient=TEST_EMAIL,
            subject="FloodCanTho - Kiểm thử",
            text_body="Nội dung kiểm thử",
            context=self.make_context(),
            icon_type="verify",
            settings=self.settings,
        )


# ==================================================
# 1. SMTP SETTINGS - 10 TESTS
# ==================================================

class TestSMTPSettings(EmailServiceTestCase):

    def test_valid_configuration(self):

        self.assertTrue(self.settings.enabled)
        self.assertTrue(self.settings.use_ssl)
        self.assertFalse(self.settings.use_starttls)
        self.assertEqual(self.settings.port, 465)

    def test_disabled_email_service(self):

        self.environment["SMTP_ENABLED"] = "false"

        with self.assertRaises(service.EmailDisabledError):
            service.load_smtp_settings()

    def test_invalid_boolean(self):

        with self.assertRaises(
            service.EmailConfigurationError
        ):
            service.parse_bool("invalid")

    def test_missing_host(self):

        settings = replace(
            self.settings,
            host="",
        )

        with self.assertRaises(
            service.EmailConfigurationError
        ):
            service.validate_smtp_settings(settings)

    def test_invalid_port(self):

        settings = replace(
            self.settings,
            port=70000,
        )

        with self.assertRaises(
            service.EmailConfigurationError
        ):
            service.validate_smtp_settings(settings)

    def test_invalid_timeout(self):

        settings = replace(
            self.settings,
            timeout=0,
        )

        with self.assertRaises(
            service.EmailConfigurationError
        ):
            service.validate_smtp_settings(settings)

    def test_insecure_smtp_mode(self):

        for ssl_enabled, starttls_enabled in [
            (False, False),
            (True, True),
        ]:

            with self.subTest(
                ssl=ssl_enabled,
                starttls=starttls_enabled,
            ):

                settings = replace(
                    self.settings,
                    use_ssl=ssl_enabled,
                    use_starttls=starttls_enabled,
                )

                with self.assertRaises(
                    service.EmailConfigurationError
                ):
                    service.validate_smtp_settings(settings)

    def test_invalid_gmail_password(self):

        settings = replace(
            self.settings,
            password="invalid",
        )

        with self.assertRaises(
            service.EmailConfigurationError
        ):
            service.validate_smtp_settings(settings)

    def test_sender_account_mismatch(self):

        settings = replace(
            self.settings,
            from_email="other@example.com",
        )

        with self.assertRaises(
            service.EmailConfigurationError
        ):
            service.validate_smtp_settings(settings)

    def test_password_not_in_repr(self):

        self.assertNotIn(
            self.settings.password,
            repr(self.settings),
        )


# ==================================================
# 2. APPLICATION SETTINGS - 5 TESTS
# ==================================================

class TestApplicationSettings(EmailServiceTestCase):

    def test_development_configuration(self):

        settings = service.load_application_settings()

        self.assertEqual(
            settings.environment,
            "development",
        )

        self.assertEqual(
            settings.frontend_base_url,
            TEST_FRONTEND,
        )

    def test_invalid_environment(self):

        self.environment["APP_ENV"] = "unknown"

        with self.assertRaises(
            service.EmailConfigurationError
        ):
            service.load_application_settings()

    def test_production_https(self):

        self.environment.update({
            "APP_ENV": "production",
            "FRONTEND_BASE_URL": "https://app.example.com",
        })

        settings = service.load_application_settings()

        self.assertEqual(
            settings.environment,
            "production",
        )

    def test_production_rejects_http(self):

        self.environment.update({
            "APP_ENV": "production",
            "FRONTEND_BASE_URL": "http://app.example.com",
        })

        with self.assertRaises(
            service.EmailConfigurationError
        ):
            service.load_application_settings()

    def test_production_rejects_localhost(self):

        self.environment.update({
            "APP_ENV": "production",
            "FRONTEND_BASE_URL": "https://localhost:3000",
        })

        with self.assertRaises(
            service.EmailConfigurationError
        ):
            service.load_application_settings()


# ==================================================
# 3. TRUSTED LINKS - 10 TESTS
# ==================================================

class TestTrustedLinks(EmailServiceTestCase):

    def test_verification_url(self):

        url = service.build_action_url(
            "/verify-email",
            TEST_TOKEN,
        )

        self.assertEqual(
            url,
            TEST_FRONTEND + "/verify-email#token=" + TEST_TOKEN,
        )

    def test_password_reset_url(self):

        url = service.build_action_url(
            "/reset-password",
            TEST_TOKEN,
        )

        self.assertEqual(
            url,
            TEST_FRONTEND + "/reset-password#token=" + TEST_TOKEN,
        )

    def test_homepage_url(self):

        self.assertEqual(
            service.build_action_url("/"),
            TEST_FRONTEND + "/",
        )

    def test_invalid_token(self):

        with self.assertRaises(service.EmailTemplateError):

            service.build_action_url(
                "/verify-email",
                "invalid",
            )

    def test_missing_token(self):

        with self.assertRaises(service.EmailTemplateError):
            service.build_action_url("/verify-email")

    def test_token_on_invalid_path(self):

        with self.assertRaises(service.EmailTemplateError):

            service.build_action_url(
                "/login",
                TEST_TOKEN,
            )

    def test_untrusted_domain(self):

        with self.assertRaises(service.EmailTemplateError):

            service.validate_action_url(
                "https://evil.example/verify-email"
            )

    def test_invalid_scheme(self):

        with self.assertRaises(service.EmailTemplateError):

            service.validate_action_url(
                "javascript:alert(1)"
            )

    def test_invalid_port(self):

        with self.assertRaises(service.EmailTemplateError):

            service.validate_action_url(
                "http://localhost:3001/login"
            )

    def test_unsupported_path(self):

        with self.assertRaises(service.EmailTemplateError):

            service.validate_action_url(
                TEST_FRONTEND + "/unknown"
            )


# ==================================================
# 4. TEMPLATE RENDERING - 5 TESTS
# ==================================================

class TestEmailTemplates(EmailServiceTestCase):

    def test_all_templates_exist(self):

        for filename in service.ALLOWED_TEMPLATES:

            with self.subTest(template=filename):

                source = service.load_email_template(
                    filename
                )

                self.assertTrue(source.strip())

    def test_unsupported_template(self):

        with self.assertRaises(service.EmailTemplateError):

            service.load_email_template(
                "../.env"
            )

    def test_dynamic_content(self):

        content = service.render_business_content(
            "report_approved.html",
            {
                "location_name": "Ninh Kiều",
            },
        )

        self.assertIn("Ninh Kiều", content)

    def test_missing_template_variable(self):

        with self.assertRaises(service.EmailTemplateError):

            service.render_business_content(
                "report_rejected.html",
                {},
            )

    def test_html_escaping(self):

        context = self.make_context()

        context["full_name"] = "<script>alert(1)</script>"

        context.update({
            "header_src": "cid:header",
            "icon_src": "cid:icon",
            "footer_src": "cid:footer",
        })

        html = service.render_template(
            "base.html",
            context,
        )

        self.assertNotIn(
            "<script>alert(1)</script>",
            html,
        )

        self.assertIn(
            "&lt;script&gt;",
            html,
        )


# ==================================================
# 5. MESSAGE AND CID - 5 TESTS
# ==================================================

class TestEmailMessage(EmailServiceTestCase):

    def test_utf8_message(self):

        message = service.build_email_message(
            recipient=TEST_EMAIL,
            subject="Xác minh tài khoản",
            text_body="Xin chào!",
            settings=self.settings,
        )

        self.assertEqual(
            str(message["Subject"]),
            "Xác minh tài khoản",
        )

        self.assertEqual(
            message.get_content_charset(),
            "utf-8",
        )

    def test_invalid_recipient(self):

        with self.assertRaises(
            service.EmailConfigurationError
        ):

            service.build_email_message(
                recipient="invalid-email",
                subject="Test",
                text_body="Test",
                settings=self.settings,
            )

    def test_message_headers(self):

        message = self.make_branded_message()

        self.assertTrue(message["Date"])
        self.assertTrue(message["Message-ID"])
        self.assertTrue(message["From"])
        self.assertTrue(message["To"])

    def test_cid_images(self):

        message = self.make_branded_message()

        parsed = BytesParser(
            policy=policy.default
        ).parsebytes(message.as_bytes())

        html = parsed.get_body(
            preferencelist=("html",)
        ).get_content()

        images = [
            part
            for part in parsed.walk()
            if part.get_content_maintype() == "image"
        ]

        self.assertEqual(len(images), 3)

        for image in images:

            cid = str(image["Content-ID"])[1:-1]

            self.assertIn(
                f"cid:{cid}",
                html,
            )

            self.assertEqual(
                image.get_content_disposition(),
                "inline",
            )

    def test_unsupported_icon(self):

        with self.assertRaises(service.EmailTemplateError):

            service.build_branded_email(
                recipient=TEST_EMAIL,
                subject="Test",
                text_body="Test",
                context=self.make_context(),
                icon_type="invalid",
                settings=self.settings,
            )


# ==================================================
# 6. SMTP DELIVERY - 5 TESTS
# ==================================================

class TestEmailDelivery(EmailServiceTestCase):

    @patch("backend.email_service.smtplib.SMTP_SSL")
    def test_successful_ssl_delivery(self, smtp):

        server = smtp.return_value.__enter__.return_value

        server.send_message.return_value = {}

        service.send_email(
            recipient=TEST_EMAIL,
            subject="Test",
            text_body="Test message",
            settings=self.settings,
        )

        smtp.assert_called_once()

        server.auth.assert_called_once()
        server.send_message.assert_called_once()

    @patch("backend.email_service.smtplib.SMTP")
    def test_starttls_delivery(self, smtp):

        settings = replace(
            self.settings,
            port=587,
            use_ssl=False,
            use_starttls=True,
        )

        server = smtp.return_value.__enter__.return_value

        server.send_message.return_value = {}

        service.send_email(
            recipient=TEST_EMAIL,
            subject="Test",
            text_body="Test message",
            settings=settings,
        )

        server.starttls.assert_called_once()

        self.assertEqual(
            server.ehlo.call_count,
            2,
        )

        server.auth.assert_called_once()
        server.send_message.assert_called_once()

    @patch("backend.email_service.smtplib.SMTP_SSL")
    def test_authentication_failure(self, smtp):

        server = smtp.return_value.__enter__.return_value

        server.auth.side_effect = (
            smtplib.SMTPAuthenticationError(
                535,
                b"Authentication failed",
            )
        )

        with self.assertRaises(
            service.EmailDeliveryError
        ):

            service.send_email(
                recipient=TEST_EMAIL,
                subject="Test",
                text_body="Test",
                settings=self.settings,
            )

        server.send_message.assert_not_called()

    @patch("backend.email_service.smtplib.SMTP_SSL")
    def test_recipient_rejection(self, smtp):

        server = smtp.return_value.__enter__.return_value

        server.send_message.return_value = {
            TEST_EMAIL: (550, b"Rejected"),
        }

        with self.assertRaises(
            service.EmailDeliveryError
        ):

            service.send_email(
                recipient=TEST_EMAIL,
                subject="Test",
                text_body="Test",
                settings=self.settings,
            )

    @patch("backend.email_service.smtplib.SMTP_SSL")
    def test_connection_failure(self, smtp):

        smtp.side_effect = OSError(
            "Connection unavailable"
        )

        with self.assertRaises(
            service.EmailDeliveryError
        ):

            service.send_email(
                recipient=TEST_EMAIL,
                subject="Test",
                text_body="Test",
                settings=self.settings,
            )


# ==================================================
# 7. BUSINESS EMAILS - 6 TESTS
# ==================================================

class TestBusinessEmails(EmailServiceTestCase):

    def check_business_email(
        self,
        function,
        args,
        expected_icon,
        expected_content,
    ):

        with patch.object(
            service,
            "deliver_email_message",
        ) as delivery:

            function(*args)

            delivery.assert_called_once()

            message = delivery.call_args.args[0]

            html = message.get_body(
                preferencelist=("html",)
            ).get_content()

            text = message.get_body(
                preferencelist=("plain",)
            ).get_content()

            images = [
                part
                for part in message.walk()
                if part.get_content_maintype() == "image"
            ]

            filenames = {
                image.get_filename()
                for image in images
            }

            self.assertEqual(len(images), 3)

            self.assertIn(
                service.EMAIL_ICONS[expected_icon],
                filenames,
            )

            self.assertIn(
                expected_content,
                html,
            )

            self.assertIn(
                expected_content,
                text,
            )

            self.assertNotIn("${", html)

    def test_verification_email(self):

        self.check_business_email(
            service.send_verification_email,
            (TEST_EMAIL, "Nguyễn Văn A", TEST_TOKEN),
            "verify",
            TEST_TOKEN,
        )

    def test_password_reset_email(self):

        self.check_business_email(
            service.send_password_reset_email,
            (TEST_EMAIL, "Nguyễn Văn A", TEST_TOKEN),
            "reset",
            TEST_TOKEN,
        )

    def test_welcome_email(self):

        self.check_business_email(
            service.send_welcome_email,
            (TEST_EMAIL, "Nguyễn Văn A"),
            "welcome",
            "Nguyễn Văn A",
        )

    def test_password_changed_email(self):

        self.check_business_email(
            service.send_password_changed_email,
            (TEST_EMAIL, "Nguyễn Văn A"),
            "security",
            "/forgot-password",
        )

    def test_report_approved_email(self):

        self.check_business_email(
            service.send_report_approved_email,
            (TEST_EMAIL, "Nguyễn Văn A", "Ninh Kiều"),
            "approved",
            "Ninh Kiều",
        )

    def test_report_rejected_email(self):

        self.check_business_email(
            service.send_report_rejected_email,
            (
                TEST_EMAIL,
                "Nguyễn Văn A",
                "Ninh Kiều",
                "Thiếu hình ảnh minh chứng",
            ),
            "rejected",
            "Thiếu hình ảnh minh chứng",
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
