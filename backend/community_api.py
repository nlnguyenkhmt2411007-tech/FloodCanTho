
"""
FloodCanTho Community
FastAPI router for community flood reporting,
historical flood videos and image management.
"""

import os
import secrets

from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path,
    Query,
    File,
    Form,
    UploadFile,
    status,
)

from fastapi.security import APIKeyHeader
from fastapi.responses import FileResponse, Response
from backend import cloud_storage

from pydantic import ValidationError

from backend import community_service as service
from backend import community_images as image_service

from backend.community_schemas import (
    CommunityHealthResponse,
    FloodReportCreate,
    FloodReportCreateResponse,
    FloodReportResponse,
    FloodReportListResponse,
    ReportVerificationRequest,
    ReportVerificationResponse,
    FloodVideoListResponse,
    ReportStatus,
)


# ==================================================
# 01. ROUTER CONFIGURATION
# ==================================================

router = APIRouter(
    prefix="/api/community",
    tags=["Community Flood Reporting"],
)


# ==================================================
# 02. ADMIN SECURITY
# ==================================================

admin_key_header = APIKeyHeader(
    name="X-Admin-Key",
    auto_error=False,
)


def require_admin(
    api_key: Annotated[
        str | None,
        Depends(admin_key_header)
    ],
) -> None:

    expected_key = os.getenv(
        "COMMUNITY_ADMIN_KEY",
        "",
    ).strip()

    if not expected_key:

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Community admin access "
                "is not configured."
            ),
        )

    if not api_key or not secrets.compare_digest(
        api_key.encode("utf-8"),
        expected_key.encode("utf-8"),
    ):

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing admin API key.",
        )


# ==================================================
# 03. COMMUNITY HEALTH
# ==================================================

@router.get(
    "/health",
    response_model=CommunityHealthResponse,
)
def community_health():

    return service.get_community_health()


# ==================================================
# 04. CREATE FLOOD REPORT
# ==================================================

@router.post(
    "/reports",
    response_model=FloodReportCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_flood_report(
    data: FloodReportCreate,
):

    return service.create_report(data)


# ==================================================
# 05. CREATE FLOOD REPORT WITH IMAGES
# ==================================================

@router.post(
    "/reports/with-images",
    response_model=FloodReportCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_flood_report_with_images(

    report_json: Annotated[
        str,
        Form(max_length=10000),
    ],

    images: Annotated[
        list[UploadFile],
        File(),
    ],

):

    try:

        # Validate the number of uploaded images.
        if not 1 <= len(images) <= (
            image_service.MAX_IMAGES_PER_REPORT
        ):

            raise HTTPException(
                status_code=422,
                detail="Between 1 and 3 images are required.",
            )

        # Validate flood report information.
        try:

            report = FloodReportCreate.model_validate_json(
                report_json
            )

        except ValidationError as error:

            raise HTTPException(
                status_code=422,
                detail="Invalid flood report data.",
            ) from error

        # Read uploaded image content.
        contents = []

        for image in images:

            content = image.file.read(
                image_service.MAX_IMAGE_SIZE_BYTES + 1
            )

            # Validate image file size.
            if len(content) > (
                image_service.MAX_IMAGE_SIZE_BYTES
            ):

                raise HTTPException(
                    status_code=413,
                    detail="Each image must not exceed 5 MiB.",
                )

            contents.append(content)

        # Save flood report and image metadata.
        try:

            return service.create_report_with_images(
                report,
                contents,
            )

        except image_service.ImageValidationError as error:

            raise HTTPException(
                status_code=422,
                detail=str(error),
            ) from error

    finally:

        # Close uploaded files.
        for image in images:

            image.file.close()


# ==================================================
# 06. PUBLIC REPORT LIST
# ==================================================

@router.get(
    "/reports",
    response_model=FloodReportListResponse,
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
    ),

):

    return service.list_reports(
        limit=limit,
        offset=offset,
        status="approved",
    )


# ==================================================
# 07. PUBLIC REPORT DETAIL
# ==================================================

@router.get(
    "/reports/{report_id}",
    response_model=FloodReportResponse,
)
def public_report_detail(

    report_id: int = Path(
        ge=1,
    ),

):

    result = service.get_report_by_id(
        report_id,
        approved_only=True,
    )

    if result is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Flood report not found.",
        )

    return result


# ==================================================
# 08. HISTORICAL FLOOD VIDEOS
# ==================================================

@router.get(
    "/videos",
    response_model=FloodVideoListResponse,
)
def historical_videos():

    return service.list_historical_videos()


# ==================================================
# 09. IMAGE RESPONSE HELPER
# ==================================================

def build_image_response(
    image_id: int,
    approved_only: bool,
):

    # Retrieve image metadata from SQLite.
    metadata = service.get_image_by_id(
        image_id,
        approved_only=approved_only,
    )

    if metadata is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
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

    # Resolve the stored image path safely.
    try:

        path = image_service.resolve_image_path(
            metadata["file_path"]
        )

    except image_service.ImageValidationError as error:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Image not found.",
        ) from error

    # Ensure that the image exists.
    if not path.is_file():

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Image file not found.",
        )

    # Return the normalized JPEG image.
    return FileResponse(
        path=str(path),
        media_type="image/jpeg",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


# ==================================================
# 10. PUBLIC IMAGE ACCESS
# ==================================================

@router.get(
    "/images/{image_id}",
    response_class=FileResponse,
)
def public_image(

    image_id: int = Path(
        ge=1,
    ),

):

    return build_image_response(
        image_id,
        approved_only=True,
    )


# ==================================================
# 11. ADMIN REPORT LIST
# ==================================================

@router.get(
    "/admin/reports",
    response_model=FloodReportListResponse,
    dependencies=[
        Depends(require_admin),
    ],
)
def admin_reports(

    report_status: ReportStatus | None = Query(
        default=None,
    ),

    limit: int = Query(
        default=50,
        ge=1,
        le=100,
    ),

    offset: int = Query(
        default=0,
        ge=0,
    ),

):

    return service.list_reports(
        limit=limit,
        offset=offset,
        status=report_status,
    )


# ==================================================
# 12. ADMIN REPORT DETAIL
# ==================================================

@router.get(
    "/admin/reports/{report_id}",
    response_model=FloodReportResponse,
    dependencies=[
        Depends(require_admin),
    ],
)
def admin_report_detail(

    report_id: int = Path(
        ge=1,
    ),

):

    result = service.get_report_by_id(
        report_id,
        approved_only=False,
    )

    if result is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Flood report not found.",
        )

    return result


# ==================================================
# 13. ADMIN REPORT MODERATION
# ==================================================

@router.patch(
    "/admin/reports/{report_id}",
    response_model=ReportVerificationResponse,
    dependencies=[
        Depends(require_admin),
    ],
)
def moderate_report(

    data: ReportVerificationRequest,

    report_id: int = Path(
        ge=1,
    ),

):

    result = service.verify_report(
        report_id,
        data,
    )

    if result is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Flood report not found.",
        )

    return result


# ==================================================
# 14. ADMIN IMAGE ACCESS
# ==================================================

@router.get(
    "/admin/images/{image_id}",
    response_class=FileResponse,
    dependencies=[
        Depends(require_admin),
    ],
)
def admin_image(

    image_id: int = Path(
        ge=1,
    ),

):

    return build_image_response(
        image_id,
        approved_only=False,
    )
