"""
FloodCanTho Administration Schemas.

Version: 1.0

Responsibilities:
- Administrative user responses.
- User search and pagination.
- Moderator role management.
- Account activation and deactivation.
- Administrative dashboard statistics.
- Audit log responses and filtering.

Administrative requests must never allow:
- Super administrator privilege injection.
- Direct password manipulation.
- Email verification manipulation.
- Arbitrary user field modification.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StrictBool,
    field_validator,
    model_validator,
)


# ==================================================
# 01. SHARED TYPES
# ==================================================

UserRole = Literal[
    "member",
    "moderator",
    "super_admin",
]

ManageableRole = Literal[
    "member",
    "moderator",
]

AccountStatus = Literal[
    "active",
    "inactive",
]

VerificationStatus = Literal[
    "verified",
    "unverified",
]

AdminAction = Literal[
    "role_updated",
    "account_locked",
    "account_unlocked",
    "no_change",
]

PositiveID = Annotated[
    int,
    Field(gt=0),
]

NonNegativeCount = Annotated[
    int,
    Field(ge=0),
]

PaginationLimit = Annotated[
    int,
    Field(ge=1, le=100),
]

PaginationOffset = Annotated[
    int,
    Field(ge=0),
]


# ==================================================
# 02. BASE SCHEMA CONFIGURATION
# ==================================================

class AdminRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )


class AdminResponse(BaseModel):

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
    )


# ==================================================
# 03. ADMIN USER RESPONSE
# ==================================================

class AdminUserResponse(AdminResponse):

    id: PositiveID

    full_name: Annotated[
        str,
        Field(min_length=2, max_length=150),
    ]

    email: EmailStr

    avatar_url: str | None = None

    role: UserRole

    email_verified: bool

    is_active: bool

    has_local_password: bool

    google_connected: bool

    created_at: datetime

    updated_at: datetime

    last_login_at: datetime | None = None


# ==================================================
# 04. ADMIN USER LIST
# ==================================================

class AdminUserListResponse(AdminResponse):

    items: list[AdminUserResponse]

    total: NonNegativeCount

    limit: PaginationLimit

    offset: PaginationOffset

    @property
    def has_more(self) -> bool:

        return (
            self.offset + len(self.items)
            < self.total
        )


# ==================================================
# 05. USER SEARCH AND FILTERING
# ==================================================

class AdminUserFilter(AdminRequest):

    search: Annotated[
        str | None,
        Field(max_length=150),
    ] = None

    role: UserRole | None = None

    status: AccountStatus | None = None

    verification: VerificationStatus | None = None

    limit: PaginationLimit = 50

    offset: PaginationOffset = 0

    @field_validator("search", mode="before")
    @classmethod
    def normalize_search(cls, value):

        if value is None:

            return None

        if not isinstance(value, str):

            raise ValueError(
                "Invalid search query."
            )

        if any(
            ord(character) < 32
            or ord(character) == 127
            for character in value
        ):

            raise ValueError(
                "Invalid search query."
            )

        value = " ".join(
            value.split()
        )

        return value or None


# ==================================================
# 06. ADMINISTRATIVE REASON VALIDATION
# ==================================================

class AdminReasonRequest(AdminRequest):

    reason: Annotated[
        str,
        Field(min_length=5, max_length=500),
    ]

    @field_validator("reason", mode="before")
    @classmethod
    def normalize_reason(cls, value):

        if not isinstance(value, str):

            raise ValueError(
                "Invalid administrative reason."
            )

        if any(
            ord(character) < 32
            or ord(character) == 127
            for character in value
        ):

            raise ValueError(
                "Invalid administrative reason."
            )

        return " ".join(
            value.split()
        )


# ==================================================
# 07. ROLE UPDATE REQUEST
# ==================================================

class AdminRoleUpdateRequest(AdminReasonRequest):

    role: ManageableRole


# ==================================================
# 08. ACCOUNT STATUS REQUEST
# ==================================================

class AdminAccountStatusRequest(AdminReasonRequest):

    is_active: StrictBool


# ==================================================
# 09. ADMINISTRATIVE ACTION RESPONSE
# ==================================================

class AdminActionResponse(AdminResponse):

    message: str

    action: AdminAction

    user: AdminUserResponse

    sessions_revoked: NonNegativeCount = 0


# ==================================================
# 10. ADMIN DASHBOARD STATISTICS
# ==================================================

class AdminDashboardResponse(AdminResponse):

    total_users: NonNegativeCount

    members: NonNegativeCount

    moderators: NonNegativeCount

    super_admins: NonNegativeCount

    active_users: NonNegativeCount

    inactive_users: NonNegativeCount

    verified_users: NonNegativeCount

    unverified_users: NonNegativeCount

    google_users: NonNegativeCount

    local_password_users: NonNegativeCount

    active_sessions: NonNegativeCount

    @model_validator(mode="after")
    def validate_statistics(self):

        if (
            self.members
            + self.moderators
            + self.super_admins
            != self.total_users
        ):

            raise ValueError(
                "Inconsistent role statistics."
            )

        if (
            self.active_users
            + self.inactive_users
            != self.total_users
        ):

            raise ValueError(
                "Inconsistent account status statistics."
            )

        if (
            self.verified_users
            + self.unverified_users
            != self.total_users
        ):

            raise ValueError(
                "Inconsistent verification statistics."
            )

        if self.google_users > self.total_users:

            raise ValueError(
                "Invalid Google account count."
            )

        if self.local_password_users > self.total_users:

            raise ValueError(
                "Invalid local password account count."
            )

        return self


# ==================================================
# 11. AUDIT LOG RESPONSE
# ==================================================

class AdminAuditLogResponse(AdminResponse):

    id: PositiveID

    actor_id: PositiveID | None = None

    actor_name: str | None = None

    action: Annotated[
        str,
        Field(min_length=1, max_length=100),
    ]

    target_type: str | None = None

    target_id: PositiveID | None = None

    reason: Annotated[
        str | None,
        Field(max_length=500),
    ] = None

    previous_role: UserRole | None = None

    new_role: UserRole | None = None

    previous_active: bool | None = None

    new_active: bool | None = None

    created_at: datetime


# ==================================================
# 12. AUDIT LOG LIST
# ==================================================

class AdminAuditLogListResponse(AdminResponse):

    items: list[AdminAuditLogResponse]

    total: NonNegativeCount

    limit: PaginationLimit

    offset: PaginationOffset


# ==================================================
# 13. AUDIT LOG FILTER
# ==================================================

class AdminAuditLogFilter(AdminRequest):

    actor_id: PositiveID | None = None

    target_id: PositiveID | None = None

    target_type: Literal[
        "user",
        "report",
        "video",
    ] | None = None

    action: Annotated[
        str | None,
        Field(
            max_length=100,
            pattern=r"^[a-z][a-z0-9_]*$",
        ),
    ] = None

    limit: PaginationLimit = 50

    offset: PaginationOffset = 0
