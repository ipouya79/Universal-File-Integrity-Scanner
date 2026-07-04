"""Resume support for interrupted scans."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Optional

from file_scanner.config import ScannerConfig
from file_scanner.logger import get_logger


class ResumeState:
    """Tracks scan progress for resumption after interruption."""

    def __init__(self, config: ScannerConfig) -> None:
        self.path = config.resume_path
        self.enabled = config.resume
        self._logger = get_logger("resume")
        self._completed: set[str] = set()
        self._start_time: float = 0.0
        self._load()

    def _load(self) -> None:
        """Load existing resume state from disk."""
        if not self.enabled:
            return
        try:
            if self.path.exists():
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self._completed = set(data.get("completed_files", []))
                self._start_time = data.get("start_time", time.time())
                self._logger.info(
                    "Resumed with %d previously completed files", len(self._completed)
                )
        except (json.JSONDecodeError, OSError) as e:
            self._logger.warning("Failed to load resume state: %s", e)
            self._completed = set()

    def save(self) -> None:
        """Persist current state to disk."""
        if not self.enabled:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "completed_files": list(self._completed),
                "start_time": self._start_time or time.time(),
                "last_save": time.time(),
                "total_completed": len(self._completed),
            }
            self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except OSError as e:
            self._logger.warning("Failed to save resume state: %s", e)

    def is_completed(self, file_path: str) -> bool:
        """Check if a file has already been scanned."""
        return file_path in self._completed

    def mark_completed(self, file_path: str) -> None:
        """Mark a file as successfully scanned."""
        self._completed.add(file_path)

    def start(self) -> None:
        """Mark scan start time."""
        self._start_time = time.time()

    @property
    def completed_count(self) -> int:
        return len(self._completed)

    def clear(self) -> None:
        """Clear all resume state."""
        self._completed.clear()
        if self.path.exists():
            try:
                self.path.unlink()
            except OSError:
                pass

    def should_save(self, interval: float = 30.0) -> bool:
        """Check if it's time to save (based on interval)."""
        return time.time() - getattr(self, "_last_save", 0.0) >= interval

    def reset_save_timer(self) -> None:
        self._last_save = time.time()
