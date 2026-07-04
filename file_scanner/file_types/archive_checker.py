"""Archive format validation."""

from __future__ import annotations

import hashlib
import tarfile
import zipfile
from pathlib import Path
from typing import Optional

from file_scanner.logger import get_logger

ARCHIVE_EXTENSIONS = frozenset({
    "zip", "tar", "gz", "tgz", "bz2", "xz", "7z", "rar",
})


class ArchiveChecker:
    """Validates archive files by inspecting structure and CRC."""

    NAME = "archive"

    def __init__(self) -> None:
        self._logger = get_logger("checker.archive")

    def check(self, path: Path) -> tuple[str, str]:
        ext = path.suffix.lstrip(".").lower()

        # Handle compound extensions like .tar.gz
        full_name = path.name.lower()
        if full_name.endswith(".tar.gz") or full_name.endswith(".tgz"):
            return self._check_tar_gz(path)
        if full_name.endswith(".tar.bz2"):
            return self._check_tar_bz2(path)
        if full_name.endswith(".tar.xz"):
            return self._check_tar_xz(path)

        if ext == "zip":
            return self._check_zip(path)
        elif ext in ("tar",):
            return self._check_tar(path)
        elif ext in ("gz",):
            return self._check_gzip(path)
        elif ext == "7z":
            return self._check_7z(path)
        elif ext == "rar":
            return self._check_rar(path)

        return ("Unsupported Format", f"No archive checker for .{ext}")

    def _check_zip(self, path: Path) -> tuple[str, str]:
        """Validate ZIP archive structure and CRC."""
        try:
            with zipfile.ZipFile(path, "r") as zf:
                bad_crc = zf.testzip()
                if bad_crc is not None:
                    return ("Corrupted", f"CRC mismatch in: {bad_crc}")

                entries = zf.namelist()
                return ("Healthy", f"ZIP archive, {len(entries)} entries")

        except zipfile.BadZipFile as e:
            return ("Corrupted", f"Bad ZIP: {e}")
        except zipfile.LargeFileNotAllowedError:
            # Try with allowZip64
            try:
                with zipfile.ZipFile(path, "r", allowZip64=True) as zf:
                    bad_crc = zf.testzip()
                    if bad_crc is not None:
                        return ("Corrupted", f"CRC mismatch in: {bad_crc}")
                    return ("Healthy", f"ZIP64 archive, {len(zf.namelist())} entries")
            except Exception as e2:
                return ("Corrupted", f"Bad ZIP64: {e2}")
        except MemoryError:
            return ("Unreadable", "ZIP too large to validate in memory")
        except Exception as e:
            self._logger.debug("ZIP check failed for %s: %s", path, e)
            return ("Unknown Error", str(e))

    def _check_tar(self, path: Path) -> tuple[str, str]:
        """Validate TAR archive."""
        try:
            count = 0
            with tarfile.open(path, "r") as tf:
                for member in tf:
                    count += 1
                    # Verify the member is accessible
                    if member.isfile():
                        f = tf.extractfile(member)
                        if f is not None:
                            f.read(1)  # Read one byte to verify access
                            f.close()
            return ("Healthy", f"TAR archive, {count} entries")
        except tarfile.TarError as e:
            return ("Corrupted", f"TAR error: {e}")
        except EOFError:
            return ("Corrupted", "Truncated TAR archive")
        except Exception as e:
            self._logger.debug("TAR check failed for %s: %s", path, e)
            return ("Unknown Error", str(e))

    def _check_tar_gz(self, path: Path) -> tuple[str, str]:
        """Validate TAR.GZ archive."""
        try:
            count = 0
            with tarfile.open(path, "r:gz") as tf:
                for member in tf:
                    count += 1
                    if member.isfile():
                        f = tf.extractfile(member)
                        if f is not None:
                            f.read(1)
                            f.close()
            return ("Healthy", f"TAR.GZ archive, {count} entries")
        except tarfile.TarError as e:
            return ("Corrupted", f"TAR.GZ error: {e}")
        except EOFError:
            return ("Corrupted", "Truncated TAR.GZ archive")
        except Exception as e:
            self._logger.debug("TAR.GZ check failed for %s: %s", path, e)
            return ("Unknown Error", str(e))

    def _check_tar_bz2(self, path: Path) -> tuple[str, str]:
        """Validate TAR.BZ2 archive."""
        try:
            count = 0
            with tarfile.open(path, "r:bz2") as tf:
                for member in tf:
                    count += 1
            return ("Healthy", f"TAR.BZ2 archive, {count} entries")
        except tarfile.TarError as e:
            return ("Corrupted", f"TAR.BZ2 error: {e}")
        except Exception as e:
            self._logger.debug("TAR.BZ2 check failed for %s: %s", path, e)
            return ("Unknown Error", str(e))

    def _check_tar_xz(self, path: Path) -> tuple[str, str]:
        """Validate TAR.XZ archive."""
        try:
            count = 0
            with tarfile.open(path, "r:xz") as tf:
                for member in tf:
                    count += 1
            return ("Healthy", f"TAR.XZ archive, {count} entries")
        except tarfile.TarError as e:
            return ("Corrupted", f"TAR.XZ error: {e}")
        except Exception as e:
            self._logger.debug("TAR.XZ check failed for %s: %s", path, e)
            return ("Unknown Error", str(e))

    def _check_gzip(self, path: Path) -> tuple[str, str]:
        """Validate a standalone GZIP file."""
        import gzip
        try:
            with gzip.open(path, "rb") as f:
                # Stream through entire file
                while True:
                    chunk = f.read(65536)
                    if not chunk:
                        break
            return ("Healthy", "GZIP file valid")
        except gzip.BadGzipFile as e:
            return ("Corrupted", f"Bad GZIP: {e}")
        except Exception as e:
            self._logger.debug("GZIP check failed for %s: %s", path, e)
            return ("Unknown Error", str(e))

    def _check_7z(self, path: Path) -> tuple[str, str]:
        """Basic 7z validation (checks header magic)."""
        try:
            header = path.read_bytes()[:6]
            if header == b"7z\xbc\xaf\x27\x1c":
                return ("Healthy", "7z archive (header valid, full validation requires py7zr)")
            return ("Corrupted", "Invalid 7z header")
        except OSError as e:
            return ("Unreadable", str(e))

    def _check_rar(self, path: Path) -> tuple[str, str]:
        """Basic RAR validation."""
        try:
            header = path.read_bytes()[:4]
            if header == b"Rar!":
                return ("Healthy", "RAR archive (header valid, full validation requires unrar)")
            return ("Corrupted", "Invalid RAR header")
        except OSError as e:
            return ("Unreadable", str(e))

    @staticmethod
    def can_handle(extension: str) -> bool:
        return extension.lower() in ARCHIVE_EXTENSIONS
