from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ApplyResult:
    success: bool
    message: str | None = None
    details: str | None = None
