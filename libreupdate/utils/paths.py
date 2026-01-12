from __future__ import annotations

from pathlib import Path

APP_NAME = "libreupdate"


def config_dir() -> Path:
    return Path.home() / ".config" / APP_NAME


def cache_dir() -> Path:
    return Path.home() / ".cache" / APP_NAME


def ensure_dirs() -> None:
    config_dir().mkdir(parents=True, exist_ok=True)
    cache_dir().mkdir(parents=True, exist_ok=True)
