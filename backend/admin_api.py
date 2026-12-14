"""
FloodCanTho Administration API.

Version: 1.0

Responsibilities:
- Super administrator dashboard.
- Account listing and filtering.
- Account detail retrieval.
- Moderator role management.
- Account locking and unlocking.
- Administrative audit logs.
- Secure HTTP responses and mutation rate limits.

All administrative endpoints require an authenticated
super administrator. Actor identifiers are derived
from the authenticated session, never from request data.
"""

from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path,
    Query,
    Request,
)

from backend import admin_service as service

from backend import auth_rate_limit as rate

from backend.auth_api import SafeAuthRoute

from backend.auth_dependencies import (
    SuperAdminUser,
    require_trusted_origin,
)

from backend.admin_schemas import (
    AdminDashboardResponse,
    AdminUserResponse,
    AdminUserListResponse,
    AdminUserFilter,
    AdminRoleUpdateRequest,
    AdminAccountStatusRequest,
    AdminActionResponse,
    AdminAuditLogFilter,
    AdminAuditLogListResponse,
)


# ==================================================
# 01. ROUTER CONFIGURATION
# ==================================================

router = APIRouter(
    prefix="/api/admin",
    tags=["Administration"],
    route_class=SafeAuthRoute,
)

MAX_SQLITE_ID = 9223372036854775807

UserID = Annotated[
    int,
    Path(
        ge=1,
        le=MAX_SQLITE_ID,
    ),
]

UserFilters = Annotated[
    AdminUserFilter,
    Query(),
]

AuditFilters = Annotated[
    AdminAuditLogFilter,
    Query(),
]


# ==================================================
# 02. ADMINISTRATIVE RATE LIMITING
# ==================================================

ADMIN_READ_POLICY = rate.RateLimitPolicy(
    max_requests=120,
    window_seconds=60,
)

ADMIN_MUTATION_POLICY = rate.RateLimitPolicy(
    max_requests=20,
    window_seconds=60,
)


def enforce_admin_limit(
    request: Request,
    actor_id: int,
    *,
    mutation: bool = False,
) -> None:

    policy = (
        ADMIN_MUTATION_POLICY
        if mutation
        else ADMIN_READ_POLICY
    )

    action = (
        "admin_mutation"
        if mutation
        else "admin_read"
    )

    keys = (
        "ip:" + rate.get_client_key(request),
        "actor:" + str(actor_id),
    )

    for key in keys:

        result = rate.auth_rate_limiter.check(
            action=action,
            client_key=key,
            policy=policy,
        )

        if not result.allowed:

            raise HTTPException(
                status_code=429,
                detail=(
                    "Too many administrative requests. "
                    "Please try again later."
                ),
                headers={
                    "Retry-After": str(
                        result.retry_after
                    ),
                },
            )


# ==================================================
# 03. SAFE SERVICE ERROR HANDLING
# ==================================================

def execute_admin_operation(
    operation,
    *args,
):

    try:

        return operation(*args)

    except service.AdminPermissionError:

        raise HTTPException(
            status_code=403,
            detail="Super administrator permission required.",
        ) from None

    except service.AdminUserNotFoundError:

        raise HTTPException(
            status_code=404,
            detail="Account not found.",
        ) from None

    except service.ProtectedAccountError:

        raise HTTPException(
            status_code=403,
            detail="This administrator account is protected.",
        ) from None

    except service.InvalidAdminOperationError:

        raise HTTPException(
            status_code=400,
            detail="Invalid administrative operation.",
        ) from None


# ==================================================
# 04. ADMINISTRATIVE DASHBOARD
# ==================================================

@router.get(
    "/dashboard",
    response_model=AdminDashboardResponse,
)
def admin_dashboard(
    request: Request,
    actor: SuperAdminUser,
):

    enforce_admin_limit(
        request,
        actor.id,
    )

    return execute_admin_operation(
        service.get_admin_dashboard,
        actor.id,
    )


# ==================================================
# 05. LIST USER ACCOUNTS
# ==================================================

@router.get(
    "/users",
    response_model=AdminUserListResponse,
)
def admin_list_users(
    request: Request,
    actor: SuperAdminUser,
    filters: UserFilters,
):

    enforce_admin_limit(
        request,
        actor.id,
    )

    return execute_admin_operation(
        service.list_users,
        actor.id,
        filters,
    )


# ==================================================
# 06. USER ACCOUNT DETAILS
# ==================================================

@router.get(
    "/users/{user_id}",
    response_model=AdminUserResponse,
)
def admin_user_detail(
    request: Request,
    actor: SuperAdminUser,
    user_id: UserID,
):

    enforce_admin_limit(
        request,
        actor.id,
    )

    return execute_admin_operation(
        service.get_user_detail,
        actor.id,
        user_id,
    )


# ==================================================
# 07. UPDATE USER ROLE
# ==================================================

@router.patch(
    "/users/{user_id}/role",
    response_model=AdminActionResponse,
    dependencies=[
        Depends(require_trusted_origin),
    ],
)
def admin_update_role(
    request: Request,
    actor: SuperAdminUser,
    user_id: UserID,
    data: AdminRoleUpdateRequest,
):

    enforce_admin_limit(
        request,
        actor.id,
        mutation=True,
    )

    return execute_admin_operation(
        service.update_user_role,
        actor.id,
        user_id,
        data,
    )


# ==================================================
# 08. UPDATE ACCOUNT STATUS
# ==================================================

@router.patch(
    "/users/{user_id}/status",
    response_model=AdminActionResponse,
    dependencies=[
        Depends(require_trusted_origin),
    ],
)
def admin_update_status(
    request: Request,
    actor: SuperAdminUser,
    user_id: UserID,
    data: AdminAccountStatusRequest,
):

    enforce_admin_limit(
        request,
        actor.id,
        mutation=True,
    )

    return execute_admin_operation(
        service.update_account_status,
        actor.id,
        user_id,
        data,
    )


# ==================================================
# 09. ADMINISTRATIVE AUDIT LOGS
# ==================================================

@router.get(
    "/audit-logs",
    response_model=AdminAuditLogListResponse,
)
def admin_list_audit_logs(
    request: Request,
    actor: SuperAdminUser,
    filters: AuditFilters,
):

    enforce_admin_limit(
        request,
        actor.id,
    )

    return execute_admin_operation(
        service.list_audit_logs,
        actor.id,
        filters,
    )
