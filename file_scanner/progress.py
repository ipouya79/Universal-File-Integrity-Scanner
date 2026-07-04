"""Progress tracking and display for the file integrity scanner."""

from __future__ import annotations

import sys
import time
from typing import Optional

from file_scanner.config import ScannerConfig
from file_scanner.utils import format_duration, format_size, format_speed


class ScanStats:
    """Accumulates scan statistics in a thread-safe manner."""

    __slots__ = (
        "_lock", "total_files", "scanned_files", "healthy",
        "corrupted", "unreadable", "partial", "permission_denied",
        "timeout", "unsupported", "unknown_error", "total_bytes",
        "scan_bytes", "start_time",
    )

    def __init__(self, total_files: int = 0) -> None:
        import threading
        self._lock = threading.Lock()
        self.total_files = total_files
        self.scanned_files = 0
        self.healthy = 0
        self.corrupted = 0
        self.unreadable = 0
        self.partial = 0
        self.permission_denied = 0
        self.timeout = 0
        self.unsupported = 0
        self.unknown_error = 0
        self.total_bytes = 0
        self.scan_bytes = 0
        self.start_time = time.monotonic()

    def increment(self, status: str, bytes_read: int = 0) -> None:
        """Thread-safe increment of a status counter."""
        with self._lock:
            self.scanned_files += 1
            self.scan_bytes += bytes_read

            status_lower = status.lower()
            if status_lower == "healthy":
                self.healthy += 1
            elif status_lower == "corrupted":
                self.corrupted += 1
            elif status_lower == "unreadable":
                self.unreadable += 1
            elif status_lower in ("partially readable", "partial"):
                self.partial += 1
            elif status_lower == "permission denied":
                self.permission_denied += 1
            elif status_lower == "timeout":
                self.timeout += 1
            elif status_lower == "unsupported format":
                self.unsupported += 1
            elif status_lower == "unknown error":
                self.unknown_error += 1

    def add_bytes(self, count: int) -> None:
        with self._lock:
            self.total_bytes += count

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self.start_time

    @property
    def speed(self) -> float:
        """Bytes per second."""
        elapsed = self.elapsed
        if elapsed <= 0:
            return 0.0
        return self.scan_bytes / elapsed

    @property
    def files_per_sec(self) -> float:
        elapsed = self.elapsed
        if elapsed <= 0:
            return 0.0
        return self.scanned_files / elapsed

    @property
    def remaining(self) -> int:
        return max(0, self.total_files - self.scanned_files)

    @property
    def eta_seconds(self) -> float:
        fps = self.files_per_sec
        if fps <= 0:
            return 0.0
        return self.remaining / fps

    @property
    def percent(self) -> float:
        if self.total_files <= 0:
            return 0.0
        return min(100.0, (self.scanned_files / self.total_files) * 100.0)


class ProgressDisplay:
    """Renders a professional progress bar to the console."""

    BAR_WIDTH = 40

    def __init__(self, stats: ScanStats, config: ScannerConfig) -> None:
        self.stats = stats
        self.config = config
        self._last_update = 0.0
        self._update_interval = 0.5  # seconds

    def update(self, force: bool = False) -> None:
        """Refresh the progress display if enough time has elapsed."""
        now = time.monotonic()
        if not force and (now - self._last_update) < self._update_interval:
            return
        self._last_update = now
        self._render()

    def _render(self) -> None:
        stats = self.stats
        pct = stats.percent
        filled = int(self.BAR_WIDTH * pct / 100)
        empty = self.BAR_WIDTH - filled
        bar = "\u2588" * filled + "\u2591" * empty

        lines = [
            "",
            f"  {bar}",
            f"  {pct:5.1f}%",
            f"  {stats.scanned_files:,} / {stats.total_files:,} files",
            f"  Speed: {format_speed(stats.speed)} | "
            f"Files/s: {stats.files_per_sec:.1f}",
            f"  Elapsed: {format_duration(stats.elapsed)} | "
            f"ETA: {format_duration(stats.eta_seconds)}",
            "",
            f"  Healthy: {stats.healthy:,}  |  "
            f"Corrupted: {stats.corrupted:,}  |  "
            f"Unreadable: {stats.unreadable:,}",
            f"  Partial: {stats.partial:,}  |  "
            f"Permission Denied: {stats.permission_denied:,}  |  "
            f"Timeout: {stats.timeout:,}",
            "",
        ]

        # Move cursor up and overwrite
        sys.stderr.write(f"\033[{len(lines) + 1}A")
        for line in lines:
            sys.stderr.write(f"\033[2K{line}\n")
        sys.stderr.flush()

    def finalize(self) -> None:
        """Print final summary."""
        stats = self.stats
        sys.stderr.write("\n")
        sys.stderr.write("  === Scan Complete ===\n")
        sys.stderr.write(f"  Total files: {stats.total_files:,}\n")
        sys.stderr.write(f"  Duration: {format_duration(stats.elapsed)}\n")
        sys.stderr.write(f"  Average speed: {format_speed(stats.speed)}\n")
        sys.stderr.write(f"  Healthy: {stats.healthy:,}\n")
        sys.stderr.write(f"  Corrupted: {stats.corrupted:,}\n")
        sys.stderr.write(f"  Unreadable: {stats.unreadable:,}\n")
        sys.stderr.write(f"  Partial: {stats.partial:,}\n")
        sys.stderr.write(f"  Permission Denied: {stats.permission_denied:,}\n")
        sys.stderr.write(f"  Timeout: {stats.timeout:,}\n")
        sys.stderr.write(f"  Unsupported: {stats.unsupported:,}\n")
        sys.stderr.write(f"  Unknown Error: {stats.unknown_error:,}\n")
        sys.stderr.flush()

    def init_display(self) -> None:
        """Initialize terminal display area."""
        blank_lines = "\n" * 12
        sys.stderr.write(blank_lines)
        sys.stderr.flush()
