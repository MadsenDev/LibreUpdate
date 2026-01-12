from __future__ import annotations

import logging
from pathlib import Path

from .paths import cache_dir, ensure_dirs

LOG_FILENAME = "libreupdate.log"


def log_path() -> Path:
    return cache_dir() / LOG_FILENAME


def setup_logging(level: int = logging.INFO) -> None:
    ensure_dirs()
    log_file = log_path()
    formatter = logging.Formatter(
        fmt="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    if not any(
        isinstance(handler, logging.StreamHandler)
        and not isinstance(handler, logging.FileHandler)
        for handler in root_logger.handlers
    ):
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        root_logger.addHandler(console_handler)

    if not any(isinstance(handler, logging.FileHandler) for handler in root_logger.handlers):
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
