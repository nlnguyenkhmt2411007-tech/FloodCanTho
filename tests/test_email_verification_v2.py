"""
FloodCanTho Email Verification V2 Unit Tests.

Coverage:
- Vietnamese Unicode content.
- Password establishment instructions.
- Verification token security.
- HTML and plain-text MIME content.
- Inline CID branding assets.
- Email header encoding.

All email deliveries are mocked.
No real SMTP connection is established.
"""

import unittest

from email import policy
from email.parser import BytesParser
from urllib.parse import urlsplit
from unittest.mock import patch

from backend import email_service as service


# ==================================================
# 01. TEST CONFIGURATION
# ==================================================

TEST_EMAIL = "member@example.com"

TEST_NAME = "Nguy\u1ec5n V\u0103n A"

TEST_TOKEN = "A" * 64

TEST_FRONTEND = "http://localhost:3000"

EXPECTED_TITLE = (
    "X\u00e1c minh email v\u00e0 "
    "thi\u1ebft l\u1eadp m\u1eadt kh\u1ea9u"
)

EXPECTED_ACTION = (
    "X\u00e1c minh v\u00e0 "
    "thi\u1ebft l\u1eadp m\u1eadt kh\u1ea9u"
)

EXPECTED_PASSWORD = (
    "thi\u1ebft l\u1eadp m\u1eadt kh\u1ea9u"
)

EXPECTED_SIGNATURE = (
    "\u0110\u1ed9i ng\u0169 FloodCanTho"
)

EXPECTED_SECURITY = (
    "Kh\u00f4ng chia s\u1ebb"
)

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


# ==================================================
# 02. TEST ENVIRONMENT
# ==================================================

class TestEmailVerificationV2(unittest.TestCase):

    def setUp(self):

        environment_patch = patch.object(
            service,
            "load_environment",
            return_value=dict(TEST_ENV),
        )

        environment_patch.start()

        self.addCleanup(
            environment_patch.stop
        )

        delivery_patch = patch.object(
            service,
            "deliver_email_message",
        )

        self.delivery = delivery_patch.start()

        self.addCleanup(
            delivery_patch.stop
        )

        service.send_verification_email(
            recipient=TEST_EMAIL,
            full_name=TEST_NAME,
            token=TEST_TOKEN,
        )

        self.delivery.assert_called_once()

        original = self.delivery.call_args.args[0]

        self.message = BytesParser(
            policy=policy.default
        ).parsebytes(
            original.as_bytes()
        )

        self.text_part = self.message.get_body(
            preferencelist=("plain",)
        )

        self.html_part = self.message.get_body(
            preferencelist=("html",)
        )

        self.assertIsNotNone(self.text_part)

        self.assertIsNotNone(self.html_part)

        self.text = self.text_part.get_content()

        self.html = self.html_part.get_content()


    # ==============================================
    # 03. VIETNAMESE CONTENT
    # ==============================================

    def test_01_vietnamese_subject(self):

        self.assertEqual(
            str(self.message["Subject"]),
            "FloodCanTho - " + EXPECTED_TITLE,
        )


    def test_02_vietnamese_title(self):

        self.assertIn(
            EXPECTED_TITLE,
            self.html,
        )


    def test_03_vietnamese_recipient_name(self):

        self.assertIn(
            TEST_NAME,
            self.text,
        )

        self.assertIn(
            TEST_NAME,
            self.html,
        )


    def test_04_password_establishment_instructions(self):

        for content in (
            self.text,
            self.html,
        ):

            with self.subTest():

                self.assertIn(
                    EXPECTED_PASSWORD,
                    content,
                )

                self.assertIn(
                    "k\u00edch ho\u1ea1t",
                    content,
                )

                self.assertIn(
                    EXPECTED_ACTION,
                    content,
                )


    def test_05_expiration_and_password_requirements(self):

        for content in (
            self.text,
            self.html,
        ):

            with self.subTest():

                self.assertIn(
                    "24 gi\u1edd",
                    content,
                )

                self.assertIn(
                    "m\u1ed9t l\u1ea7n",
                    content,
                )

                self.assertIn(
                    "12 \u0111\u1ebfn 128",
                    content,
                )


    def test_06_security_notice_and_signature(self):

        self.assertIn(
            EXPECTED_SECURITY,
            self.text,
        )

        self.assertIn(
            EXPECTED_SECURITY,
            self.html,
        )

        self.assertIn(
            "b\u1ecf qua email",
            self.text,
        )

        self.assertIn(
            EXPECTED_SIGNATURE,
            self.text,
        )


    # ==============================================
    # 04. VERIFICATION LINK SECURITY
    # ==============================================

    def test_07_secure_verification_url(self):

        url = service.build_action_url(
            "/verify-email",
            TEST_TOKEN,
        )

        parsed = urlsplit(url)

        self.assertEqual(
            parsed.path,
            "/verify-email",
        )

        self.assertEqual(
            parsed.query,
            "",
        )

        self.assertEqual(
            parsed.fragment,
            "token=" + TEST_TOKEN,
        )

        self.assertIn(
            url,
            self.text,
        )

        self.assertIn(
            url,
            self.html,
        )

        service.validate_action_url(url)


    # ==============================================
    # 05. MIME AND UNICODE INTEGRITY
    # ==============================================

    def test_08_utf8_mime_encoding(self):

        self.assertEqual(
            self.text_part.get_content_charset(),
            "utf-8",
        )

        self.assertEqual(
            self.html_part.get_content_charset(),
            "utf-8",
        )

        for content in (
            self.text,
            self.html,
            str(self.message["Subject"]),
        ):

            with self.subTest():

                self.assertNotIn(
                    "\ufffd",
                    content,
                )


    def test_09_no_corrupted_business_content(self):

        with patch.object(
            service,
            "send_branded_email",
        ) as sender:

            service.send_verification_email(
                recipient=TEST_EMAIL,
                full_name=TEST_NAME,
                token=TEST_TOKEN,
            )

            sender.assert_called_once()

        arguments = sender.call_args.kwargs

        context = arguments["context"]

        fields = (
            "title",
            "full_name",
            "message",
            "action_label",
            "information",
            "security_notice",
        )

        for field in fields:

            with self.subTest(field=field):

                self.assertNotIn(
                    "?",
                    context[field],
                )

                self.assertNotIn(
                    "\ufffd",
                    context[field],
                )

        self.assertEqual(
            context["title"],
            EXPECTED_TITLE,
        )

        self.assertEqual(
            context["action_label"],
            EXPECTED_ACTION,
        )

        self.assertIn(
            EXPECTED_PASSWORD,
            context["message"],
        )


    # ==============================================
    # 06. BRANDING ASSETS
    # ==============================================

    def test_10_inline_branding_assets(self):

        images = [
            part
            for part in self.message.walk()
            if part.get_content_maintype() == "image"
        ]

        self.assertEqual(
            len(images),
            3,
        )

        filenames = {
            image.get_filename()
            for image in images
        }

        self.assertIn(
            service.EMAIL_ICONS["verify"],
            filenames,
        )

        for image in images:

            with self.subTest(
                filename=image.get_filename()
            ):

                content_id = image["Content-ID"]

                self.assertIsNotNone(content_id)

                cid = str(content_id)[1:-1]

                self.assertIn(
                    "cid:" + cid,
                    self.html,
                )

                self.assertEqual(
                    image.get_content_disposition(),
                    "inline",
                )

        self.assertNotIn(
            "${",
            self.html,
        )


# ==================================================
# 07. MAIN
# ==================================================

if __name__ == "__main__":

    unittest.main(verbosity=2)
