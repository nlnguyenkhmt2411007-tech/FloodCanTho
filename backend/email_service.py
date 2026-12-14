"""
FloodCanTho Email Service.

Version: 4.1

Features:
- Secure SMTP SSL/TLS and STARTTLS.
- Gmail application password authentication.
- UTF-8 text and HTML email.
- Reusable business templates.
- Inline CID brand assets.
- Trusted frontend URL configuration.
- Account and community email notifications.
"""

import os
import re
import ssl
import smtplib

from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import urlsplit, urlencode

from dotenv import dotenv_values
from email_validator import validate_email, EmailNotValidError


# ==================================================
# 1. PATH CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent

ENV_PATH = ROOT_DIR / ".env"

TEMPLATE_DIR = BASE_DIR / "email_templates"
EMAIL_ASSETS_DIR = BASE_DIR / "email_assets"


# ==================================================
# 2. EXCEPTIONS
# ==================================================

class EmailServiceError(Exception):
    """Base email service exception."""


class EmailConfigurationError(EmailServiceError):
    """Invalid application or SMTP configuration."""


class EmailDisabledError(EmailServiceError):
    """Email service is disabled."""


class EmailTemplateError(EmailServiceError):
    """Invalid email template or asset."""


class EmailDeliveryError(EmailServiceError):
    """Email delivery failed."""


# ==================================================
# 3. ENVIRONMENT CONFIGURATION
# ==================================================

def load_environment() -> dict:
    """Load environment with system variables taking priority."""

    return {
        **dotenv_values(ENV_PATH),
        **os.environ,
    }


def parse_bool(value: str) -> bool:

    value = str(value).strip().lower()

    if value in {"true", "1", "yes"}:
        return True

    if value in {"false", "0", "no"}:
        return False

    raise EmailConfigurationError(
        "Invalid boolean configuration"
    )


def normalize_email(value: str) -> str:

    try:
        result = validate_email(
            value,
            check_deliverability=False,
            allow_smtputf8=False,
        )

        return result.ascii_email

    except EmailNotValidError:
        raise EmailConfigurationError(
            "Invalid email address"
        ) from None


# ==================================================
# 4. SMTP SETTINGS
# ==================================================

@dataclass(frozen=True)
class SMTPSettings:

    enabled: bool
    host: str
    port: int

    use_ssl: bool
    use_starttls: bool

    username: str
    password: str = field(repr=False)

    from_email: str
    from_name: str

    timeout: int


def load_smtp_settings() -> SMTPSettings:

    config = load_environment()

    def get_value(key, default=""):

        value = config.get(key)

        if value is None:
            value = default

        return str(value).strip()

    enabled = parse_bool(
        get_value("SMTP_ENABLED", "false")
    )

    if not enabled:
        raise EmailDisabledError(
            "Email service is disabled"
        )

    try:
        port = int(get_value("SMTP_PORT", "465"))
        timeout = int(get_value("SMTP_TIMEOUT", "30"))

    except ValueError:
        raise EmailConfigurationError(
            "Invalid SMTP port or timeout"
        ) from None

    host = get_value("SMTP_HOST")

    password = config.get("SMTP_PASSWORD") or ""

    if host.lower() == "smtp.gmail.com":
        password = "".join(password.split())

    settings = SMTPSettings(
        enabled=enabled,
        host=host,
        port=port,

        use_ssl=parse_bool(
            get_value("SMTP_SSL", "true")
        ),

        use_starttls=parse_bool(
            get_value("SMTP_STARTTLS", "false")
        ),

        username=get_value("SMTP_USERNAME"),
        password=password,

        from_email=get_value("SMTP_FROM_EMAIL"),

        from_name=get_value(
            "SMTP_FROM_NAME",
            "FloodCanTho",
        ),

        timeout=timeout,
    )

    validate_smtp_settings(settings)

    return settings


def validate_smtp_settings(
    settings: SMTPSettings,
) -> None:

    if not settings.enabled:
        raise EmailDisabledError(
            "Email service is disabled"
        )

    if not settings.host:
        raise EmailConfigurationError(
            "Missing SMTP host"
        )

    if not 1 <= settings.port <= 65535:
        raise EmailConfigurationError(
            "Invalid SMTP port"
        )

    if not 1 <= settings.timeout <= 120:
        raise EmailConfigurationError(
            "Invalid SMTP timeout"
        )

    if settings.use_ssl == settings.use_starttls:
        raise EmailConfigurationError(
            "Exactly one secure SMTP mode is required"
        )

    if not settings.username or not settings.password:
        raise EmailConfigurationError(
            "Missing SMTP credentials"
        )

    normalize_email(settings.username)
    normalize_email(settings.from_email)

    if (
        not settings.from_name.strip()
        or len(settings.from_name) > 150
        or any(ord(c) < 32 for c in settings.from_name)
        or "\x7f" in settings.from_name
    ):
        raise EmailConfigurationError(
            "Invalid sender name"
        )

    if settings.host.lower() == "smtp.gmail.com":

        if len(settings.password) != 16:
            raise EmailConfigurationError(
                "Invalid Gmail app password length"
            )

        if (
            settings.username.casefold()
            != settings.from_email.casefold()
        ):
            raise EmailConfigurationError(
                "Gmail sender must match SMTP account"
            )

        if settings.use_ssl and settings.port != 465:
            raise EmailConfigurationError(
                "Gmail SSL requires port 465"
            )

        if settings.use_starttls and settings.port != 587:
            raise EmailConfigurationError(
                "Gmail STARTTLS requires port 587"
            )


# ==================================================
# 5. APPLICATION SETTINGS
# ==================================================

@dataclass(frozen=True)
class ApplicationSettings:

    app_name: str
    environment: str
    frontend_base_url: str


LOCAL_HOSTS = frozenset({
    "localhost",
    "127.0.0.1",
    "::1",
})


def parse_safe_url(value: str):

    if (
        not isinstance(value, str)
        or not value
        or len(value) > 4096
        or "\\" in value
        or any(ord(c) <= 32 for c in value)
        or "\x7f" in value
    ):
        raise EmailConfigurationError(
            "Invalid application URL"
        )

    try:

        parsed = urlsplit(value)

        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise ValueError

        _ = parsed.port

    except ValueError:
        raise EmailConfigurationError(
            "Invalid application URL"
        ) from None

    return parsed


def url_origin(parsed) -> tuple:

    port = parsed.port

    if port is None:
        port = 443 if parsed.scheme == "https" else 80

    return (
        parsed.scheme,
        parsed.hostname.casefold(),
        port,
    )


def load_application_settings() -> ApplicationSettings:

    config = load_environment()

    app_name = str(
        config.get("APP_NAME") or "FloodCanTho"
    ).strip()

    environment = str(
        config.get("APP_ENV") or ""
    ).strip().lower()

    frontend = str(
        config.get("FRONTEND_BASE_URL") or ""
    ).strip().rstrip("/")

    if environment not in {"development", "production"}:
        raise EmailConfigurationError(
            "Invalid application environment"
        )

    parsed = parse_safe_url(frontend)

    if (
        parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise EmailConfigurationError(
            "Frontend URL must contain only an origin"
        )

    if parsed.scheme != "https":

        if (
            environment != "development"
            or parsed.hostname not in LOCAL_HOSTS
        ):
            raise EmailConfigurationError(
                "HTTPS is required outside local development"
            )

    if (
        environment == "production"
        and parsed.hostname in LOCAL_HOSTS
    ):
        raise EmailConfigurationError(
            "Production frontend cannot use localhost"
        )

    return ApplicationSettings(
        app_name=app_name,
        environment=environment,
        frontend_base_url=frontend,
    )


# ==================================================
# 6. TRUSTED ACTION LINKS
# ==================================================

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{64}")

ALLOWED_ACTION_PATHS = frozenset({
    "/",
    "/login",
    "/verify-email",
    "/reset-password",
    "/forgot-password",
    "/account",
    "/account/reports",
})


def validate_action_url(
    action_url: str,
    application: ApplicationSettings | None = None,
) -> None:
    """Validate trusted frontend links and token fragments."""

    application = application or load_application_settings()

    try:

        parsed = parse_safe_url(action_url)

        trusted = parse_safe_url(
            application.frontend_base_url
        )

        if application.environment not in {
            "development", "production"
        }:
            raise ValueError

        if url_origin(parsed) != url_origin(trusted):
            raise ValueError

        if parsed.path not in ALLOWED_ACTION_PATHS:
            raise ValueError

        if parsed.query or "?" in action_url:
            raise ValueError

        if (
            application.environment == "production"
            and parsed.hostname in LOCAL_HOSTS
        ):
            raise ValueError

        if parsed.scheme != "https":

            if (
                application.environment != "development"
                or parsed.hostname not in LOCAL_HOSTS
            ):
                raise ValueError

        token_paths = {
            "/verify-email",
            "/reset-password",
        }

        if parsed.path in token_paths:

            # Exactly one token with 64 URL-safe characters.
            if re.fullmatch(
                r"token=[A-Za-z0-9_-]{64}",
                parsed.fragment,
            ) is None:
                raise ValueError

        else:

            # Non-token pages must not contain fragments.
            if parsed.fragment or "#" in action_url:
                raise ValueError

    except (ValueError, EmailConfigurationError):
        raise EmailTemplateError(
            "Untrusted email action URL"
        ) from None


def build_action_url(
    path: str,
    token: str | None = None,
) -> str:

    if path not in ALLOWED_ACTION_PATHS:
        raise EmailTemplateError(
            "Unsupported email action path"
        )

    token_paths = {
        "/verify-email",
        "/reset-password",
    }

    if path in token_paths:

        if (
            not isinstance(token, str)
            or TOKEN_PATTERN.fullmatch(token) is None
        ):
            raise EmailTemplateError(
                "Invalid action token"
            )

    elif token is not None:
        raise EmailTemplateError(
            "Token not allowed for this action"
        )

    application = load_application_settings()

    url = (
        application.frontend_base_url + path
    )

    if token is not None:

        url += "#" + urlencode({
            "token": token,
        })

    validate_action_url(url, application)

    return url


# ==================================================
# 7. EMAIL TEMPLATES
# ==================================================

ALLOWED_TEMPLATES = frozenset({
    "base.html",
    "verify_email.html",
    "reset_password.html",
    "welcome.html",
    "password_changed.html",
    "report_approved.html",
    "report_rejected.html",
})


def load_email_template(
    template_name: str,
) -> str:

    if template_name not in ALLOWED_TEMPLATES:
        raise EmailTemplateError(
            "Unsupported email template"
        )

    try:
        source = (
            TEMPLATE_DIR / template_name
        ).read_text(encoding="utf-8")

    except (OSError, UnicodeError):
        raise EmailTemplateError(
            "Unable to read email template"
        ) from None

    if not source.strip():
        raise EmailTemplateError(
            "Email template is empty"
        )

    return source


def render_template(
    template_name: str,
    context: dict,
) -> str:

    source = load_email_template(template_name)

    safe_context = {
        key: escape(str(value), quote=True)
        for key, value in context.items()
    }

    try:
        return Template(source).substitute(
            safe_context
        )

    except (KeyError, ValueError):
        raise EmailTemplateError(
            "Unable to render email template"
        ) from None


def render_business_content(
    template_name: str,
    context: dict | None = None,
) -> str:
    """
    Render plain business content.

    HTML escaping is performed later by the base template.
    """

    if template_name == "base.html":
        raise EmailTemplateError(
            "Invalid business template"
        )

    source = load_email_template(template_name)

    values = {
        key: str(value)
        for key, value in (context or {}).items()
    }

    try:

        content = Template(source).substitute(values)

    except (KeyError, ValueError):
        raise EmailTemplateError(
            "Unable to render business content"
        ) from None

    return " ".join(content.split())


# ==================================================
# 8. EMAIL MESSAGE BUILDER
# ==================================================

def build_email_message(
    recipient: str,
    subject: str,
    text_body: str,
    html_body: str | None = None,
    settings: SMTPSettings | None = None,
) -> EmailMessage:

    settings = settings or load_smtp_settings()

    validate_smtp_settings(settings)

    recipient = normalize_email(recipient)
    sender = normalize_email(settings.from_email)

    subject = subject.strip()

    if (
        not subject
        or len(subject) > 200
        or any(ord(c) < 32 for c in subject)
        or "\x7f" in subject
    ):
        raise EmailServiceError(
            "Invalid email subject"
        )

    if not text_body.strip():
        raise EmailServiceError(
            "Email text body is empty"
        )

    message = EmailMessage()

    message["From"] = formataddr(
        (settings.from_name, sender),
        charset="utf-8",
    )

    message["To"] = recipient
    message["Subject"] = subject

    message["Date"] = formatdate(
        localtime=False,
        usegmt=True,
    )

    message["Message-ID"] = make_msgid(
        domain=sender.rsplit("@", 1)[1]
    )

    message.set_content(
        text_body,
        charset="utf-8",
    )

    if html_body:
        message.add_alternative(
            html_body,
            subtype="html",
            charset="utf-8",
        )

    return message


# ==================================================
# 9. SMTP AUTHENTICATION
# ==================================================

def authenticate_smtp(
    server,
    settings: SMTPSettings,
) -> None:

    if settings.host.lower() == "smtp.gmail.com":

        server.user = settings.username
        server.password = settings.password

        server.auth(
            "LOGIN",
            server.auth_login,
            initial_response_ok=False,
        )

    else:

        server.login(
            settings.username,
            settings.password,
        )


# ==================================================
# 10. SHARED SMTP DELIVERY
# ==================================================

def deliver_email_message(
    message: EmailMessage,
    settings: SMTPSettings | None = None,
) -> None:

    settings = settings or load_smtp_settings()

    validate_smtp_settings(settings)

    tls_context = ssl.create_default_context()

    try:

        if settings.use_ssl:

            connection = smtplib.SMTP_SSL(
                settings.host,
                settings.port,
                timeout=settings.timeout,
                context=tls_context,
            )

        else:

            connection = smtplib.SMTP(
                settings.host,
                settings.port,
                timeout=settings.timeout,
            )

        with connection as server:

            server.ehlo()

            if settings.use_starttls:

                server.starttls(
                    context=tls_context
                )

                server.ehlo()

            authenticate_smtp(
                server,
                settings,
            )

            refused = server.send_message(message)

            if refused:
                raise EmailDeliveryError(
                    "Email recipient rejected"
                )

    except smtplib.SMTPAuthenticationError:
        raise EmailDeliveryError(
            "SMTP authentication failed"
        ) from None

    except smtplib.SMTPRecipientsRefused:
        raise EmailDeliveryError(
            "Email recipient rejected"
        ) from None

    except (OSError, smtplib.SMTPException):
        raise EmailDeliveryError(
            "SMTP email delivery failed"
        ) from None


def _use_brevo() -> bool:
    provider = str(load_environment().get("EMAIL_PROVIDER") or "smtp").strip().lower()
    if provider not in {"smtp", "brevo"}:
        raise EmailConfigurationError("Unsupported EMAIL_PROVIDER")
    return provider == "brevo"


def _send_brevo(recipient: str, subject: str, text_body: str, html_body: str | None = None) -> None:
    import requests

    config = load_environment()
    key = str(config.get("BREVO_API_KEY") or "").strip()
    if not key:
        raise EmailConfigurationError("Missing BREVO_API_KEY")
    sender = normalize_email(str(config.get("BREVO_FROM_EMAIL") or ""))
    recipient = normalize_email(recipient)
    name = str(config.get("BREVO_FROM_NAME") or "FloodCanTho").strip()
    if not name or len(name) > 150 or any(ord(c) < 32 or ord(c) == 127 for c in name):
        raise EmailConfigurationError("Invalid Brevo sender name")
    subject = subject.strip()
    if not subject or len(subject) > 200 or any(ord(c) < 32 or ord(c) == 127 for c in subject):
        raise EmailServiceError("Invalid email subject")
    if not text_body.strip():
        raise EmailServiceError("Email text body is empty")
    payload = {
        "sender": {"email": sender, "name": name},
        "to": [{"email": recipient}],
        "subject": subject,
        "textContent": text_body,
        "htmlContent": html_body or "<html><body><pre>" + escape(text_body) + "</pre></body></html>",
    }
    try:
        response = requests.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": key, "accept": "application/json"},
            json=payload, timeout=(5, 30), allow_redirects=False,
        )
        if response.status_code != 201:
            raise EmailDeliveryError(f"Brevo delivery rejected (HTTP {response.status_code})")
        if not response.json().get("messageId"):
            raise EmailDeliveryError("Brevo did not return a message ID")
    except (requests.RequestException, ValueError, AttributeError):
        raise EmailDeliveryError("Brevo delivery failed") from None


def _send_brevo_branded(recipient: str, subject: str, text_body: str, context: dict, icon_type: str) -> None:
    if icon_type not in EMAIL_ICONS:
        raise EmailTemplateError("Unsupported email icon")
    validate_action_url(context.get("action_url", ""))
    origin = load_application_settings().frontend_base_url
    if urlsplit(origin).scheme != "https":
        raise EmailConfigurationError("Brevo brand images require a public HTTPS frontend")
    prefix = origin.rstrip("/") + "/email-assets/"
    html_body = render_template("base.html", {
        **context,
        "header_src": prefix + "header_branded_v2.jpg",
        "icon_src": prefix + EMAIL_ICONS[icon_type],
        "footer_src": prefix + "footer_wave.png",
    })
    _send_brevo(recipient, subject, text_body, html_body)


def send_email(
    recipient: str,
    subject: str,
    text_body: str,
    html_body: str | None = None,
    settings: SMTPSettings | None = None,
) -> None:

    if settings is None and _use_brevo():
        return _send_brevo(recipient, subject, text_body, html_body)

    settings = settings or load_smtp_settings()

    message = build_email_message(
        recipient=recipient,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        settings=settings,
    )

    deliver_email_message(message, settings)


# ==================================================
# 11. EMAIL ASSETS
# ==================================================

EMAIL_ICONS = {
    "verify": "icon_verify.png",
    "reset": "icon_reset.png",
    "welcome": "icon_welcome.png",
    "security": "icon_security.png",
    "approved": "icon_approved.png",
    "rejected": "icon_rejected.png",
}

ALLOWED_EMAIL_ASSETS = frozenset({
    "header_branded_v2.jpg",
    "footer_wave.png",
    *EMAIL_ICONS.values(),
})

MAX_ASSET_SIZE = 1024 * 1024


def read_email_asset(filename: str) -> bytes:

    if filename not in ALLOWED_EMAIL_ASSETS:
        raise EmailTemplateError(
            "Unsupported email asset"
        )

    path = EMAIL_ASSETS_DIR / filename

    try:

        if path.stat().st_size > MAX_ASSET_SIZE:
            raise EmailTemplateError(
                "Invalid email asset size"
            )

        content = path.read_bytes()

    except OSError:
        raise EmailTemplateError(
            "Email asset not found"
        ) from None

    if not content or len(content) > MAX_ASSET_SIZE:
        raise EmailTemplateError(
            "Invalid email asset size"
        )

    return content


# ==================================================
# 12. BRANDED EMAIL WITH CID IMAGES
# ==================================================

def build_branded_email(
    recipient: str,
    subject: str,
    text_body: str,
    context: dict,
    icon_type: str = "verify",
    settings: SMTPSettings | None = None,
) -> EmailMessage:

    if icon_type not in EMAIL_ICONS:
        raise EmailTemplateError(
            "Unsupported email icon"
        )

    validate_action_url(
        context.get("action_url", "")
    )

    assets = {

        "header_src": (
            "header_branded_v2.jpg",
            "jpeg",
        ),

        "icon_src": (
            EMAIL_ICONS[icon_type],
            "png",
        ),

        "footer_src": (
            "footer_wave.png",
            "png",
        ),
    }

    template_context = dict(context)

    inline_images = []

    for key, (filename, subtype) in assets.items():

        content_id = make_msgid(
            domain="floodcantho.invalid"
        )

        template_context[key] = (
            f"cid:{content_id[1:-1]}"
        )

        inline_images.append({
            "filename": filename,
            "subtype": subtype,
            "cid": content_id,
            "content": read_email_asset(filename),
        })

    html_body = render_template(
        "base.html",
        template_context,
    )

    message = build_email_message(
        recipient=recipient,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        settings=settings,
    )

    html_part = message.get_payload()[-1]

    for image in inline_images:

        html_part.add_related(
            image["content"],
            maintype="image",
            subtype=image["subtype"],
            cid=image["cid"],
            filename=image["filename"],
            disposition="inline",
        )

    return message


def send_branded_email(
    recipient: str,
    subject: str,
    text_body: str,
    context: dict,
    icon_type: str = "verify",
    settings: SMTPSettings | None = None,
) -> None:

    if settings is None and _use_brevo():
        return _send_brevo_branded(recipient, subject, text_body, context, icon_type)

    settings = settings or load_smtp_settings()

    message = build_branded_email(
        recipient=recipient,
        subject=subject,
        text_body=text_body,
        context=context,
        icon_type=icon_type,
        settings=settings,
    )

    deliver_email_message(message, settings)


# ==================================================
# 13. BUSINESS EMAIL BUILDER
# ==================================================

def normalize_content(
    value: str,
    max_length: int,
) -> str:

    if not isinstance(value, str):
        raise EmailTemplateError(
            "Invalid business content"
        )

    value = " ".join(value.split())

    if not value or len(value) > max_length:
        raise EmailTemplateError(
            "Invalid business content length"
        )

    return value


def send_business_email(
    *,
    recipient: str,
    full_name: str,
    title: str,
    template_name: str,
    icon_type: str,
    action_url: str,
    action_label: str,
    information: str,
    security_notice: str,
    variables: dict | None = None,
) -> None:

    full_name = normalize_content(
        full_name,
        max_length=150,
    )

    message = render_business_content(
        template_name,
        variables,
    )

    context = {

        "title": title,
        "full_name": full_name,
        "message": message,

        "action_url": action_url,
        "action_label": action_label,

        "information": information,
        "security_notice": security_notice,

        "year": datetime.now(timezone.utc).year,
    }

    text_body = (
        f"Xin chào, {full_name}!\n\n"
        f"{message}\n\n"
        f"{action_label}:\n"
        f"{action_url}\n\n"
        f"{information}\n\n"
        f"{security_notice}\n\n"
        "Trân trọng,\n"
        "Đội ngũ FloodCanTho"
    )

    send_branded_email(
        recipient=recipient,
        subject=f"FloodCanTho - {title}",
        text_body=text_body,
        context=context,
        icon_type=icon_type,
    )


# ==================================================
# 14. ACCOUNT VERIFICATION EMAIL
# ==================================================

def send_verification_email(
    recipient: str,
    full_name: str,
    token: str,
) -> None:
    """
    Send an email verification link allowing the
    email owner to establish a personal password.
    """

    send_business_email(
        recipient=recipient,
        full_name=full_name,

        title="Xác minh email và thiết lập mật khẩu",

        template_name="verify_email.html",

        icon_type="verify",

        action_url=build_action_url(
            "/verify-email",
            token,
        ),

        action_label="Xác minh và thiết lập mật khẩu",

        information=(
            "Liên kết có hiệu lực trong 24 giờ "
            "và chỉ được sử dụng một lần. "
            "Mật khẩu phải có từ 12 đến 128 ký tự."
        ),

        security_notice=(
            "Nếu bạn không yêu cầu đăng ký tài khoản "
            "FloodCanTho, vui lòng bỏ qua email này. "
            "Không chia sẻ liên kết xác minh "
            "cho bất kỳ ai."
        ),
    )


# ==================================================
# 15. PASSWORD RESET EMAIL
# ==================================================

def send_password_reset_email(
    recipient: str,
    full_name: str,
    token: str,
) -> None:

    send_business_email(
        recipient=recipient,
        full_name=full_name,

        title="Khôi phục mật khẩu",

        template_name="reset_password.html",

        icon_type="reset",

        action_url=build_action_url(
            "/reset-password",
            token,
        ),

        action_label="Đặt lại mật khẩu",

        information=(
            "Liên kết đặt lại mật khẩu có hiệu lực "
            "trong 30 phút và chỉ được sử dụng một lần."
        ),

        security_notice=(
            "Nếu bạn không yêu cầu đặt lại mật khẩu, "
            "vui lòng bỏ qua email này."
        ),
    )


# ==================================================
# 16. WELCOME EMAIL
# ==================================================

def send_welcome_email(
    recipient: str,
    full_name: str,
) -> None:

    send_business_email(
        recipient=recipient,
        full_name=full_name,

        title="Chào mừng đến với FloodCanTho",

        template_name="welcome.html",

        icon_type="welcome",

        action_url=build_action_url("/"),

        action_label="Khám phá FloodCanTho",

        information=(
            "Tài khoản của bạn đã được kích hoạt. "
            "Hãy cùng đóng góp thông tin hữu ích "
            "cho cộng đồng."
        ),

        security_notice=(
            "Không chia sẻ mật khẩu hoặc thông tin "
            "đăng nhập của bạn cho người khác."
        ),
    )


# ==================================================
# 17. PASSWORD CHANGED EMAIL
# ==================================================

def send_password_changed_email(
    recipient: str,
    full_name: str,
) -> None:

    send_business_email(
        recipient=recipient,
        full_name=full_name,

        title="Mật khẩu đã được thay đổi",

        template_name="password_changed.html",

        icon_type="security",

        action_url=build_action_url(
            "/forgot-password"
        ),

        action_label="Bảo vệ tài khoản",

        information=(
            "Các phiên đăng nhập trước đó đã được "
            "kết thúc để bảo vệ tài khoản."
        ),

        security_notice=(
            "Nếu bạn không thực hiện thay đổi này, "
            "hãy khôi phục mật khẩu ngay."
        ),
    )


# ==================================================
# 18. REPORT APPROVED EMAIL
# ==================================================

def send_report_approved_email(
    recipient: str,
    full_name: str,
    location_name: str,
) -> None:

    location_name = normalize_content(
        location_name,
        max_length=250,
    )

    send_business_email(
        recipient=recipient,
        full_name=full_name,

        title="Phản ánh của bạn đã được duyệt",

        template_name="report_approved.html",

        icon_type="approved",

        action_url=build_action_url(
            "/account/reports"
        ),

        action_label="Xem phản ánh của tôi",

        information=(
            "Trạng thái kiểm duyệt: Đã phê duyệt."
        ),

        security_notice=(
            "Thông tin phản ánh cộng đồng được "
            "quản lý riêng với dữ liệu mô phỏng "
            "và kết quả phân tích học máy."
        ),

        variables={
            "location_name": location_name,
        },
    )


# ==================================================
# 19. REPORT REJECTED EMAIL
# ==================================================

def send_report_rejected_email(
    recipient: str,
    full_name: str,
    location_name: str,
    rejection_reason: str,
) -> None:

    location_name = normalize_content(
        location_name,
        max_length=250,
    )

    rejection_reason = normalize_content(
        rejection_reason,
        max_length=2000,
    )

    send_business_email(
        recipient=recipient,
        full_name=full_name,

        title="Kết quả kiểm duyệt phản ánh",

        template_name="report_rejected.html",

        icon_type="rejected",

        action_url=build_action_url(
            "/account/reports"
        ),

        action_label="Xem chi tiết phản ánh",

        information=(
            "Trạng thái kiểm duyệt: Chưa được chấp thuận."
        ),

        security_notice=(
            "Vui lòng kiểm tra lại nội dung "
            "và bổ sung thông tin chính xác "
            "trước khi gửi phản ánh mới."
        ),

        variables={
            "location_name": location_name,
            "rejection_reason": rejection_reason,
        },
    )
