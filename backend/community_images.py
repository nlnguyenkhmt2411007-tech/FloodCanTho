"""
FloodCanTho Community
Image validation, normalization and secure storage.
"""

import io
import warnings

from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from PIL import (
    Image,
    ImageOps,
    UnidentifiedImageError,
)

from config.paths import COMMUNITY_UPLOADS_DIR
from backend import cloud_storage


# ==================================================
# 01. IMAGE CONFIGURATION
# ==================================================

MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024

MAX_IMAGES_PER_REPORT = 3

MAX_IMAGE_PIXELS = 25_000_000

MAX_IMAGE_WIDTH = 1920

MAX_IMAGE_HEIGHT = 1920

JPEG_QUALITY = 85

ALLOWED_IMAGE_FORMATS = {
    "JPEG",
    "PNG",
    "WEBP",
}


# ==================================================
# 02. CUSTOM EXCEPTION
# ==================================================

class ImageValidationError(ValueError):
    """Raised when an uploaded image is invalid."""

    pass


# ==================================================
# 03. IMAGE METADATA
# ==================================================

@dataclass(frozen=True)
class StoredImage:

    file_path: str

    mime_type: str

    file_size_bytes: int

    width: int

    height: int


# ==================================================
# 04. VALIDATE IMAGE CONTENT
# ==================================================

def validate_image_content(
    content: bytes,
) -> None:

    if not content:

        raise ImageValidationError(
            "Image file is empty."
        )

    if len(content) > MAX_IMAGE_SIZE_BYTES:

        raise ImageValidationError(
            "Image exceeds the maximum size of 5 MiB."
        )

    try:

        with warnings.catch_warnings():

            warnings.simplefilter(
                "error",
                Image.DecompressionBombWarning,
            )

            with Image.open(
                io.BytesIO(content)
            ) as image:

                if image.format not in ALLOWED_IMAGE_FORMATS:

                    raise ImageValidationError(
                        "Only JPEG, PNG and WebP are allowed."
                    )

                width, height = image.size

                if width <= 0 or height <= 0:

                    raise ImageValidationError(
                        "Invalid image dimensions."
                    )

                if width * height > MAX_IMAGE_PIXELS:

                    raise ImageValidationError(
                        "Image resolution is too large."
                    )

                if getattr(image, "is_animated", False):

                    raise ImageValidationError(
                        "Animated images are not allowed."
                    )

                image.verify()

    except ImageValidationError:
        raise

    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as error:

        raise ImageValidationError(
            "Invalid or corrupted image content."
        ) from error


# ==================================================
# 05. NORMALIZE IMAGE
# ==================================================

def normalize_image(
    content: bytes,
) -> tuple[bytes, int, int]:

    validate_image_content(content)

    try:

        with warnings.catch_warnings():

            warnings.simplefilter(
                "error",
                Image.DecompressionBombWarning,
            )

            with Image.open(
                io.BytesIO(content)
            ) as original:

                # Decode the actual pixel data.
                original.load()

                # Correct EXIF orientation.
                image = ImageOps.exif_transpose(
                    original
                )

                # Handle transparent images.
                if (
                    image.mode in ("RGBA", "LA")
                    or "transparency" in image.info
                ):

                    rgba = image.convert("RGBA")

                    background = Image.new(
                        "RGB",
                        rgba.size,
                        (255, 255, 255),
                    )

                    background.paste(
                        rgba,
                        mask=rgba.getchannel("A"),
                    )

                    image = background

                else:

                    image = image.convert("RGB")

                # Resize while preserving aspect ratio.
                image.thumbnail(
                    (
                        MAX_IMAGE_WIDTH,
                        MAX_IMAGE_HEIGHT,
                    ),
                    Image.Resampling.LANCZOS,
                )

                # Create a clean image without
                # retaining original metadata.
                clean_image = Image.new(
                    "RGB",
                    image.size,
                )

                clean_image.paste(image)

                output = io.BytesIO()

                clean_image.save(
                    output,
                    format="JPEG",
                    quality=JPEG_QUALITY,
                    optimize=True,
                )

                normalized_content = output.getvalue()

                width, height = clean_image.size

                return (
                    normalized_content,
                    width,
                    height,
                )

    except (
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as error:

        raise ImageValidationError(
            "Unable to normalize image."
        ) from error


# ==================================================
# 06. SAVE IMAGE
# ==================================================

def save_image(
    content: bytes,
) -> StoredImage:

    normalized_content, width, height = (
        normalize_image(content)
    )

    if cloud_storage.enabled():
        filename = f"{uuid4().hex}.jpg"
        cloud_storage.put(filename, normalized_content)
        return StoredImage(filename, "image/jpeg", len(normalized_content), width, height)

    COMMUNITY_UPLOADS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    filename = f"{uuid4().hex}.jpg"

    destination = (
        COMMUNITY_UPLOADS_DIR / filename
    )

    created = False

    try:

        with destination.open("xb") as output:

            created = True

            output.write(
                normalized_content
            )

    except Exception:

        if created:

            destination.unlink(
                missing_ok=True
            )

        raise

    return StoredImage(
        file_path=filename,
        mime_type="image/jpeg",
        file_size_bytes=len(
            normalized_content
        ),
        width=width,
        height=height,
    )


# ==================================================
# 07. RESOLVE SAFE IMAGE PATH
# ==================================================

def resolve_image_path(
    filename: str,
) -> Path:

    if not filename:

        raise ImageValidationError(
            "Missing image filename."
        )

    if (
        Path(filename).name != filename
        or "/" in filename
        or "\\" in filename
    ):

        raise ImageValidationError(
            "Invalid image filename."
        )

    if (
        len(filename) != 36
        or not filename.endswith(".jpg")
        or any(
            char not in "0123456789abcdef"
            for char in filename[:-4]
        )
    ):

        raise ImageValidationError(
            "Invalid stored image name."
        )

    root = COMMUNITY_UPLOADS_DIR.resolve()

    path = (root / filename).resolve()

    if path.parent != root:

        raise ImageValidationError(
            "Image path is outside the upload directory."
        )

    return path


# ==================================================
# 08. DELETE IMAGE
# ==================================================

def delete_image(
    filename: str,
) -> None:

    path = resolve_image_path(
        filename
    )

    if cloud_storage.enabled():
        cloud_storage.remove(filename)
        return

    path.unlink(
        missing_ok=True
    )


# ==================================================
# 09. IMAGE SERVICE CHECK
# ==================================================

if __name__ == "__main__":

    print("===== COMMUNITY IMAGE SERVICE =====")

    print(
        "Allowed formats:",
        sorted(ALLOWED_IMAGE_FORMATS),
    )

    print(
        "Maximum image size:",
        MAX_IMAGE_SIZE_BYTES,
        "bytes",
    )

    print(
        "Maximum images per report:",
        MAX_IMAGES_PER_REPORT,
    )

    print(
        "Maximum input pixels:",
        MAX_IMAGE_PIXELS,
    )

    print(
        "Maximum output dimensions:",
        MAX_IMAGE_WIDTH,
        "x",
        MAX_IMAGE_HEIGHT,
    )

    print(
        "JPEG quality:",
        JPEG_QUALITY,
    )

    print(
        "Upload directory:",
        COMMUNITY_UPLOADS_DIR,
    )

    print("\n[PASS] Community image service ready")
