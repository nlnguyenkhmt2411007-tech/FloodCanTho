"""Bounded, metadata-free profile thumbnails. Never fetch external URLs."""
import base64
import binascii
import io
import warnings
from PIL import Image, ImageOps

PREFIX = 'data:image/jpeg;base64,'
MAX_BYTES = 8192
MAX_LENGTH = len(PREFIX) + 4 * ((MAX_BYTES + 2) // 3)


def normalize_avatar(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.startswith(PREFIX) or len(value) > MAX_LENGTH:
        raise ValueError('Invalid profile image.')
    try:
        data = base64.b64decode(value[len(PREFIX):], validate=True)
        if not data or len(data) > MAX_BYTES:
            raise ValueError('Invalid profile image size.')
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                if image.format != 'JPEG' or min(image.size) < 1 or max(image.size) > 512:
                    raise ValueError('Invalid profile image format or dimensions.')
                image.load()
                rgb = ImageOps.fit(ImageOps.exif_transpose(image).convert('RGB'), (192, 192), method=Image.Resampling.LANCZOS)
                for quality in (85, 75, 65, 55, 45, 35, 25, 15):
                    out = io.BytesIO()
                    rgb.save(out, format='JPEG', quality=quality, optimize=True)
                    if out.tell() <= MAX_BYTES:
                        return PREFIX + base64.b64encode(out.getvalue()).decode('ascii')
    except (OSError, ValueError, binascii.Error, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ValueError('Invalid profile image.') from None
    raise ValueError('Profile image cannot be compressed.')
