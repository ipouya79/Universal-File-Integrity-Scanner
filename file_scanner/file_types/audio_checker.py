"""Audio format validation using FFmpeg."""

from __future__ import annotations

import subprocess
import shutil
from pathlib import Path

from file_scanner.config import ScannerConfig
from file_scanner.logger import get_logger

AUDIO_EXTENSIONS = frozenset({
    "mp3", "aac", "wav", "ogg", "opus", "flac", "m4a",
    "wma", "ape", "alac", "aiff", "mid", "midi",
})


class AudioChecker:
    """Validates audio files by running FFmpeg decode checks."""

    NAME = "audio"

    def __init__(self, config: ScannerConfig) -> None:
        self.config = config
        self._logger = get_logger("checker.audio")
        self._ffmpeg_path = shutil.which("ffmpeg")

    def check(self, path: Path) -> tuple[str, str]:
        ext = path.suffix.lstrip(".").lower()
        if ext not in AUDIO_EXTENSIONS:
            return ("Unsupported Format", f"No audio checker for .{ext}")

        if not self._ffmpeg_path:
            return self._fallback_check(path)

        return self._decode_check(path)

    def _decode_check(self, path: Path) -> tuple[str, str]:
        """Decode entire audio file with FFmpeg."""
        cmd = [
            self._ffmpeg_path,
            "-v", "error",
            "-i", str(path),
            "-f", "null",
            "-",
        ]

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.config.timeout * 3,
                cwd=str(path.parent),
            )

            stderr = proc.stderr.strip()

            if proc.returncode == 0 and not stderr:
                return ("Healthy", "FFmpeg audio decode passed")

            if stderr:
                error_line = stderr.split("\n")[0] if stderr else "Unknown error"
                return ("Corrupted", error_line)

            return ("Healthy", "Decode completed")

        except subprocess.TimeoutExpired:
            return ("Timeout", "Audio decode exceeded timeout")
        except FileNotFoundError:
            return ("Unsupported Format", "FFmpeg not found")
        except Exception as e:
            self._logger.debug("Audio check failed for %s: %s", path, e)
            return ("Unknown Error", str(e))

    def _fallback_check(self, path: Path) -> tuple[str, str]:
        """Basic header check when FFmpeg is unavailable."""
        try:
            header = path.read_bytes()[:16]
        except (OSError, PermissionError):
            return ("Unreadable", "Cannot read file header")

        # MP3: check for ID3 tag or frame sync
        if header[:3] == b"ID3":
            return ("Healthy", "MP3 with ID3 tag (FFmpeg not installed)")
        if len(header) >= 2 and header[0] == 0xFF and (header[1] & 0xE0) == 0xE0:
            return ("Healthy", "MP3 frame sync found (FFmpeg not installed)")

        # WAV: RIFF header
        if header[:4] == b"RIFF" and header[8:12] == b"WAVE":
            return ("Healthy", "WAV RIFF header found (FFmpeg not installed)")

        # FLAC
        if header[:4] == b"fLaC":
            return ("Healthy", "FLAC header found (FFmpeg not installed)")

        # OGG
        if header[:4] == b"OggS":
            return ("Healthy", "OGG container found (FFmpeg not installed)")

        return ("Unsupported Format", "FFmpeg not installed; cannot fully validate audio")

    @staticmethod
    def can_handle(extension: str) -> bool:
        return extension.lower() in AUDIO_EXTENSIONS
