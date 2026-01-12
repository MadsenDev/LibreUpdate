from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .paths import config_dir, ensure_dirs

CONFIG_FILENAME = "config.json"


def config_path() -> Path:
    return config_dir() / CONFIG_FILENAME


def load_config() -> dict[str, Any]:
    ensure_dirs()
    path = config_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def save_config(data: dict[str, Any]) -> None:
    ensure_dirs()
    path = config_path()
    path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
