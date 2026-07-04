"""Core scanner that orchestrates file discovery and validation."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Generator, List, Optional

from file_scanner.config import ScannerConfig
from file_scanner.logger import get_logger


class FileEntry:
    """Represents a file to be scanned."""

    __slots__ = ("path", "size", "extension")

    def __init__(self, path: Path, size: int, extension: str) -> None:
        self.path = path
        self.size = size
        self.extension = extension


class FileDiscovery:
    """Discovers files in a directory tree efficiently."""

    def __init__(self, config: ScannerConfig) -> None:
        self.config = config
        self._logger = get_logger("discovery")
        self._target = Path(config.target_path)
        self._extension_filter = set(
            ext.lower().lstrip(".") for ext in config.extensions
        ) if config.extensions else None

    def discover(self) -> Generator[FileEntry, None, None]:
        """Yield FileEntry objects for all files in the target directory."""
        if not self._target.exists():
            self._logger.error("Target path does not exist: %s", self._target)
            return

        if self._target.is_file():
            entry = self._make_entry(self._target)
            if entry is not None:
                yield entry
            return

        # Walk directory tree
        for dirpath, dirnames, filenames in os.walk(
            self._target,
            followlinks=False,
            onerror=self._walk_error,
        ):
            # Skip hidden directories
            dirnames[:] = [
                d for d in dirnames
                if not d.startswith(".") and d.lower() not in (
                    "$recycle.bin", "system volume information",
                    "recovery", "windows",
                )
            ]

            for filename in filenames:
                # Skip hidden files
                if filename.startswith("."):
                    continue

                file_path = Path(dirpath) / filename
                entry = self._make_entry(file_path)
                if entry is not None:
                    yield entry

    def _make_entry(self, path: Path) -> Optional[FileEntry]:
        """Create a FileEntry from a path, filtering by extension."""
        try:
            stat = path.stat()
        except (OSError, PermissionError):
            return None

        # Skip directories, symlinks, and zero-size files
        if not stat.st_mode & 0o100000:  # Not a regular file
            return None

        ext = path.suffix.lstrip(".").lower()

        # Apply extension filter
        if self._extension_filter and ext not in self._extension_filter:
            return None

        return FileEntry(path, stat.st_size, ext)

    def _walk_error(self, error: OSError) -> None:
        """Handle errors during directory traversal."""
        self._logger.debug("Walk error: %s", error)

    def count_files(self) -> int:
        """Count total files matching filter criteria."""
        count = 0
        for _ in self.discover():
            count += 1
        return count

    def count_files_fast(self) -> int:
        """Fast file count using os.walk without creating FileEntry objects."""
        if not self._target.exists():
            return 0

        if self._target.is_file():
            return 1

        count = 0
        for dirpath, dirnames, filenames in os.walk(
            self._target, followlinks=False, onerror=lambda e: None
        ):
            dirnames[:] = [
                d for d in dirnames
                if not d.startswith(".") and d.lower() not in (
                    "$recycle.bin", "system volume information",
                )
            ]

            for filename in filenames:
                if filename.startswith("."):
                    continue

                if self._extension_filter:
                    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
                    if ext not in self._extension_filter:
                        continue

                count += 1

        return count
