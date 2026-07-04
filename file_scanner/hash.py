"""Hash computation for scanned files."""

from __future__ import annotations

import hashlib
import zlib
from pathlib import Path
from typing import Optional

from file_scanner.config import HashMode, ScannerConfig
from file_scanner.logger import get_logger


class Hasher:
    """Compute file hashes using streaming to avoid loading entire files."""

    def __init__(self, config: ScannerConfig) -> None:
        self.mode = config.hash_mode
        self.chunk_size = config.chunk_size
        self._logger = get_logger("hasher")

    def hash_file(self, path: Path) -> Optional[str]:
        """Compute hash of a file according to configured mode."""
        if self.mode == HashMode.NONE:
            return None

        try:
            if self.mode == HashMode.MD5:
                return self._hash_md5(path)
            elif self.mode == HashMode.SHA256:
                return self._hash_sha256(path)
            elif self.mode == HashMode.CRC32:
                return self._hash_crc32(path)
        except (OSError, PermissionError) as e:
            self._logger.debug("Hash failed for %s: %s", path, e)
            return None

        return None

    def _hash_md5(self, path: Path) -> str:
        h = hashlib.md5()
        with open(path, "rb") as f:
            while chunk := f.read(self.chunk_size):
                h.update(chunk)
        return h.hexdigest()

    def _hash_sha256(self, path: Path) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while chunk := f.read(self.chunk_size):
                h.update(chunk)
        return h.hexdigest()

    def _hash_crc32(self, path: Path) -> str:
        crc = 0
        with open(path, "rb") as f:
            while chunk := f.read(self.chunk_size):
                crc = zlib.crc32(chunk, crc)
        return format(crc & 0xFFFFFFFF, "08x")
