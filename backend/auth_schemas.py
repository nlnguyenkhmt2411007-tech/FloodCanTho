"""
FloodCanTho UI 2.2
Authentication request and response schemas.

Version: 2.0

Security improvements:
- Email registration without a local password.
- Password establishment during email verification.
- Protection against account pre-hijacking.
- Strict terms acceptance.

Existing login, Google authentication, password reset,
profile management and RBAC schemas are preserved.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)


# ==================================================
# 01. COMMON TYPES
# ==================================================

UserRole = Literal[
    "member",
    "moderator",
    "super_admin",
]

AuthTokenPurpose = Literal[
    "email_verification",
    "password_reset",
]

MIN_PASSWORD_LENGTH = 12

MAX_PASSWORD_LENGTH = 128


NewPassword = Annotated[
    SecretStr,
    Field(
        min_length=MIN_PASSWORD_LENGTH,
        max_length=MAX_PASSWORD_LENGTH,
    ),
]


LoginPassword = Annotated[
    SecretStr,
    Field(
        min_length=1,
        max_length=MAX_PASSWORD_LENGTH,
    ),
]


OpaqueToken = Annotated[
    SecretStr,
    Field(
        min_length=64,
        max_length=64,
    ),
]


# ==================================================
# 02. BASE REQUEST
# ==================================================

class AuthRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )


class EmailRequest(AuthRequest):

    email: EmailStr = Field(
        max_length=254,
    )

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):

        return str(value).casefold()


# ==================================================
# 03. EMAIL REGISTRATION V2
# ==================================================

class RegisterRequest(EmailRequest):
    """
    Start email registration without setting a password.

    The account remains unverified until the email owner
    establishes a password using a valid verification token.
    """

    full_name: str = Field(
        min_length=2,
        max_length=150,
    )

    accept_terms: Literal[True]

    @field_validator(
        "full_name",
        mode="before",
    )
    @classmethod
    def normalize_full_name(cls, value):

        if isinstance(value, str):

            return " ".join(value.split())

        return value

    @field_validator(
        "accept_terms",
        mode="before",
    )
    @classmethod
    def validate_terms_acceptance(cls, value):

        if value is not True:

            raise ValueError(
                "Terms of service must be accepted."
            )

        return value


# ==================================================
# 04. EMAIL LOGIN
# ==================================================

class LoginRequest(EmailRequest):

    password: LoginPassword

    remember_me: bool = False


# ==================================================
# 05. GOOGLE AUTHENTICATION
# ==================================================

class GoogleLoginRequest(AuthRequest):

    credential: Annotated[
        SecretStr,
        Field(
            min_length=1,
            max_length=16384,
        ),
    ]

    remember_me: bool = False


# ==================================================
# 06. TOKEN REQUEST
# ==================================================

class TokenRequest(AuthRequest):

    token: OpaqueToken

    @field_validator("token")
    @classmethod
    def validate_token_format(cls, value):

        raw_token = value.get_secret_value()

        allowed_characters = (
            "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
            "abcdefghijklmnopqrstuvwxyz"
            "0123456789-_"
        )

        if any(
            char not in allowed_characters
            for char in raw_token
        ):

            raise ValueError(
                "Invalid token format."
            )

        return value


# ==================================================
# 07. EMAIL VERIFICATION V2
# ==================================================

class VerifyEmailRequest(TokenRequest):
    """
    Complete email verification and establish a password.

    The verification token and password must be validated
    before the account is activated.
    """

    new_password: NewPassword

    confirm_password: NewPassword

    @model_validator(mode="after")
    def validate_password_confirmation(self):

        new_password = (
            self.new_password.get_secret_value()
        )

        confirmation = (
            self.confirm_password.get_secret_value()
        )

        if new_password != confirmation:

            raise ValueError(
                "Passwords do not match."
            )

        return self


class ResendVerificationRequest(EmailRequest):

    pass


# ==================================================
# 08. PASSWORD RESET
# ==================================================

class ForgotPasswordRequest(EmailRequest):

    pass


class ResetPasswordRequest(TokenRequest):

    new_password: NewPassword

    confirm_password: NewPassword

    @model_validator(mode="after")
    def validate_password_confirmation(self):

        if (
            self.new_password.get_secret_value()
            != self.confirm_password.get_secret_value()
        ):

            raise ValueError(
                "Passwords do not match."
            )

        return self


# ==================================================
# 09. CHANGE PASSWORD
# ==================================================

class ChangePasswordRequest(AuthRequest):

    current_password: LoginPassword

    new_password: NewPassword

    confirm_password: NewPassword

    @model_validator(mode="after")
    def validate_password_change(self):

        current = (
            self.current_password.get_secret_value()
        )

        new = (
            self.new_password.get_secret_value()
        )

        confirmation = (
            self.confirm_password.get_secret_value()
        )

        if new != confirmation:

            raise ValueError(
                "Passwords do not match."
            )

        if current == new:

            raise ValueError(
                "New password must be different."
            )

        return self


# ==================================================
# 10. PUBLIC USER RESPONSE
# ==================================================

class UserResponse(BaseModel):

    id: int

    full_name: str

    email: EmailStr

    avatar_url: str | None = None

    role: UserRole

    email_verified: bool

    is_active: bool

    created_at: datetime

    updated_at: datetime

    last_login_at: datetime | None = None


# ==================================================
# 11. AUTHENTICATION RESPONSE
# ==================================================

class AuthResponse(BaseModel):

    message: str

    user: UserResponse


class RegisterResponse(BaseModel):

    message: str

    email_verification_required: bool = True


class MessageResponse(BaseModel):

    message: str


# ==================================================
# 12. UPDATE PROFILE
# ==================================================

class UpdateProfileRequest(AuthRequest):

    avatar_data: str | None = Field(default=None, max_length=10947)

    @field_validator("avatar_data")
    @classmethod
    def validate_avatar_data(cls, value):
        from backend.avatar_image import normalize_avatar
        return normalize_avatar(value)


    full_name: str = Field(
        min_length=2,
        max_length=150,
    )

    @field_validator(
        "full_name",
        mode="before",
    )
    @classmethod
    def normalize_full_name(cls, value):

        if isinstance(value, str):

            return " ".join(value.split())

        return value
