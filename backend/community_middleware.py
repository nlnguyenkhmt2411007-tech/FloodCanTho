"""
FloodCanTho Community Security Middleware V2.

Responsibilities:
- Enforce HTTP request body size limits.
- Validate Content-Length and Content-Type.
- Reject unsupported content encodings.
- Validate trusted origins before body processing.
- Prevent caching of community responses.
- Preserve ASGI request body semantics.
"""

import re

from email.message import Message

from starlette.responses import JSONResponse

from backend.auth_config import (
    load_auth_api_settings,
    is_trusted_origin,
)


# ==================================================
# 01. CONFIGURATION
# ==================================================

COMMUNITY_PREFIX = "/api/community"

UPLOAD_PATH = "/api/community/reports/with-images"

MAX_JSON_BODY_BYTES = 32 * 1024

MAX_MULTIPART_BODY_BYTES = 16 * 1024 * 1024

MUTATION_METHODS = frozenset({
    "POST",
    "PUT",
    "PATCH",
    "DELETE",
})

SECURITY_HEADERS = {
    b"cache-control": b"no-store, private",
    b"pragma": b"no-cache",
    b"expires": b"0",
    b"x-content-type-options": b"nosniff",
    b"referrer-policy": b"no-referrer",
}

CONTENT_LENGTH_PATTERN = re.compile(
    rb"[0-9]{1,20}"
)

BOUNDARY_PATTERN = re.compile(
    r"[A-Za-z0-9'()+_,./:=? -]{1,70}"
)


# ==================================================
# 02. HEADER UTILITIES
# ==================================================

def get_header_values(scope, name: bytes) -> list[bytes]:

    return [
        value
        for key, value in scope.get("headers", [])
        if key.lower() == name
    ]


def is_community_path(path: str) -> bool:

    return (
        path == COMMUNITY_PREFIX
        or path.startswith(COMMUNITY_PREFIX + "/")
    )


# ==================================================
# 03. CONTENT TYPE VALIDATION
# ==================================================

def is_valid_content_type(
    value: bytes,
    multipart: bool,
) -> bool:

    try:

        text = value.decode("ascii")

    except UnicodeDecodeError:

        return False

    if any(
        ord(char) < 32 or ord(char) == 127
        for char in text
    ):

        return False

    message = Message()

    message["Content-Type"] = text

    media_type = message.get_content_type()

    if multipart:

        if media_type != "multipart/form-data":

            return False

        parameters = message.get_params() or []

        boundaries = [
            parameter
            for name, parameter in parameters[1:]
            if name.lower() == "boundary"
        ]

        if len(boundaries) != 1:

            return False

        boundary = boundaries[0]

        return (
            isinstance(boundary, str)
            and BOUNDARY_PATTERN.fullmatch(
                boundary
            ) is not None
            and not boundary.endswith(" ")
        )

    return media_type == "application/json"


# ==================================================
# 04. SECURITY MIDDLEWARE
# ==================================================

class CommunitySecurityMiddleware:

    def __init__(self, app):

        self.app = app

    async def __call__(
        self,
        scope,
        receive,
        send,
    ):

        if scope["type"] != "http":

            await self.app(
                scope,
                receive,
                send,
            )

            return

        path = scope.get("path", "")

        if not is_community_path(path):

            await self.app(
                scope,
                receive,
                send,
            )

            return

        method = scope.get(
            "method", ""
        ).upper()

        # Apply security headers to every
        # Community HTTP response.

        async def secure_send(message):

            if message["type"] == "http.response.start":

                headers = [
                    (key, value)

                    for key, value in message.get(
                        "headers", []
                    )

                    if key.lower() not in SECURITY_HEADERS
                ]

                headers.extend(
                    SECURITY_HEADERS.items()
                )

                message = {
                    **message,
                    "headers": headers,
                }

            await send(message)

        async def reject(
            status_code: int,
            detail: str,
        ):

            response = JSONResponse(
                status_code=status_code,
                content={"detail": detail},
            )

            await response(
                scope,
                receive,
                secure_send,
            )

        # Public GET and preflight OPTIONS
        # requests do not require an Origin.

        if method not in MUTATION_METHODS:

            await self.app(
                scope,
                receive,
                secure_send,
            )

            return

        # ==========================================
        # 05. TRUSTED ORIGIN
        # ==========================================

        origins = get_header_values(
            scope, b"origin"
        )

        if len(origins) != 1:

            await reject(
                403,
                "Untrusted request origin.",
            )

            return

        try:

            origin = origins[0].decode("ascii")

        except UnicodeDecodeError:

            await reject(
                403,
                "Untrusted request origin.",
            )

            return

        settings = load_auth_api_settings()

        if not is_trusted_origin(
            origin,
            settings,
        ):

            await reject(
                403,
                "Untrusted request origin.",
            )

            return

        # ==========================================
        # 06. REQUEST SIZE POLICY
        # ==========================================

        multipart = (
            method == "POST"
            and path.rstrip("/") == UPLOAD_PATH
        )

        max_body_bytes = (
            MAX_MULTIPART_BODY_BYTES
            if multipart
            else MAX_JSON_BODY_BYTES
        )

        # ==========================================
        # 07. CONTENT-LENGTH
        # ==========================================

        lengths = get_header_values(
            scope,
            b"content-length",
        )

        if len(lengths) > 1:

            await reject(
                400,
                "Invalid Content-Length.",
            )

            return

        declared_length = None

        if lengths:

            raw_length = lengths[0]

            if not CONTENT_LENGTH_PATTERN.fullmatch(
                raw_length
            ):

                await reject(
                    400,
                    "Invalid Content-Length.",
                )

                return

            declared_length = int(raw_length)

            if declared_length > max_body_bytes:

                await reject(
                    413,
                    "Request body exceeds size limit.",
                )

                return

        # ==========================================
        # 08. CONTENT ENCODING
        # ==========================================

        encodings = get_header_values(
            scope,
            b"content-encoding",
        )

        if (
            len(encodings) > 1
            or (
                encodings
                and encodings[0].lower().strip()
                != b"identity"
            )
        ):

            await reject(
                415,
                "Unsupported Content-Encoding.",
            )

            return

        # ==========================================
        # 09. CONTENT TYPE
        # ==========================================

        content_types = get_header_values(
            scope,
            b"content-type",
        )

        if len(content_types) != 1:

            await reject(
                415,
                "Invalid or missing Content-Type.",
            )

            return

        if not is_valid_content_type(
            content_types[0],
            multipart,
        ):

            await reject(
                415,
                "Unsupported Content-Type.",
            )

            return

        # ==========================================
        # 10. BOUNDED BODY READING
        # ==========================================

        body = bytearray()

        while True:

            message = await receive()

            if message["type"] == "http.disconnect":

                return

            if message["type"] != "http.request":

                await reject(
                    400,
                    "Invalid request body.",
                )

                return

            chunk = message.get(
                "body",
                b"",
            )

            if (
                len(body) + len(chunk)
                > max_body_bytes
            ):

                await reject(
                    413,
                    "Request body exceeds size limit.",
                )

                return

            body.extend(chunk)

            if not message.get(
                "more_body",
                False,
            ):

                break

        # ==========================================
        # 11. ACTUAL LENGTH VALIDATION
        # ==========================================

        if (
            declared_length is not None
            and declared_length != len(body)
        ):

            await reject(
                400,
                "Request body length mismatch.",
            )

            return

        # ==========================================
        # 12. REPLAY REQUEST BODY
        # ==========================================

        replayed = False

        payload = bytes(body)

        del body

        async def replay_receive():

            nonlocal replayed

            if not replayed:

                replayed = True

                return {
                    "type": "http.request",
                    "body": payload,
                    "more_body": False,
                }

            return await receive()

        await self.app(
            scope,
            replay_receive,
            secure_send,
        )
