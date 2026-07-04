"""Utility functions for file operations and general helpers."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Optional


def format_size(size_bytes: int) -> str:
    """Format byte count into human-readable string."""
    if size_bytes < 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size_bytes)
    for unit in units:
        if abs(value) < 1024.0:
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} PB"


def format_duration(seconds: float) -> str:
    """Format seconds into HH:MM:SS string."""
    if seconds < 0:
        return "00:00:00"
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def format_speed(bytes_per_sec: float) -> str:
    """Format throughput into human-readable speed string."""
    return f"{format_size(int(bytes_per_sec))}/s"


def safe_stat(path: Path) -> Optional[os.stat_result]:
    """Safely stat a file, returning None on error."""
    try:
        return path.stat()
    except (OSError, PermissionError):
        return None


def is_file_readable(path: Path) -> bool:
    """Check if a file exists and is readable."""
    try:
        with open(path, "rb") as f:
            f.read(1)
        return True
    except (OSError, PermissionError):
        return False


def get_extension(path: Path) -> str:
    """Get lowercase file extension without the dot."""
    return path.suffix.lstrip(".").lower()


def chunked_stream(f, chunk_size: int):
    """Yield chunks from a file object."""
    while True:
        chunk = f.read(chunk_size)
        if not chunk:
            break
        yield chunk


def timeit():
    """Return current monotonic time as a float."""
    return time.monotonic()


def elapsed_since(start: float) -> float:
    """Return seconds elapsed since start time."""
    return time.monotonic() - start
