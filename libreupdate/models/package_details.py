from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class PackageDetails:
    summary: str | None = None
    description: str | None = None
    homepage: str | None = None
    maintainer: str | None = None
    changelog_excerpt: str | None = None
    files_changed: tuple[str, ...] = field(default_factory=tuple)
