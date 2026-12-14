"""
FloodCanTho Authentication HTTP Security Middleware.

Version: 1.0

Responsibilities:
- Limit authentication request body size.
- Validate Content-Length headers.
- Restrict authentication request content types.
- Apply security headers to authentication responses.
- Preserve existing non-authentication endpoints.

Implemented as pure ASGI middleware.
"""

from starlette.datastructures import (
    Headers,
    MutableHeaders,
)

from starlette.responses import JSONResponse

from starlette.types import (
    ASGIApp,
    Scope,
    Receive,
    Send,
    Message,
)


# ==================================================
# 01. SECURITY CONFIGURATION
# ==================================================

AUTH_API_PREFIX = "/api/auth"

ADMIN_API_PREFIX = "/api/admin"

PROTECTED_API_PREFIXES = (
    AUTH_API_PREFIX,
    ADMIN_API_PREFIX,
)

MAX_AUTH_BODY_BYTES = 32 * 1024

BODY_METHODS = frozenset({
    "POST",
    "PUT",
    "PATCH",
    "DELETE",
})

SECURITY_HEADERS = {
    "Cache-Control": "no-store, private",
    "Pragma": "no-cache",
    "Expires": "0",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


# ==================================================
# 02. AUTHENTICATION PATH VALIDATION
# ==================================================

def is_authentication_path(path: str) -> bool:

    return (
        path == AUTH_API_PREFIX
        or path.startswith(AUTH_API_PREFIX + "/")
    )


def is_protected_api_path(path: str) -> bool:

    return any(
        path == prefix
        or path.startswith(prefix + "/")
        for prefix in PROTECTED_API_PREFIXES
    )


# ==================================================
# 03. HTTP SECURITY MIDDLEWARE
# ==================================================

class AuthSecurityMiddleware:

    def __init__(
        self,
        app: ASGIApp,
        max_body_bytes: int = MAX_AUTH_BODY_BYTES,
    ):

        if (
            type(max_body_bytes) is not int
            or max_body_bytes <= 0
        ):

            raise ValueError(
                "Invalid authentication body limit."
            )

        self.app = app

        self.max_body_bytes = max_body_bytes


    # ==============================================
    # 04. SAFE ERROR RESPONSE
    # ==============================================

    async def reject(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
        status_code: int,
        detail: str,
    ) -> None:

        response = JSONResponse(
            status_code=status_code,
            content={
                "detail": detail,
            },
            headers=dict(SECURITY_HEADERS),
        )

        await response(
            scope,
            receive,
            send,
        )


    # ==============================================
    # 05. MAIN ASGI HANDLER
    # ==============================================

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:

        if scope["type"] != "http":

            await self.app(
                scope,
                receive,
                send,
            )

            return

        path = scope.get("path", "")

        if not is_protected_api_path(path):

            await self.app(
                scope,
                receive,
                send,
            )

            return

        method = scope.get(
            "method",
            "",
        ).upper()


        # ==========================================
        # 06. AUTHENTICATION RESPONSE HEADERS
        # ==========================================

        async def secure_send(
            message: Message,
        ) -> None:

            if message["type"] == (
                "http.response.start"
            ):

                headers = MutableHeaders(
                    scope=message,
                )

                for key, value in (
                    SECURITY_HEADERS.items()
                ):

                    headers[key] = value

            await send(message)


        # ==========================================
        # 07. CORS AND READ-ONLY REQUESTS
        # ==========================================

        if method not in BODY_METHODS:

            await self.app(
                scope,
                receive,
                secure_send,
            )

            return


        # ==========================================
        # 08. CONTENT-LENGTH VALIDATION
        # ==========================================

        headers = Headers(scope=scope)

        lengths = headers.getlist(
            "content-length"
        )

        declared_length = None

        if len(lengths) > 1:

            await self.reject(
                scope,
                receive,
                secure_send,
                400,
                "Invalid Content-Length header.",
            )

            return

        if lengths:

            raw_length = lengths[0]

            if (
                not raw_length.isascii()
                or not raw_length.isdecimal()
                or len(raw_length) > 20
            ):

                await self.reject(
                    scope,
                    receive,
                    secure_send,
                    400,
                    "Invalid Content-Length header.",
                )

                return

            declared_length = int(raw_length)

            if declared_length > self.max_body_bytes:

                await self.reject(
                    scope,
                    receive,
                    secure_send,
                    413,
                    "Authentication request is too large.",
                )

                return


        # ==========================================
        # 09. READ BODY WITH ACTUAL SIZE LIMIT
        # ==========================================

        body = bytearray()

        while True:

            message = await receive()

            if message["type"] == "http.disconnect":

                return

            if message["type"] != "http.request":

                await self.reject(
                    scope,
                    receive,
                    secure_send,
                    400,
                    "Invalid authentication request.",
                )

                return

            chunk = message.get(
                "body",
                b"",
            )

            if (
                len(body) + len(chunk)
                > self.max_body_bytes
            ):

                await self.reject(
                    scope,
                    receive,
                    secure_send,
                    413,
                    "Authentication request is too large.",
                )

                return

            body.extend(chunk)

            if not message.get(
                "more_body",
                False,
            ):

                break


        # ==========================================
        # 10. BODY LENGTH CONSISTENCY
        # ==========================================

        if (
            declared_length is not None
            and declared_length != len(body)
        ):

            await self.reject(
                scope,
                receive,
                secure_send,
                400,
                "Invalid authentication request length.",
            )

            return


        # ==========================================
        # 11. CONTENT-TYPE VALIDATION
        # ==========================================

        if body:

            content_types = headers.getlist(
                "content-type"
            )

            if len(content_types) != 1:

                await self.reject(
                    scope,
                    receive,
                    secure_send,
                    415,
                    "Authentication requests require JSON.",
                )

                return

            media_type = (
                content_types[0]
                .split(";", 1)[0]
                .strip()
                .lower()
            )

            if media_type != "application/json":

                await self.reject(
                    scope,
                    receive,
                    secure_send,
                    415,
                    "Authentication requests require JSON.",
                )

                return


        # ==========================================
        # 12. REPLAY VALIDATED REQUEST BODY
        # ==========================================

        validated_body = bytes(body)

        delivered = False

        async def replay_receive() -> Message:

            nonlocal delivered

            if not delivered:

                delivered = True

                return {
                    "type": "http.request",
                    "body": validated_body,
                    "more_body": False,
                }

            return await receive()

        await self.app(
            scope,
            replay_receive,
            secure_send,
        )
