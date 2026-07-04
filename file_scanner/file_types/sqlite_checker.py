"""SQLite database integrity validation."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from file_scanner.logger import get_logger

SQLITE_EXTENSIONS = frozenset({"db", "sqlite", "sqlite3", "db3", "sdb", "s3db"})


class SqliteChecker:
    """Validates SQLite databases using PRAGMA integrity_check."""

    NAME = "sqlite"

    def __init__(self) -> None:
        self._logger = get_logger("checker.sqlite")

    def check(self, path: Path) -> tuple[str, str]:
        ext = path.suffix.lstrip(".").lower()
        if ext not in SQLITE_EXTENSIONS:
            return ("Unsupported Format", f"Not a SQLite file: .{ext}")

        # Quick magic number check
        try:
            header = path.read_bytes()[:16]
        except OSError as e:
            return ("Unreadable", str(e))

        if not header.startswith(b"SQLite format 3"):
            # Might be some other DB file
            return self._try_sqlite_check(path)

        return self._integrity_check(path)

    def _integrity_check(self, path: Path) -> tuple[str, str]:
        """Run PRAGMA integrity_check on the database."""
        try:
            conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
            cursor = conn.cursor()

            cursor.execute("PRAGMA integrity_check;")
            result = cursor.fetchone()

            if result is None:
                conn.close()
                return ("Healthy", "integrity_check returned NULL (OK)")

            result_text = result[0] if isinstance(result, tuple) else str(result)

            if result_text.lower() == "ok":
                # Get page count and size info
                try:
                    cursor.execute("PRAGMA page_count;")
                    pages = cursor.fetchone()[0]
                    cursor.execute("PRAGMA page_size;")
                    page_size = cursor.fetchone()[0]
                    db_size = pages * page_size
                except Exception:
                    db_size = 0

                conn.close()
                return ("Healthy", f"integrity OK, {db_size:,} bytes")

            # Integrity check found issues
            conn.close()
            return ("Corrupted", f"integrity_check: {result_text[:200]}")

        except sqlite3.OperationalError as e:
            return ("Corrupted", f"SQLite error: {e}")
        except sqlite3.DatabaseError as e:
            return ("Corrupted", f"Database error: {e}")
        except Exception as e:
            self._logger.debug("SQLite check failed for %s: %s", path, e)
            return ("Unknown Error", str(e))

    def _try_sqlite_check(self, path: Path) -> tuple[str, str]:
        """Try to open as SQLite even without magic header match."""
        try:
            conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
            cursor = conn.cursor()
            cursor.execute("PRAGMA integrity_check;")
            result = cursor.fetchone()
            conn.close()

            if result and isinstance(result, tuple):
                if result[0].lower() == "ok":
                    return ("Healthy", "integrity OK (no magic header)")
                return ("Corrupted", f"integrity_check: {result[0][:200]}")

            return ("Healthy", "integrity OK")
        except Exception:
            return ("Unsupported Format", "Not a valid SQLite file")

    @staticmethod
    def can_handle(extension: str) -> bool:
        return extension.lower() in SQLITE_EXTENSIONS
