"""Logging configuration for the file integrity scanner."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional

from file_scanner.config import ScannerConfig


_logger: Optional[logging.Logger] = None


def setup_logger(config: ScannerConfig) -> logging.Logger:
    """Initialize and configure the application logger."""
    global _logger

    if _logger is not None:
        return _logger

    logger = logging.getLogger("file_scanner")
    logger.setLevel(getattr(logging, config.log_level.value, logging.INFO))
    logger.handlers.clear()

    # Console handler
    console = logging.StreamHandler(sys.stderr)
    console.setLevel(logging.WARNING)
    console.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    ))
    logger.addHandler(console)

    # File handler
    log_path = config.log_path
    log_path.parent.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    ))
    logger.addHandler(file_handler)

    _logger = logger
    return logger


def get_logger(name: str = "file_scanner") -> logging.Logger:
    """Get a named logger instance."""
    global _logger
    if _logger is None:
        return logging.getLogger(name)
    return logging.getLogger(name)
