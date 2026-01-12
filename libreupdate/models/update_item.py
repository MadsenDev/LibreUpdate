from __future__ import annotations

from dataclasses import dataclass, field

from .common import ImpactLevel, RestartHint, UpdateCategory


@dataclass(frozen=True)
class UpdateItem:
    name: str
    arch: str | None = None
    installed_version: str | None = None
    candidate_version: str | None = None
    repo: str | None = None
    download_size: int | None = None
    category: UpdateCategory | None = None
    advisory_ids: tuple[str, ...] = field(default_factory=tuple)
    cves: tuple[str, ...] = field(default_factory=tuple)
    restart_hint: RestartHint = RestartHint.NONE
    impact_level: ImpactLevel | None = None
