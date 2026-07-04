"""Generic file checker - validates any file by fully streaming its bytes."""

from __future__ import annotations

from pathlib import Path

from file_scanner.binary_reader import BinaryReader, StreamResult
from file_scanner.logger import get_logger


class GenericChecker:
    """Validates files by streaming every byte, regardless of format."""

    NAME = "generic"

    def __init__(self, reader: BinaryReader) -> None:
        self.reader = reader
        self._logger = get_logger("checker.generic")

    def check(self, path: Path) -> tuple[str, str]:
        """Return (status, details) for the given file.

        Status: Healthy | Corrupted | Unreadable | Partially Readable |
                Permission Denied | Timeout | Unknown Error
        """
        result = self.reader.stream_file(path)

        if result.errors and not result.timed_out:
            err = result.errors[0]
            if "Permission" in str(err) or "Access is denied" in str(err):
                return ("Permission Denied", str(err))
            return ("Corrupted", result.error_summary)

        if result.timed_out:
            return ("Timeout", f"File too large or slow to read within timeout")

        if result.partial:
            return ("Partially Readable", f"Read {result.total_bytes} bytes (expected more)")

        if not result.success:
            return ("Unknown Error", result.error_summary)

        return ("Healthy", f"Fully streamed {result.total_bytes:,} bytes")
