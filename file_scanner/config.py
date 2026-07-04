"""Configuration management for the file integrity scanner."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path
from typing import Optional


class HashMode(Enum):
    NONE = "none"
    MD5 = "md5"
    SHA256 = "sha256"
    CRC32 = "crc32"


class LogLevel(Enum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


@dataclass
class ScannerConfig:
    """Central configuration for the file integrity scanner."""

    # Scanning
    target_path: str = ""
    workers: int = 0  # 0 = auto-detect
    chunk_size: int = 4 * 1024 * 1024  # 4 MB
    timeout: float = 30.0  # seconds per file
    retry_count: int = 2
    extensions: list[str] = field(default_factory=list)  # empty = all

    # Hashing
    hash_mode: HashMode = HashMode.NONE

    # Output
    output_folder: str = "scan_results"
    log_level: LogLevel = LogLevel.INFO
    log_file: str = "scan.log"

    # Validators (disabled validators won't run)
    enabled_validators: list[str] = field(default_factory=lambda: [
        "generic", "image", "video", "audio", "archive",
        "pdf", "office", "sqlite", "executable",
    ])

    # Resume
    resume_file: str = "scan_progress.json"
    resume: bool = True

    # Corrupted files list
    generate_corrupted_list: bool = True
    corrupted_list_file: str = "corrupted_files.txt"

    # Corrupted file operations
    move_corrupted: str = ""  # destination path
    copy_corrupted: str = ""  # destination path
    delete_corrupted: bool = False
    quarantine: bool = False
    actions_log_file: str = "corrupted_actions.log"

    # Performance
    max_open_files: int = 256
    dir_walk_timeout: float = 60.0  # seconds for directory listing

    def __post_init__(self) -> None:
        if self.workers <= 0:
            cpu_count = os.cpu_count() or 4
            self.workers = min(cpu_count, 16)

    @property
    def output_dir(self) -> Path:
        return Path(self.output_folder)

    @property
    def log_path(self) -> Path:
        return self.output_dir / self.log_file

    @property
    def resume_path(self) -> Path:
        return self.output_dir / self.resume_file

    def is_validator_enabled(self, name: str) -> bool:
        return name in self.enabled_validators

    def save(self, path: Optional[Path] = None) -> None:
        """Save configuration to JSON file."""
        target = path or Path("scanner_config.json")
        data = asdict(self)
        data["hash_mode"] = self.hash_mode.value
        data["log_level"] = self.log_level.value
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> ScannerConfig:
        """Load configuration from JSON file."""
        data = json.loads(path.read_text(encoding="utf-8"))
        if "hash_mode" in data:
            data["hash_mode"] = HashMode(data["hash_mode"])
        if "log_level" in data:
            data["log_level"] = LogLevel(data["log_level"])
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
