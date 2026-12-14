"""
FloodCanTho Authentication API.

Version: 1.0

Responsibilities:
- Email registration and verification.
- Email and Google authentication.
- Cookie-based session management.
- Password reset and change.
- User profile management.
- Origin validation and rate limiting.
- Sanitized HTTP error responses.

Authentication secrets must never appear in public
JSON responses or application logs.
"""

import hashlib
import logging

from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
)

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from pydantic import (
    Field,
    SecretStr,
    StrictBool,
)

from backend import auth_service as auth
from backend import email_service as email
from backend import auth_rate_limit as rate

from backend.auth_schemas import (
    RegisterRequest,
    VerifyEmailRequest,
    ResendVerificationRequest,
    LoginRequest,
    GoogleLoginRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    ChangePasswordRequest,
    UpdateProfileRequest,
    RegisterResponse,
    AuthResponse,
    MessageResponse,
    UserResponse,
)

from backend.auth_dependencies import (
    CurrentUser,
    require_trusted_origin,
)

from backend.auth_config import (
    load_auth_api_settings,
)

from backend.auth_cookies import (
    set_session_cookie,
    clear_session_cookie,
    get_session_cookie,
    set_google_challenge_cookie,
    clear_google_challenge_cookie,
    get_google_challenge_cookie,
    apply_auth_response_headers,
)

from backend.google_account_service import (
    login_with_google,
    GoogleAccountConflictError,
    GoogleTermsRequiredError,
    GoogleAccountError,
)

from backend.google_challenge_service import (
    create_google_challenge,
    GoogleChallengeError,
)

from backend.google_auth_service import (
    GoogleAuthServiceError,
    GoogleAuthConfigurationError,
    GoogleAuthDisabledError,
    GoogleAuthUnavailableError,
)


logger = logging.getLogger(__name__)


# ==================================================
# 01. GOOGLE API REQUEST
# ==================================================

class GoogleLoginAPIRequest(GoogleLoginRequest):

    nonce: Annotated[
        SecretStr,
        Field(min_length=43, max_length=43),
    ]

    accept_terms: StrictBool = False

    remember_me: StrictBool = False


# ==================================================
# 02. SAFE AUTHENTICATION HTTP ROUTE
# ==================================================

class SafeAuthRoute(APIRoute):

    def get_route_handler(self):

        original_handler = super().get_route_handler()

        async def safe_handler(request: Request):

            try:

                response = await original_handler(
                    request
                )

            except RequestValidationError:

                # Never return raw Pydantic input,
                # request bodies or credential values.

                response = JSONResponse(
                    status_code=422,
                    content={
                        "detail": "Invalid authentication request."
                    },
                )

            except HTTPException as error:

                response = JSONResponse(
                    status_code=error.status_code,
                    content={
                        "detail": error.detail
                    },
                    headers=error.headers,
                )

            except Exception:

                # Do not log raw authentication
                # exceptions or request bodies.

                logger.error(
                    "Authentication request failed."
                )

                response = JSONResponse(
                    status_code=500,
                    content={
                        "detail": "Authentication service error."
                    },
                )

            apply_auth_response_headers(response)

            return response

        return safe_handler


# ==================================================
# 03. ROUTER CONFIGURATION
# ==================================================

router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
    route_class=SafeAuthRoute,
)


def mutation_dependencies(action=None):

    dependencies = [
        Depends(require_trusted_origin),
    ]

    if action is not None:

        dependencies.append(
            Depends(
                rate.rate_limit_dependency(action)
            )
        )

    return dependencies


# ==================================================
# 04. ACCOUNT-LEVEL RATE LIMITS
# ==================================================

EMAIL_DELIVERY_POLICY = rate.RateLimitPolicy(
    max_requests=3,
    window_seconds=900,
)

ACCOUNT_LOGIN_POLICY = rate.RateLimitPolicy(
    max_requests=20,
    window_seconds=900,
)

ACCOUNT_PASSWORD_POLICY = rate.RateLimitPolicy(
    max_requests=5,
    window_seconds=900,
)


def enforce_account_limit(
    action: str,
    identifier: str,
    policy: rate.RateLimitPolicy,
) -> None:

    identifier = identifier.strip().casefold()

    client_key = hashlib.sha256(
        identifier.encode("utf-8")
    ).hexdigest()

    result = rate.auth_rate_limiter.check(
        action=action,
        client_key=client_key,
        policy=policy,
    )

    if not result.allowed:

        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please try again later.",
            headers={
                "Retry-After": str(
                    result.retry_after
                ),
            },
        )


# ==================================================
# 05. SAFE EMAIL DELIVERY
# ==================================================

def deliver_notification(function, *args):

    try:

        function(*args)

    except email.EmailServiceError:

        # Keep responses consistent for existing
        # and non-existing email accounts.
        # Do not expose recipient, token or SMTP data.

        logger.warning(
            "Authentication email delivery failed."
        )


REGISTRATION_MESSAGE = (
    "If registration is available, "
    "verification instructions will be sent."
)

VERIFICATION_MESSAGE = (
    "If eligible, verification instructions "
    "will be sent."
)

RESET_MESSAGE = (
    "If eligible, password reset instructions "
    "will be sent."
)


# ==================================================
# 06. REGISTER
# ==================================================

@router.post(
    "/register",
    response_model=RegisterResponse,
    dependencies=mutation_dependencies("register"),
)
def register(data: RegisterRequest):

    enforce_account_limit(
        "account_email_delivery",
        str(data.email),
        EMAIL_DELIVERY_POLICY,
    )

    try:

        result = auth.register_user(data)

    except auth.DuplicateEmailError:

        return RegisterResponse(
            message=REGISTRATION_MESSAGE,
        )

    deliver_notification(
        email.send_verification_email,
        str(result.user.email),
        result.user.full_name,
        result.verification_token,
    )

    return RegisterResponse(
        message=REGISTRATION_MESSAGE,
    )


# ==================================================
# 07. VERIFY EMAIL
# ==================================================

@router.post(
    "/verify-email",
    response_model=MessageResponse,
    dependencies=mutation_dependencies(
        "verify_email"
    ),
)
def verify_email(data: VerifyEmailRequest):

    try:

        user = auth.verify_email(data)

    except auth.InvalidAuthTokenError:

        raise HTTPException(
            status_code=400,
            detail="Invalid or expired verification token.",
        ) from None

    deliver_notification(
        email.send_welcome_email,
        str(user.email),
        user.full_name,
    )

    return MessageResponse(
        message="Account activated successfully."
    )


# ==================================================
# 08. RESEND VERIFICATION
# ==================================================

@router.post(
    "/resend-verification",
    response_model=MessageResponse,
    dependencies=mutation_dependencies(
        "resend_verification"
    ),
)
def resend_verification(
    data: ResendVerificationRequest,
):

    enforce_account_limit(
        "account_email_delivery",
        str(data.email),
        EMAIL_DELIVERY_POLICY,
    )

    token = auth.resend_verification(
        str(data.email)
    )

    if token is not None:

        with auth.database_session() as connection:

            row = auth._get_user_by_email(
                connection,
                str(data.email),
            )

            user = (
                auth.build_user_response(row)
                if row is not None
                else None
            )

        if (
            user is not None
            and user.is_active
            and not user.email_verified
        ):

            deliver_notification(
                email.send_verification_email,
                str(user.email),
                user.full_name,
                token,
            )

    return MessageResponse(
        message=VERIFICATION_MESSAGE,
    )


# ==================================================
# 09. EMAIL LOGIN
# ==================================================

@router.post(
    "/login",
    response_model=AuthResponse,
    dependencies=mutation_dependencies("login"),
)
def login(
    data: LoginRequest,
    response: Response,
):

    enforce_account_limit(
        "account_login",
        str(data.email),
        ACCOUNT_LOGIN_POLICY,
    )

    settings = load_auth_api_settings()

    try:

        result = auth.login_user(data)

    except (
        auth.InvalidCredentialsError,
        auth.EmailNotVerifiedError,
        auth.AccountDisabledError,
    ):

        raise HTTPException(
            status_code=401,
            detail="Unable to authenticate account.",
        ) from None

    set_session_cookie(
        response,
        result.session_token,
        result.expires_at,
        remember_me=(
            data.remember_me
            and result.user.role == "member"
        ),
        settings=settings,
    )

    return AuthResponse(
        message="Login successful.",
        user=result.user,
    )


# ==================================================
# 10. GOOGLE CHALLENGE
# ==================================================

@router.post(
    "/google/challenge",
    dependencies=mutation_dependencies(
        "google_challenge"
    ),
)
def google_challenge(response: Response):

    settings = load_auth_api_settings()

    try:

        challenge = create_google_challenge()

    except (
        GoogleAuthDisabledError,
        GoogleAuthConfigurationError,
        GoogleAuthUnavailableError,
    ):

        raise HTTPException(
            status_code=503,
            detail="Google authentication unavailable.",
        ) from None

    set_google_challenge_cookie(
        response,
        challenge.browser_binding,
        settings,
    )

    return {
        "nonce": challenge.nonce,
        "expires_at": challenge.expires_at,
    }


# ==================================================
# 11. GOOGLE LOGIN
# ==================================================

@router.post(
    "/google/login",
    response_model=AuthResponse,
    dependencies=mutation_dependencies(
        "google_login"
    ),
)
def google_login(
    data: GoogleLoginAPIRequest,
    request: Request,
    response: Response,
):

    settings = load_auth_api_settings()

    browser_binding = get_google_challenge_cookie(
        request,
        settings,
    )

    if browser_binding is None:

        raise HTTPException(
            status_code=400,
            detail="A new Google challenge is required.",
        )

    try:

        result = login_with_google(
            credential=data.credential.get_secret_value(),
            nonce=data.nonce.get_secret_value(),
            browser_binding=browser_binding,
            remember_me=data.remember_me,
            accept_terms=data.accept_terms,
        )

    except GoogleTermsRequiredError:

        raise HTTPException(
            status_code=400,
            detail="Terms acceptance is required.",
        ) from None

    except GoogleAccountConflictError:

        raise HTTPException(
            status_code=409,
            detail="Unable to link this Google account.",
        ) from None

    except (
        GoogleAuthDisabledError,
        GoogleAuthConfigurationError,
        GoogleAuthUnavailableError,
    ):

        raise HTTPException(
            status_code=503,
            detail="Google authentication unavailable.",
        ) from None

    except (
        GoogleChallengeError,
        GoogleAuthServiceError,
        GoogleAccountError,
        auth.AccountDisabledError,
        auth.EmailNotVerifiedError,
    ):

        raise HTTPException(
            status_code=401,
            detail="Google authentication failed. Request a new challenge.",
        ) from None

    set_session_cookie(
        response,
        result.session_token,
        result.expires_at,
        remember_me=(
            data.remember_me
            and result.user.role == "member"
        ),
        settings=settings,
    )

    clear_google_challenge_cookie(
        response,
        settings,
    )

    if result.account_created:

        deliver_notification(
            email.send_welcome_email,
            str(result.user.email),
            result.user.full_name,
        )

    return AuthResponse(
        message="Google login successful.",
        user=result.user,
    )


# ==================================================
# 12. LOGOUT
# ==================================================

@router.post(
    "/logout",
    response_model=MessageResponse,
    dependencies=mutation_dependencies(),
)
def logout(
    request: Request,
    response: Response,
):

    settings = load_auth_api_settings()

    token = get_session_cookie(
        request,
        settings,
    )

    if token is not None:

        auth.logout_user(token)

    clear_session_cookie(
        response,
        settings,
    )

    clear_google_challenge_cookie(
        response,
        settings,
    )

    return MessageResponse(
        message="Logged out successfully."
    )


# ==================================================
# 13. CURRENT ACCOUNT
# ==================================================

@router.get(
    "/me",
    response_model=UserResponse,
)
def current_account(user: CurrentUser):

    return user


# ==================================================
# 14. UPDATE PROFILE
# ==================================================

@router.patch(
    "/profile",
    response_model=UserResponse,
    dependencies=mutation_dependencies(),
)
def update_profile(
    data: UpdateProfileRequest,
    user: CurrentUser,
):

    try:

        return auth.update_profile(
            user.id,
            data,
        )

    except (
        auth.UserNotFoundError,
        auth.AccountDisabledError,
        auth.EmailNotVerifiedError,
    ):

        raise HTTPException(
            status_code=401,
            detail="Account unavailable.",
        ) from None


# ==================================================
# 15. FORGOT PASSWORD
# ==================================================

@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    dependencies=mutation_dependencies(
        "forgot_password"
    ),
)
def forgot_password(data: ForgotPasswordRequest):

    enforce_account_limit(
        "account_email_delivery",
        str(data.email),
        EMAIL_DELIVERY_POLICY,
    )

    token = auth.request_password_reset(
        str(data.email)
    )

    if token is not None:

        with auth.database_session() as connection:

            row = auth._get_user_by_email(
                connection,
                str(data.email),
            )

            user = (
                auth.build_user_response(row)
                if row is not None
                else None
            )

        if (
            user is not None
            and user.is_active
            and user.email_verified
        ):

            deliver_notification(
                email.send_password_reset_email,
                str(user.email),
                user.full_name,
                token,
            )

    return MessageResponse(
        message=RESET_MESSAGE,
    )


# ==================================================
# 16. RESET PASSWORD
# ==================================================

@router.post(
    "/reset-password",
    response_model=MessageResponse,
    dependencies=mutation_dependencies(
        "reset_password"
    ),
)
def reset_password(
    data: ResetPasswordRequest,
    response: Response,
):

    try:

        auth.reset_password(data)

    except auth.InvalidAuthTokenError:

        raise HTTPException(
            status_code=400,
            detail="Invalid or expired password reset token.",
        ) from None

    clear_session_cookie(response)

    return MessageResponse(
        message="Password reset successful."
    )


# ==================================================
# 17. CHANGE PASSWORD
# ==================================================

@router.post(
    "/change-password",
    response_model=MessageResponse,
    dependencies=mutation_dependencies(
        "change_password"
    ),
)
def change_password(
    data: ChangePasswordRequest,
    user: CurrentUser,
    response: Response,
):

    enforce_account_limit(
        "account_password_change",
        str(user.id),
        ACCOUNT_PASSWORD_POLICY,
    )

    try:

        auth.change_password(
            user.id,
            data,
        )

    except auth.InvalidCredentialsError:

        raise HTTPException(
            status_code=400,
            detail="Unable to change password.",
        ) from None

    clear_session_cookie(response)

    deliver_notification(
        email.send_password_changed_email,
        str(user.email),
        user.full_name,
    )

    return MessageResponse(
        message="Password changed. Please log in again."
    )
