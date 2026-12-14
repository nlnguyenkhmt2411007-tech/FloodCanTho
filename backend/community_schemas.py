"""
FloodCanTho Community
Pydantic schemas for community flood reporting.
"""

from datetime import datetime, timezone, timedelta
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


# ==================================================
# 01. COMMUNITY DATA TYPES
# ==================================================

FloodSeverity = Literal[
    "low",
    "medium",
    "high",
    "unknown",
]

ReportStatus = Literal[
    "pending",
    "approved",
    "rejected",
]

VerificationDecision = Literal[
    "approved",
    "rejected",
]


# ==================================================
# 02. CREATE FLOOD REPORT
# ==================================================

class FloodReportCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    latitude: float = Field(
        ge=-90,
        le=90,
    )

    longitude: float = Field(
        ge=-180,
        le=180,
    )

    location_name: str = Field(
        min_length=3,
        max_length=250,
    )

    severity: FloodSeverity = "unknown"

    estimated_depth_cm: float | None = Field(
        default=None,
        ge=0,
        le=1000,
    )

    description: str | None = Field(
        default=None,
        max_length=2000,
    )

    observed_at: datetime

    @field_validator("observed_at")
    @classmethod
    def validate_observed_at(
        cls,
        value: datetime,
    ) -> datetime:

        if value.tzinfo is None:
            raise ValueError(
                "observed_at must include timezone"
            )

        value = value.astimezone(timezone.utc)

        max_time = (
            datetime.now(timezone.utc)
            + timedelta(minutes=5)
        )

        if value > max_time:
            raise ValueError(
                "Observation time cannot be in the future"
            )

        return value


# ==================================================
# 03. IMAGE RESPONSE
# ==================================================

class ReportImageResponse(BaseModel):

    id: int

    report_id: int

    image_url: str

    mime_type: str

    file_size_bytes: int

    uploaded_at: datetime


# ==================================================
# 04. REPORT RESPONSE
# ==================================================

class FloodReportResponse(BaseModel):

    id: int

    latitude: float

    longitude: float

    location_name: str

    severity: FloodSeverity

    estimated_depth_cm: float | None = None

    description: str | None = None

    observed_at: datetime

    created_at: datetime

    status: ReportStatus

    images: list[ReportImageResponse] = Field(
        default_factory=list
    )


# ==================================================
# 05. CREATE REPORT RESPONSE
# ==================================================

class FloodReportCreateResponse(BaseModel):

    id: int

    status: Literal["pending"] = "pending"

    message: str


# ==================================================
# 06. REPORT LIST RESPONSE
# ==================================================

class FloodReportListResponse(BaseModel):

    total: int

    limit: int

    offset: int

    reports: list[FloodReportResponse]


# ==================================================
# 07. REPORT MODERATION
# ==================================================

class ReportVerificationRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    decision: VerificationDecision

    note: str | None = Field(
        default=None,
        max_length=1000,
    )


class ReportVerificationResponse(BaseModel):

    report_id: int

    status: VerificationDecision

    message: str


# ==================================================
# 08. HISTORICAL FLOOD VIDEO
# ==================================================

class FloodVideoResponse(BaseModel):

    id: int

    title: str

    location_name: str

    latitude: float | None = None

    longitude: float | None = None

    recorded_at: str | None = None

    published_at: str | None = None

    source_name: str

    source_url: str

    embed_url: str | None = None

    description: str | None = None

    created_at: datetime


class FloodVideoListResponse(BaseModel):

    total: int

    videos: list[FloodVideoResponse]


# ==================================================
# 09. COMMUNITY HEALTH RESPONSE
# ==================================================

class CommunityHealthResponse(BaseModel):

    status: str

    module: str

    database: str

    total_reports: int

    approved_reports: int

    historical_videos: int

    is_realtime_forecast: Literal[False] = False



# ==================================================
# COMMUNITY SCHEMAS V2
# ==================================================

from typing import Annotated

from pydantic import (
    HttpUrl,
    StrictBool,
    model_validator,
)


# ==================================================
# 10. COMMUNITY V2 SHARED TYPES
# ==================================================

CommunityID = Annotated[
    int,
    Field(
        gt=0,
        le=9223372036854775807,
    ),
]

CommunityRevision = Annotated[
    int,
    Field(
        strict=True,
        ge=1,
        le=9223372036854775806,
    ),
]

CommunityLimit = Annotated[
    int,
    Field(ge=1, le=100),
]

CommunityOffset = Annotated[
    int,
    Field(ge=0, le=1000000),
]

CommunityCount = Annotated[
    int,
    Field(ge=0),
]

CommunityVisibility = Literal[
    "visible",
    "hidden",
]


# ==================================================
# 11. BASE REQUEST AND RESPONSE
# ==================================================

class CommunityV2Request(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
        hide_input_in_errors=True,
    )


class CommunityV2Response(BaseModel):

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
    )


# ==================================================
# 12. REPORT UPDATE REQUEST
# ==================================================

class CommunityReportUpdateRequest(FloodReportCreate):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
        hide_input_in_errors=True,
    )

    expected_revision: CommunityRevision


# ==================================================
# 13. MODERATION HISTORY
# ==================================================

class CommunityVerificationResponse(
    CommunityV2Response
):

    id: CommunityID

    report_id: CommunityID

    report_revision: CommunityRevision

    decision: VerificationDecision

    note: str | None = None

    verified_at: datetime


# ==================================================
# 14. OWNER REPORT RESPONSE
# ==================================================

class CommunityReportOwnerResponse(
    FloodReportResponse
):

    revision: CommunityRevision

    updated_at: datetime | None = None

    is_hidden: bool

    hidden_at: datetime | None = None

    hidden_reason: str | None = None

    latest_verification: (
        CommunityVerificationResponse | None
    ) = None


# ==================================================
# 15. ADMINISTRATIVE REPORT RESPONSE
# ==================================================

class CommunityReportAdminResponse(
    CommunityReportOwnerResponse
):

    user_id: CommunityID | None = None

    owner_name: str | None = None

    hidden_by: CommunityID | None = None


# ==================================================
# 16. OWNER REPORT LIST
# ==================================================

class CommunityReportOwnerListResponse(
    CommunityV2Response
):

    total: CommunityCount

    limit: CommunityLimit

    offset: CommunityOffset

    reports: list[
        CommunityReportOwnerResponse
    ]


# ==================================================
# 17. ADMINISTRATIVE REPORT LIST
# ==================================================

class CommunityReportAdminListResponse(
    CommunityV2Response
):

    total: CommunityCount

    limit: CommunityLimit

    offset: CommunityOffset

    reports: list[
        CommunityReportAdminResponse
    ]


# ==================================================
# 18. ADMINISTRATIVE REASON
# ==================================================

class CommunityReasonRequest(
    CommunityV2Request
):

    reason: Annotated[
        str,
        Field(
            min_length=5,
            max_length=500,
        ),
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

        return " ".join(value.split())


# ==================================================
# 19. REPORT MODERATION REQUEST
# ==================================================

class CommunityReportModerationRequest(
    CommunityV2Request
):

    expected_revision: CommunityRevision

    decision: VerificationDecision

    note: str | None = Field(
        default=None,
        max_length=1000,
    )

    @field_validator("note", mode="before")
    @classmethod
    def normalize_note(cls, value):

        if value is None:

            return None

        if not isinstance(value, str):

            raise ValueError(
                "Invalid moderation note."
            )

        if any(
            ord(character) < 32
            and character not in "\n\t\r"
            for character in value
        ):

            raise ValueError(
                "Invalid moderation note."
            )

        return " ".join(value.split()) or None

    @model_validator(mode="after")
    def validate_rejection_reason(self):

        if self.decision == "rejected":

            if (
                self.note is None
                or len(self.note) < 5
            ):

                raise ValueError(
                    "A rejection reason of at least "
                    "five characters is required."
                )

        return self


# ==================================================
# 20. REPORT VISIBILITY REQUEST
# ==================================================

class CommunityReportVisibilityRequest(
    CommunityReasonRequest
):

    expected_revision: CommunityRevision

    is_hidden: StrictBool


# ==================================================
# 21. OWNER REPORT FILTER
# ==================================================

class CommunityOwnerReportFilter(
    CommunityV2Request
):

    status: ReportStatus | None = None

    limit: CommunityLimit = 50

    offset: CommunityOffset = 0


# ==================================================
# 22. ADMINISTRATIVE REPORT FILTER
# ==================================================

class CommunityReportFilter(
    CommunityOwnerReportFilter
):

    search: str | None = Field(
        default=None,
        max_length=250,
    )

    severity: FloodSeverity | None = None

    visibility: CommunityVisibility | None = None

    user_id: CommunityID | None = None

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

        return " ".join(value.split()) or None


# ==================================================
# 23. MODERATION RESPONSE
# ==================================================

class CommunityModerationResponse(
    CommunityV2Response
):

    report_id: CommunityID

    revision: CommunityRevision

    status: ReportStatus

    is_hidden: bool

    action: Literal[
        "approved",
        "rejected",
        "hidden",
        "restored",
        "no_change",
    ]

    message: str


# ==================================================
# 24. REPORT UPDATE RESPONSE
# ==================================================

class CommunityReportUpdateResponse(
    CommunityV2Response
):

    report_id: CommunityID

    revision: CommunityRevision

    status: Literal["pending"] = "pending"

    message: str


# ==================================================
# 25. VIDEO CREATE REQUEST
# ==================================================

class CommunityVideoCreateRequest(
    CommunityV2Request
):

    title: str = Field(
        min_length=3,
        max_length=250,
    )

    location_name: str = Field(
        min_length=3,
        max_length=250,
    )

    latitude: float | None = Field(
        default=None,
        ge=-90,
        le=90,
    )

    longitude: float | None = Field(
        default=None,
        ge=-180,
        le=180,
    )

    recorded_at: datetime | None = None

    published_at: datetime | None = None

    source_name: str = Field(
        min_length=2,
        max_length=150,
    )

    source_url: HttpUrl

    embed_url: HttpUrl | None = None

    description: str | None = Field(
        default=None,
        max_length=2000,
    )

    @field_validator(
        "source_url",
        "embed_url",
    )
    @classmethod
    def validate_video_url(cls, value):

        if value is None:

            return None

        if value.scheme != "https":

            raise ValueError(
                "Video URLs must use HTTPS."
            )

        if (
            value.username is not None
            or value.password is not None
        ):

            raise ValueError(
                "URL credentials are not permitted."
            )

        return value

    @field_validator(
        "recorded_at",
        "published_at",
    )
    @classmethod
    def normalize_video_timestamp(
        cls,
        value,
    ):

        if value is None:

            return None

        if (
            value.tzinfo is None
            or value.utcoffset() is None
        ):

            raise ValueError(
                "Video timestamps require timezone."
            )

        value = value.astimezone(
            timezone.utc
        )

        maximum = (
            datetime.now(timezone.utc)
            + timedelta(minutes=5)
        )

        if value > maximum:

            raise ValueError(
                "Video timestamp cannot be in the future."
            )

        return value

    @model_validator(mode="after")
    def validate_video_metadata(self):

        if (
            (self.latitude is None)
            != (self.longitude is None)
        ):

            raise ValueError(
                "Latitude and longitude must "
                "be provided together."
            )

        if (
            self.recorded_at is not None
            and self.published_at is not None
            and self.recorded_at > self.published_at
        ):

            raise ValueError(
                "Recording time cannot be after "
                "publication time."
            )

        return self


# ==================================================
# 26. VIDEO UPDATE REQUEST
# ==================================================

class CommunityVideoUpdateRequest(
    CommunityVideoCreateRequest
):

    pass


# ==================================================
# 27. VIDEO STATUS REQUEST
# ==================================================

class CommunityVideoStatusRequest(
    CommunityReasonRequest
):

    is_active: StrictBool


# ==================================================
# 28. ADMINISTRATIVE VIDEO RESPONSE
# ==================================================

class CommunityVideoAdminResponse(
    FloodVideoResponse
):

    is_active: bool

    created_by: CommunityID | None = None

    updated_by: CommunityID | None = None

    updated_at: datetime | None = None


# ==================================================
# 29. ADMINISTRATIVE VIDEO LIST
# ==================================================

class CommunityVideoAdminListResponse(
    CommunityV2Response
):

    total: CommunityCount

    limit: CommunityLimit

    offset: CommunityOffset

    videos: list[
        CommunityVideoAdminResponse
    ]


# ==================================================
# 30. VIDEO MANAGEMENT FILTER
# ==================================================

class CommunityVideoFilter(
    CommunityV2Request
):

    is_active: bool | None = None

    search: str | None = Field(
        default=None,
        max_length=250,
    )

    limit: CommunityLimit = 50

    offset: CommunityOffset = 0


# ==================================================
# 31. VIDEO ACTION RESPONSE
# ==================================================

class CommunityVideoActionResponse(
    CommunityV2Response
):

    video: CommunityVideoAdminResponse

    action: Literal[
        "created",
        "updated",
        "hidden",
        "restored",
        "no_change",
    ]

    message: str
