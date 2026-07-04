"""Registry of all file type checkers."""

from __future__ import annotations

from typing import Dict, List, Tuple, Type

from file_scanner.config import ScannerConfig
from file_scanner.binary_reader import BinaryReader
from file_scanner.logger import get_logger

from file_scanner.file_types.generic_checker import GenericChecker
from file_scanner.file_types.image_checker import ImageChecker, IMAGE_EXTENSIONS
from file_scanner.file_types.video_checker import VideoChecker, VIDEO_EXTENSIONS
from file_scanner.file_types.audio_checker import AudioChecker, AUDIO_EXTENSIONS
from file_scanner.file_types.archive_checker import ArchiveChecker, ARCHIVE_EXTENSIONS
from file_scanner.file_types.pdf_checker import PdfChecker, PDF_EXTENSIONS
from file_scanner.file_types.office_checker import OfficeChecker, OFFICE_EXTENSIONS
from file_scanner.file_types.sqlite_checker import SqliteChecker, SQLITE_EXTENSIONS
from file_scanner.file_types.executable_checker import ExecutableChecker, PE_EXTENSIONS


# Map extensions to their specialized checkers
EXTENSION_MAP: Dict[str, str] = {}
for ext in IMAGE_EXTENSIONS:
    EXTENSION_MAP[ext] = "image"
for ext in VIDEO_EXTENSIONS:
    EXTENSION_MAP[ext] = "video"
for ext in AUDIO_EXTENSIONS:
    EXTENSION_MAP[ext] = "audio"
for ext in ARCHIVE_EXTENSIONS:
    EXTENSION_MAP[ext] = "archive"
for ext in PDF_EXTENSIONS:
    EXTENSION_MAP[ext] = "pdf"
for ext in OFFICE_EXTENSIONS:
    EXTENSION_MAP[ext] = "office"
for ext in SQLITE_EXTENSIONS:
    EXTENSION_MAP[ext] = "sqlite"
for ext in PE_EXTENSIONS:
    EXTENSION_MAP[ext] = "executable"


class CheckerRegistry:
    """Manages and dispatches to the appropriate file checker."""

    def __init__(self, config: ScannerConfig, reader: BinaryReader) -> None:
        self.config = config
        self.reader = reader
        self._log = get_logger("checker_registry")
        self._checkers = {}
        self._init_checkers()

    def _init_checkers(self) -> None:
        """Initialize enabled checkers based on configuration."""
        if self.config.is_validator_enabled("generic"):
            self._checkers["generic"] = GenericChecker(self.reader)
        if self.config.is_validator_enabled("image"):
            self._checkers["image"] = ImageChecker()
        if self.config.is_validator_enabled("video"):
            self._checkers["video"] = VideoChecker(self.config)
        if self.config.is_validator_enabled("audio"):
            self._checkers["audio"] = AudioChecker(self.config)
        if self.config.is_validator_enabled("archive"):
            self._checkers["archive"] = ArchiveChecker()
        if self.config.is_validator_enabled("pdf"):
            self._checkers["pdf"] = PdfChecker()
        if self.config.is_validator_enabled("office"):
            self._checkers["office"] = OfficeChecker()
        if self.config.is_validator_enabled("sqlite"):
            self._checkers["sqlite"] = SqliteChecker()
        if self.config.is_validator_enabled("executable"):
            self._checkers["executable"] = ExecutableChecker()

    def get_checker(self, extension: str):
        """Get the specialized checker for a given extension, or generic."""
        checker_name = EXTENSION_MAP.get(extension.lower())
        if checker_name and checker_name in self._checkers:
            return self._checkers[checker_name]
        return self._checkers.get("generic")

    def check_file(self, path) -> Tuple[str, str, str]:
        """Check a file and return (status, details, checker_name).

        Falls back to generic checker for unknown formats.
        """
        ext = path.suffix.lstrip(".").lower()
        checker = self.get_checker(ext)

        if checker is None:
            # No checker available at all
            return ("Unsupported Format", f"No checker for .{ext}", "none")

        checker_name = checker.NAME

        try:
            status, details = checker.check(path)
            return (status, details, checker_name)
        except Exception as e:
            self._log.debug("Checker '%s' failed for %s: %s", checker_name, path, e)
            return ("Unknown Error", f"Checker error: {e}", checker_name)
