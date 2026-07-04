"""Image format validation using Pillow."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Optional

from file_scanner.logger import get_logger

try:
    from PIL import Image
    HAS_PILLOW = True
except ImportError:
    HAS_PILLOW = False


# Extensions this checker handles
IMAGE_EXTENSIONS = frozenset({
    "jpg", "jpeg", "png", "gif", "bmp", "webp", "tiff", "tif",
    "heif", "heic", "ico", "ppm", "pgm",
})


class ImageChecker:
    """Validates image files by attempting to decode them with Pillow."""

    NAME = "image"

    def __init__(self) -> None:
        self._logger = get_logger("checker.image")

    def check(self, path: Path) -> tuple[str, str]:
        if not HAS_PILLOW:
            return ("Unsupported Format", "Pillow not installed")

        ext = path.suffix.lstrip(".").lower()
        if ext not in IMAGE_EXTENSIONS:
            return ("Unsupported Format", f"No image checker for .{ext}")

        try:
            file_size = path.stat().st_size
        except OSError as e:
            return ("Unreadable", str(e))

        try:
            return self._validate_image(path, file_size)
        except MemoryError:
            return ("Unreadable", "Out of memory decoding image")
        except Exception as e:
            self._logger.debug("Image check failed for %s: %s", path, e)
            return ("Corrupted", f"Decode error: {e}")

    def _validate_image(self, path: Path, file_size: int) -> tuple[str, str]:
        """Open and verify an image file."""
        with Image.open(path) as img:
            # Force full decode by accessing pixel data
            img.load()

            # Validate dimensions
            width, height = img.size
            if width <= 0 or height <= 0:
                return ("Corrupted", f"Invalid dimensions: {width}x{height}")

            # Check for mode validity
            mode = img.mode
            if mode not in ("1", "L", "P", "RGB", "RGBA", "CMYK", "YCbCr", "LAB"):
                return ("Corrupted", f"Invalid image mode: {mode}")

            # Verify format
            fmt = img.format
            if fmt is None:
                return ("Corrupted", "Image format could not be determined")

            return ("Healthy", f"{fmt} {width}x{height} {mode}")

    @staticmethod
    def can_handle(extension: str) -> bool:
        return extension.lower() in IMAGE_EXTENSIONS
