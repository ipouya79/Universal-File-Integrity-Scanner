"""Streaming binary reader for efficient file access."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator, Optional

from file_scanner.config import ScannerConfig
from file_scanner.logger import get_logger


class ReadError(Exception):
    """Raised when a file read operation fails."""

    def __init__(self, message: str, offset: int = 0, bytes_read: int = 0):
        super().__init__(message)
        self.offset = offset
        self.bytes_read = bytes_read


class StreamResult:
    """Result of streaming a file through the binary reader."""

    __slots__ = (
        "total_bytes", "chunks_read", "errors",
        "timed_out", "interrupted", "partial",
    )

    def __init__(self) -> None:
        self.total_bytes: int = 0
        self.chunks_read: int = 0
        self.errors: list[ReadError] = []
        self.timed_out: bool = False
        self.interrupted: bool = False
        self.partial: bool = False

    @property
    def success(self) -> bool:
        return not self.errors and not self.timed_out and not self.interrupted

    @property
    def error_summary(self) -> str:
        if self.timed_out:
            return "Timeout"
        if self.interrupted:
            return "Interrupted"
        if self.errors:
            return f"Read error at offset {self.errors[0].offset}: {self.errors[0]}"
        return ""

    def __repr__(self) -> str:
        return (
            f"StreamResult(bytes={self.total_bytes}, chunks={self.chunks_read}, "
            f"errors={len(self.errors)}, timeout={self.timed_out})"
        )


class BinaryReader:
    """Reads files in streaming chunks without loading them into RAM."""

    def __init__(self, config: ScannerConfig) -> None:
        self.chunk_size = config.chunk_size
        self.timeout = config.timeout
        self.retry_count = config.retry_count
        self._logger = get_logger("binary_reader")

    def stream_file(self, path: Path) -> StreamResult:
        """Stream entire file chunk by chunk, collecting errors."""
        result = StreamResult()

        try:
            file_size = path.stat().st_size
        except OSError as e:
            result.errors.append(ReadError(f"Cannot stat: {e}", 0, 0))
            result.partial = True
            return result

        if file_size == 0:
            return result

        import time
        deadline = time.monotonic() + self.timeout

        try:
            with open(path, "rb") as f:
                while True:
                    if time.monotonic() > deadline:
                        result.timed_out = True
                        result.partial = True
                        self._logger.debug("Timeout reading %s at offset %d", path, result.total_bytes)
                        break

                    try:
                        chunk = f.read(self.chunk_size)
                    except (OSError, IOError) as e:
                        err = ReadError(str(e), result.total_bytes, 0)
                        result.errors.append(err)
                        self._logger.debug("Read error in %s: %s", path, e)
                        # Retry logic
                        retried = False
                        for _ in range(self.retry_count):
                            try:
                                f.seek(result.total_bytes)
                                chunk = f.read(self.chunk_size)
                                retried = True
                                break
                            except (OSError, IOError):
                                continue
                        if not retried:
                            result.partial = True
                            break

                    if not chunk:
                        # EOF
                        break

                    result.total_bytes += len(chunk)
                    result.chunks_read += 1

        except (KeyboardInterrupt, SystemExit):
            result.interrupted = True
            result.partial = True
            raise
        except OSError as e:
            result.errors.append(ReadError(f"Open failed: {e}", 0, 0))
            result.partial = True
            self._logger.debug("Cannot open %s: %s", path, e)

        if result.total_bytes < file_size and not result.timed_out:
            result.partial = True

        return result

    def read_header(self, path: Path, size: int = 4096) -> Optional[bytes]:
        """Read the first N bytes of a file (for header inspection)."""
        try:
            with open(path, "rb") as f:
                return f.read(size)
        except (OSError, PermissionError):
            return None

    def read_range(self, path: Path, offset: int, size: int) -> Optional[bytes]:
        """Read a specific byte range from a file."""
        try:
            with open(path, "rb") as f:
                f.seek(offset)
                return f.read(size)
        except (OSError, PermissionError):
            return None
