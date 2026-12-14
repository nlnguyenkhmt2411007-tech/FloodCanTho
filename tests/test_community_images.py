"""
FloodCanTho Community
Image validation and storage unit tests.

All images are generated automatically.
All files are stored in a temporary directory.
"""

import io
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from PIL import Image

from backend import community_images as images


class TestCommunityImages(unittest.TestCase):

    # ==============================================
    # TEST ENVIRONMENT
    # ==============================================

    def setUp(self):

        self.temp_dir = tempfile.TemporaryDirectory()

        self.addCleanup(
            self.temp_dir.cleanup
        )

        self.upload_dir = (
            Path(self.temp_dir.name) / "uploads"
        )

        self.patcher = patch.object(
            images,
            "COMMUNITY_UPLOADS_DIR",
            self.upload_dir,
        )

        self.patcher.start()

        self.addCleanup(
            self.patcher.stop
        )

    # ==============================================
    # IMAGE GENERATOR
    # ==============================================

    def make_image(
        self,
        format="JPEG",
        size=(640, 480),
        mode="RGB",
    ):

        color = (
            (30, 100, 150, 120)
            if mode == "RGBA"
            else (30, 100, 150)
        )

        image = Image.new(
            mode,
            size,
            color,
        )

        output = io.BytesIO()

        image.save(
            output,
            format=format,
        )

        return output.getvalue()

    # ==============================================
    # TC01 - JPEG
    # ==============================================

    def test_01_valid_jpeg(self):

        content = self.make_image(
            format="JPEG"
        )

        images.validate_image_content(
            content
        )

    # ==============================================
    # TC02 - PNG
    # ==============================================

    def test_02_valid_png(self):

        content = self.make_image(
            format="PNG"
        )

        images.validate_image_content(
            content
        )

    # ==============================================
    # TC03 - WEBP
    # ==============================================

    def test_03_valid_webp(self):

        content = self.make_image(
            format="WEBP"
        )

        images.validate_image_content(
            content
        )

    # ==============================================
    # TC04 - EMPTY FILE
    # ==============================================

    def test_04_empty_file(self):

        with self.assertRaises(
            images.ImageValidationError
        ):

            images.validate_image_content(
                b""
            )

    # ==============================================
    # TC05 - FAKE IMAGE
    # ==============================================

    def test_05_fake_image(self):

        content = b"This is not an image."

        with self.assertRaises(
            images.ImageValidationError
        ):

            images.validate_image_content(
                content
            )

    # ==============================================
    # TC06 - FILE SIZE LIMIT
    # ==============================================

    def test_06_oversized_file(self):

        content = b"x" * (
            images.MAX_IMAGE_SIZE_BYTES + 1
        )

        with self.assertRaises(
            images.ImageValidationError
        ):

            images.validate_image_content(
                content
            )

    # ==============================================
    # TC07 - UNSUPPORTED FORMAT
    # ==============================================

    def test_07_unsupported_format(self):

        content = self.make_image(
            format="BMP"
        )

        with self.assertRaises(
            images.ImageValidationError
        ):

            images.validate_image_content(
                content
            )

    # ==============================================
    # TC08 - PIXEL LIMIT
    # ==============================================

    def test_08_excessive_pixels(self):

        content = self.make_image(
            format="PNG",
            size=(640, 480),
        )

        with patch.object(
            images,
            "MAX_IMAGE_PIXELS",
            100_000,
        ):

            with self.assertRaises(
                images.ImageValidationError
            ):

                images.validate_image_content(
                    content
                )

    # ==============================================
    # TC09 - ANIMATED IMAGE
    # ==============================================

    def test_09_animated_image(self):

        frame_one = Image.new(
            "RGB",
            (100, 100),
            "red",
        )

        frame_two = Image.new(
            "RGB",
            (100, 100),
            "blue",
        )

        output = io.BytesIO()

        frame_one.save(
            output,
            format="PNG",
            save_all=True,
            append_images=[frame_two],
            duration=100,
            loop=0,
        )

        content = output.getvalue()

        with Image.open(
            io.BytesIO(content)
        ) as animated:

            self.assertTrue(
                animated.is_animated
            )

        with self.assertRaises(
            images.ImageValidationError
        ):

            images.validate_image_content(
                content
            )

    # ==============================================
    # TC10 - RESIZE IMAGE
    # ==============================================

    def test_10_resize_image(self):

        content = self.make_image(
            format="JPEG",
            size=(4000, 3000),
        )

        result, width, height = (
            images.normalize_image(content)
        )

        self.assertEqual(width, 1920)
        self.assertEqual(height, 1440)

        with Image.open(
            io.BytesIO(result)
        ) as image:

            self.assertEqual(
                image.format,
                "JPEG",
            )

            self.assertEqual(
                image.size,
                (1920, 1440),
            )

    # ==============================================
    # TC11 - TRANSPARENT IMAGE
    # ==============================================

    def test_11_transparent_image(self):

        content = self.make_image(
            format="PNG",
            mode="RGBA",
        )

        result, _, _ = (
            images.normalize_image(content)
        )

        with Image.open(
            io.BytesIO(result)
        ) as image:

            self.assertEqual(
                image.mode,
                "RGB",
            )

            self.assertEqual(
                image.format,
                "JPEG",
            )

    # ==============================================
    # TC12 - REMOVE EXIF
    # ==============================================

    def test_12_remove_exif(self):

        image = Image.new(
            "RGB",
            (640, 480),
            "blue",
        )

        exif = Image.Exif()

        # Camera manufacturer
        exif[271] = "TEST_CAMERA"

        # Camera model
        exif[272] = "TEST_MODEL"

        output = io.BytesIO()

        image.save(
            output,
            format="JPEG",
            exif=exif,
        )

        original = output.getvalue()

        with Image.open(
            io.BytesIO(original)
        ) as original_image:

            self.assertGreater(
                len(original_image.getexif()),
                0,
            )

        result, _, _ = (
            images.normalize_image(original)
        )

        with Image.open(
            io.BytesIO(result)
        ) as normalized:

            self.assertEqual(
                len(normalized.getexif()),
                0,
            )

    # ==============================================
    # TC13 - SAVE IMAGE
    # ==============================================

    def test_13_save_image(self):

        content = self.make_image()

        result = images.save_image(
            content
        )

        path = (
            self.upload_dir
            / result.file_path
        )

        self.assertTrue(path.is_file())

        self.assertEqual(
            result.mime_type,
            "image/jpeg",
        )

        self.assertEqual(
            result.file_size_bytes,
            path.stat().st_size,
        )

        self.assertEqual(result.width, 640)
        self.assertEqual(result.height, 480)

    # ==============================================
    # TC14 - UNIQUE FILENAMES
    # ==============================================

    def test_14_unique_filenames(self):

        content = self.make_image()

        first = images.save_image(
            content
        )

        second = images.save_image(
            content
        )

        self.assertNotEqual(
            first.file_path,
            second.file_path,
        )

        self.assertTrue(
            (
                self.upload_dir
                / first.file_path
            ).is_file()
        )

        self.assertTrue(
            (
                self.upload_dir
                / second.file_path
            ).is_file()
        )

    # ==============================================
    # TC15 - PATH TRAVERSAL
    # ==============================================

    def test_15_path_traversal(self):

        invalid_paths = [
            "../secret.jpg",
            "../../.env",
            "folder/image.jpg",
            r"..\secret.jpg",
            r"C:\Windows\system.ini",
        ]

        for filename in invalid_paths:

            with self.subTest(
                filename=filename
            ):

                with self.assertRaises(
                    images.ImageValidationError
                ):

                    images.resolve_image_path(
                        filename
                    )

    # ==============================================
    # TC16 - INVALID FILENAME
    # ==============================================

    def test_16_invalid_filename(self):

        invalid_names = [
            "",
            "normal.jpg",
            "fake.exe",
            "a" * 32 + ".png",
            "z" * 32 + ".jpg",
        ]

        for filename in invalid_names:

            with self.subTest(
                filename=filename
            ):

                with self.assertRaises(
                    images.ImageValidationError
                ):

                    images.resolve_image_path(
                        filename
                    )

    # ==============================================
    # TC17 - DELETE IMAGE
    # ==============================================

    def test_17_delete_image(self):

        content = self.make_image()

        result = images.save_image(
            content
        )

        path = images.resolve_image_path(
            result.file_path
        )

        self.assertTrue(path.is_file())

        images.delete_image(
            result.file_path
        )

        self.assertFalse(path.exists())

    # ==============================================
    # TC18 - CORRUPTED IMAGE
    # ==============================================

    def test_18_corrupted_image(self):

        original = self.make_image()

        corrupted = original[:20]

        with self.assertRaises(
            images.ImageValidationError
        ):

            images.normalize_image(
                corrupted
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)
