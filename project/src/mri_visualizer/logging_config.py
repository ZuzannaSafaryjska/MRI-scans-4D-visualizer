"""Structured application logging with UTC timestamps and rotating log files."""

from __future__ import annotations

import logging
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path


class UTCFormatter(logging.Formatter):
    """Formatter that always outputs ISO-8601 UTC timestamps."""

    converter = time.gmtime


def configure_logging(logs_dir: Path, level: str = "INFO") -> logging.Logger:
    """Configure root logger with console output and rotating local log file."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / "mri_visualizer.log"

    formatter = UTCFormatter(
        fmt="%(asctime)sZ | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )

    root_logger = logging.getLogger("mri_visualizer")
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    root_logger.handlers.clear()

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=5 * 1024 * 1024,  # 5 MB per file
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)

    root_logger.info("Application logging initialized (log_file=%s)", log_file)
    return root_logger
