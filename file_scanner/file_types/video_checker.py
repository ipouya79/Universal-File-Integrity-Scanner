"""Video format validation using FFmpeg."""

from __future__ import annotations

import json
import subprocess
import shutil
from pathlib import Path

from file_scanner.config import ScannerConfig
from file_scanner.logger import get_logger

VIDEO_EXTENSIONS = frozenset({
    "mp4", "mkv", "avi", "mov", "wmv", "flv", "mpeg", "mpg",
    "webm", "m4v", "ts", "vob", "3gp", "mts",
})


class VideoChecker:
    """Validates video files by running FFmpeg decode checks."""

    NAME = "video"

    def __init__(self, config: ScannerConfig) -> None:
        self.config = config
        self._logger = get_logger("checker.video")
        self._ffmpeg_path = shutil.which("ffmpeg")
        self._ffprobe_path = shutil.which("ffprobe")

    def check(self, path: Path) -> tuple[str, str]:
        ext = path.suffix.lstrip(".").lower()
        if ext not in VIDEO_EXTENSIONS:
            return ("Unsupported Format", f"No video checker for .{ext}")

        if not self._ffmpeg_path:
            return self._fallback_check(path)

        return self._decode_check(path)

    def _decode_check(self, path: Path) -> tuple[str, str]:
        """Use FFmpeg to decode the entire video stream."""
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
                timeout=self.config.timeout * 4,  # Videos can take longer
                cwd=str(path.parent),
            )

            stderr = proc.stderr.strip()

            if proc.returncode == 0 and not stderr:
                return self._probe_info(path)

            if stderr:
                # Parse error output
                error_line = stderr.split("\n")[0] if stderr else "Unknown error"

                # Try to extract timestamp
                timestamp = self._extract_timestamp(stderr)
                frame = self._extract_frame(stderr)

                detail = error_line
                if timestamp:
                    detail += f"\nTimestamp: {timestamp}"
                if frame:
                    detail += f"\nFrame: {frame}"

                return ("Corrupted", detail)

            return ("Healthy", "FFmpeg decode completed without errors")

        except subprocess.TimeoutExpired:
            return ("Timeout", "FFmpeg decode exceeded timeout")
        except FileNotFoundError:
            return ("Unsupported Format", "FFmpeg not found")
        except Exception as e:
            self._logger.debug("Video check failed for %s: %s", path, e)
            return ("Unknown Error", str(e))

    def _probe_info(self, path: Path) -> tuple[str, str]:
        """Get video metadata from FFprobe."""
        if not self._ffprobe_path:
            return ("Healthy", "FFmpeg decode passed")

        cmd = [
            self._ffprobe_path,
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
            )
            if proc.returncode == 0:
                info = json.loads(proc.stdout)
                fmt = info.get("format", {})
                duration = fmt.get("duration", "unknown")
                streams = info.get("streams", [])
                video_streams = [s for s in streams if s.get("codec_type") == "video"]
                codec = video_streams[0].get("codec_name", "unknown") if video_streams else "unknown"
                return ("Healthy", f"{codec}, duration: {duration}s")
        except Exception:
            pass

        return ("Healthy", "FFmpeg decode passed")

    def _fallback_check(self, path: Path) -> tuple[str, str]:
        """Basic check when FFmpeg is not available."""
        try:
            size = path.stat().st_size
            if size < 8:
                return ("Corrupted", "File too small for video")
            return ("Unsupported Format", "FFmpeg not installed; cannot validate video")
        except OSError as e:
            return ("Unreadable", str(e))

    def _extract_timestamp(self, stderr: str) -> str | None:
        """Extract timestamp from FFmpeg error output."""
        import re
        # Look for patterns like "time=01:42:19.00"
        match = re.search(r"time=(\d{2}:\d{2}:\d{2}\.\d+)", stderr)
        if match:
            return match.group(1)
        # Look for "pts_time:123.456"
        match = re.search(r"pts_time:(\d+\.?\d*)", stderr)
        if match:
            secs = float(match.group(1))
            h = int(secs // 3600)
            m = int((secs % 3600) // 60)
            s = int(secs % 60)
            return f"{h:02d}:{m:02d}:{s:02d}"
        return None

    def _extract_frame(self, stderr: str) -> str | None:
        """Extract frame number from FFmpeg error output."""
        import re
        match = re.search(r"frame=\s*(\d+)", stderr)
        if match:
            return match.group(1)
        return None

    @staticmethod
    def can_handle(extension: str) -> bool:
        return extension.lower() in VIDEO_EXTENSIONS
