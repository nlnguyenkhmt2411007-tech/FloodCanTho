"""
FloodCanTho Community API V2.

Public access, authenticated report ownership,
moderation and historical video management.
"""

from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Path,
    Query,
    File,
    Form,
    UploadFile,
)

from fastapi.responses import FileResponse, Response
from backend import cloud_storage
from pydantic import ValidationError

from backend import community_public as public
from backend import community_ownership as ownership
from backend import community_moderation as moderation
from backend import community_videos as videos
from backend import community_security as security
from backend import community_images as images
from backend import community_schemas as schemas

from backend.auth_api import SafeAuthRoute

from backend.community_rate_limit import (
    require_rate_limited_session,
)

from backend.auth_dependencies import (
    require_trusted_origin,
)

from backend.auth_rate_limit import (
    RateLimitPolicy,
    auth_rate_limiter,
    get_client_key,
)


# ==================================================
# 01. ROUTER CONFIGURATION
# ==================================================

router = APIRouter(
    prefix="/api/community",
    tags=["Community Flood Reporting"],
    route_class=SafeAuthRoute,
)

ResourceID = Annotated[
    int,
    Path(
        ge=1,
        le=9223372036854775807,
    ),
]

TrustedOrigin = [
    Depends(require_trusted_origin),
]

READ_POLICY = RateLimitPolicy(120, 60)

WRITE_POLICY = RateLimitPolicy(20, 60)

REPORT_POLICY = RateLimitPolicy(10, 300)

UPLOAD_POLICY = RateLimitPolicy(5, 300)


# ==================================================
# 02. SESSION COOKIE
# ==================================================

def require_session_token(
    request: Request,
) -> str:

    return require_rate_limited_session(
        request
    )


SessionToken = Annotated[
    str,
    Depends(require_session_token),
]


# ==================================================
# 03. RATE LIMITING
# ==================================================

def enforce_community_limit(
    request: Request,
    action: str,
    policy: RateLimitPolicy,
) -> None:

    result = auth_rate_limiter.check(
        action,
        "ip:" + get_client_key(request),
        policy,
    )

    if not result.allowed:

        raise HTTPException(
            status_code=429,
            detail="Too many requests. Try again later.",
            headers={
                "Retry-After": str(result.retry_after),
            },
        )


def read_limit(request: Request):

    enforce_community_limit(
        request,
        "community_read",
        READ_POLICY,
    )


def write_limit(request: Request):

    enforce_community_limit(
        request,
        "community_write",
        WRITE_POLICY,
    )


def report_limit(request: Request):

    enforce_community_limit(
        request,
        "community_report_create",
        REPORT_POLICY,
    )


def upload_limit(request: Request):

    enforce_community_limit(
        request,
        "community_report_upload",
        UPLOAD_POLICY,
    )


READ_DEPS = [
    Depends(read_limit),
]

WRITE_DEPS = [
    *TrustedOrigin,
    Depends(write_limit),
]

REPORT_DEPS = [
    *TrustedOrigin,
    Depends(report_limit),
]

UPLOAD_DEPS = [
    *TrustedOrigin,
    Depends(upload_limit),
]


# ==================================================
# 04. STANDARD ERROR HANDLING
# ==================================================

def execute_operation(
    operation,
    *args,
    **kwargs,
):

    try:

        return operation(
            *args,
            **kwargs,
        )

    except cloud_storage.StorageError:
        raise HTTPException(status_code=503, detail="Image storage unavailable.") from None

    except security.CommunityAuthenticationError:

        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
        ) from None

    except security.CommunityPermissionError:

        raise HTTPException(
            status_code=403,
            detail="Insufficient permissions.",
        ) from None

    except (
        ownership.CommunityReportNotFoundError,
        ownership.CommunityImageNotFoundError,
        videos.CommunityVideoNotFoundError,
    ):

        raise HTTPException(
            status_code=404,
            detail="Requested resource not found.",
        ) from None

    except ownership.CommunityRevisionConflictError:

        raise HTTPException(
            status_code=409,
            detail="Resource has changed. Reload and try again.",
        ) from None

    except ownership.CommunityRevisionLimitError:

        raise HTTPException(
            status_code=409,
            detail="Report revision limit reached.",
        ) from None

    except moderation.CommunityModerationStateError:

        raise HTTPException(
            status_code=409,
            detail="Invalid report state for this operation.",
        ) from None

    except videos.CommunityDuplicateVideoError:

        raise HTTPException(
            status_code=409,
            detail="Video source already exists.",
        ) from None

    except videos.CommunityUnsafeVideoURLError:

        raise HTTPException(
            status_code=422,
            detail="Unsupported video URL.",
        ) from None

    except (
        security.CommunityInvalidIDError,
        public.CommunityPublicPaginationError,
        images.ImageValidationError,
    ):

        raise HTTPException(
            status_code=422,
            detail="Invalid community request data.",
        ) from None


# ==================================================
# 05. SECURE IMAGE RESPONSE
# ==================================================

def build_image_response(
    metadata: dict | None,
) -> FileResponse:

    if metadata is None:

        raise HTTPException(
            status_code=404,
            detail="Image not found.",
        )

    if cloud_storage.enabled():
        try:
            content = cloud_storage.get(metadata["file_path"])
        except cloud_storage.ObjectMissing:
            raise HTTPException(status_code=404, detail="Image not found.") from None
        except cloud_storage.StorageError:
            raise HTTPException(status_code=503, detail="Image storage unavailable.") from None
        return Response(content=content, media_type="image/jpeg", headers={
            "Cache-Control": "private, no-store",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
        })

    try:

        path = images.resolve_image_path(
            metadata["file_path"]
        )

    except images.ImageValidationError:

        raise HTTPException(
            status_code=404,
            detail="Image not found.",
        ) from None

    if not path.is_file():

        raise HTTPException(
            status_code=404,
            detail="Image not found.",
        )

    return FileResponse(
        path=str(path),
        media_type="image/jpeg",
        headers={
            "Cache-Control": "private, no-store",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
        },
    )


# ==================================================
# 06. PUBLIC HEALTH
# ==================================================

@router.get(
    "/health",
    response_model=schemas.CommunityHealthResponse,
    dependencies=READ_DEPS,
)
def community_health():

    return execute_operation(
        public.get_public_health,
    )


# ==================================================
# 07. PUBLIC REPORT LIST
# ==================================================

@router.get(
    "/reports",
    response_model=schemas.FloodReportListResponse,
    dependencies=READ_DEPS,
)
def public_reports(
    limit: int = Query(
        default=50,
        ge=1,
        le=100,
    ),
    offset: int = Query(
        default=0,
        ge=0,
        le=1000000,
    ),
):

    return execute_operation(
        public.list_public_reports,
        limit,
        offset,
    )


# ==================================================
# 08. PUBLIC REPORT DETAIL
# ==================================================

@router.get(
    "/reports/{report_id}",
    response_model=schemas.FloodReportResponse,
    dependencies=READ_DEPS,
)
def public_report_detail(
    report_id: ResourceID,
):

    result = execute_operation(
        public.get_public_report,
        report_id,
    )

    if result is None:

        raise HTTPException(
            status_code=404,
            detail="Flood report not found.",
        )

    return result


# ==================================================
# 09. PUBLIC IMAGE
# ==================================================

@router.get(
    "/images/{image_id}",
    response_class=FileResponse,
    dependencies=READ_DEPS,
)
def public_image(
    image_id: ResourceID,
):

    metadata = execute_operation(
        public.get_public_image,
        image_id,
    )

    return build_image_response(
        metadata
    )


# ==================================================
# 10. PUBLIC VIDEOS
# ==================================================

@router.get(
    "/videos",
    response_model=schemas.FloodVideoListResponse,
    dependencies=READ_DEPS,
)
def historical_videos():

    return execute_operation(
        public.list_public_videos,
    )


# ==================================================
# 11. AUTHENTICATED REPORT CREATION
# ==================================================

@router.post(
    "/reports",
    response_model=schemas.FloodReportCreateResponse,
    status_code=201,
    dependencies=REPORT_DEPS,
)
def create_flood_report(
    data: schemas.FloodReportCreate,
    token: SessionToken,
):

    return execute_operation(
        ownership.create_owned_report,
        token,
        data,
    )


# ==================================================
# 12. AUTHENTICATED IMAGE UPLOAD
# ==================================================

@router.post(
    "/reports/with-images",
    response_model=schemas.FloodReportCreateResponse,
    status_code=201,
    dependencies=UPLOAD_DEPS,
)
def create_report_with_images(
    token: SessionToken,
    report_json: Annotated[
        str,
        Form(max_length=10000),
    ],
    uploaded_images: Annotated[
        list[UploadFile],
        File(alias="images"),
    ],
):

    try:

        if not 1 <= len(uploaded_images) <= (
            images.MAX_IMAGES_PER_REPORT
        ):

            raise HTTPException(
                status_code=422,
                detail="Between 1 and 3 images are required.",
            )

        try:

            data = schemas.FloodReportCreate.model_validate_json(
                report_json
            )

        except ValidationError:

            raise HTTPException(
                status_code=422,
                detail="Invalid flood report data.",
            ) from None

        contents = []

        for uploaded_image in uploaded_images:

            content = uploaded_image.file.read(
                images.MAX_IMAGE_SIZE_BYTES + 1
            )

            if len(content) > (
                images.MAX_IMAGE_SIZE_BYTES
            ):

                raise HTTPException(
                    status_code=413,
                    detail="Image exceeds 5 MiB.",
                )

            contents.append(content)

        return execute_operation(
            ownership.create_owned_report_with_images,
            token,
            data,
            contents,
        )

    finally:

        for uploaded_image in uploaded_images:

            uploaded_image.file.close()


# ==================================================
# 13. PERSONAL REPORT LIST
# ==================================================

@router.get(
    "/me/reports",
    response_model=schemas.CommunityReportOwnerListResponse,
    dependencies=READ_DEPS,
)
def my_reports(
    token: SessionToken,
    filters: Annotated[
        schemas.CommunityOwnerReportFilter,
        Query(),
    ],
):

    return execute_operation(
        ownership.list_owned_reports,
        token,
        filters,
    )


# ==================================================
# 14. PERSONAL REPORT DETAIL
# ==================================================

@router.get(
    "/me/reports/{report_id}",
    response_model=schemas.CommunityReportOwnerResponse,
    dependencies=READ_DEPS,
)
def my_report_detail(
    token: SessionToken,
    report_id: ResourceID,
):

    return execute_operation(
        ownership.get_owned_report,
        token,
        report_id,
    )


# ==================================================
# 15. UPDATE PERSONAL REPORT
# ==================================================

@router.patch(
    "/me/reports/{report_id}",
    response_model=schemas.CommunityReportUpdateResponse,
    dependencies=WRITE_DEPS,
)
def update_my_report(
    token: SessionToken,
    report_id: ResourceID,
    data: schemas.CommunityReportUpdateRequest,
):

    return execute_operation(
        ownership.update_owned_report,
        token,
        report_id,
        data,
    )


# ==================================================
# 16. PERSONAL IMAGE ACCESS
# ==================================================

@router.get(
    "/me/images/{image_id}",
    response_class=FileResponse,
    dependencies=READ_DEPS,
)
def my_image(
    token: SessionToken,
    image_id: ResourceID,
):

    metadata = execute_operation(
        ownership.get_owned_image,
        token,
        image_id,
    )

    return build_image_response(
        metadata
    )


# ==================================================
# 17. ADMINISTRATIVE REPORT LIST
# ==================================================

@router.get(
    "/admin/reports",
    response_model=schemas.CommunityReportAdminListResponse,
    dependencies=READ_DEPS,
)
def admin_reports(
    token: SessionToken,
    filters: Annotated[
        schemas.CommunityReportFilter,
        Query(),
    ],
):

    return execute_operation(
        moderation.list_admin_reports,
        token,
        filters,
    )


# ==================================================
# 18. ADMINISTRATIVE REPORT DETAIL
# ==================================================

@router.get(
    "/admin/reports/{report_id}",
    response_model=schemas.CommunityReportAdminResponse,
    dependencies=READ_DEPS,
)
def admin_report_detail(
    token: SessionToken,
    report_id: ResourceID,
):

    return execute_operation(
        moderation.get_admin_report,
        token,
        report_id,
    )


# ==================================================
# 19. APPROVE OR REJECT REPORT
# ==================================================

@router.patch(
    "/admin/reports/{report_id}",
    response_model=schemas.CommunityModerationResponse,
    dependencies=WRITE_DEPS,
)
def moderate_report(
    token: SessionToken,
    report_id: ResourceID,
    data: schemas.CommunityReportModerationRequest,
):

    return execute_operation(
        moderation.moderate_report,
        token,
        report_id,
        data,
    )


# ==================================================
# 20. REPORT VISIBILITY
# ==================================================

@router.patch(
    "/admin/reports/{report_id}/visibility",
    response_model=schemas.CommunityModerationResponse,
    dependencies=WRITE_DEPS,
)
def update_report_visibility(
    token: SessionToken,
    report_id: ResourceID,
    data: schemas.CommunityReportVisibilityRequest,
):

    return execute_operation(
        moderation.update_report_visibility,
        token,
        report_id,
        data,
    )


# ==================================================
# 21. ADMINISTRATIVE IMAGE ACCESS
# ==================================================

@router.get(
    "/admin/images/{image_id}",
    response_class=FileResponse,
    dependencies=READ_DEPS,
)
def admin_image(
    token: SessionToken,
    image_id: ResourceID,
):

    metadata = execute_operation(
        moderation.get_admin_image,
        token,
        image_id,
    )

    return build_image_response(
        metadata
    )


# ==================================================
# 22. ADMINISTRATIVE VIDEO LIST
# ==================================================

@router.get(
    "/admin/videos",
    response_model=schemas.CommunityVideoAdminListResponse,
    dependencies=READ_DEPS,
)
def admin_videos(
    token: SessionToken,
    filters: Annotated[
        schemas.CommunityVideoFilter,
        Query(),
    ],
):

    return execute_operation(
        videos.list_admin_videos,
        token,
        filters,
    )


# ==================================================
# 23. ADMINISTRATIVE VIDEO DETAIL
# ==================================================

@router.get(
    "/admin/videos/{video_id}",
    response_model=schemas.CommunityVideoAdminResponse,
    dependencies=READ_DEPS,
)
def admin_video_detail(
    token: SessionToken,
    video_id: ResourceID,
):

    return execute_operation(
        videos.get_admin_video,
        token,
        video_id,
    )


# ==================================================
# 24. CREATE HISTORICAL VIDEO
# ==================================================

@router.post(
    "/admin/videos",
    response_model=schemas.CommunityVideoActionResponse,
    status_code=201,
    dependencies=WRITE_DEPS,
)
def create_video(
    token: SessionToken,
    data: schemas.CommunityVideoCreateRequest,
):

    return execute_operation(
        videos.create_video,
        token,
        data,
    )


# ==================================================
# 25. UPDATE HISTORICAL VIDEO
# ==================================================

@router.patch(
    "/admin/videos/{video_id}",
    response_model=schemas.CommunityVideoActionResponse,
    dependencies=WRITE_DEPS,
)
def update_video(
    token: SessionToken,
    video_id: ResourceID,
    data: schemas.CommunityVideoUpdateRequest,
):

    return execute_operation(
        videos.update_video,
        token,
        video_id,
        data,
    )


# ==================================================
# 26. VIDEO VISIBILITY
# ==================================================

@router.patch(
    "/admin/videos/{video_id}/status",
    response_model=schemas.CommunityVideoActionResponse,
    dependencies=WRITE_DEPS,
)
def update_video_status(
    token: SessionToken,
    video_id: ResourceID,
    data: schemas.CommunityVideoStatusRequest,
):

    return execute_operation(
        videos.update_video_status,
        token,
        video_id,
        data,
    )
