from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SimulationResult:
    upgrades: tuple[str, ...] = field(default_factory=tuple)
    installs: tuple[str, ...] = field(default_factory=tuple)
    removals: tuple[str, ...] = field(default_factory=tuple)
    downgrades: tuple[str, ...] = field(default_factory=tuple)
    kept_back: tuple[str, ...] = field(default_factory=tuple)
    disk_delta: int | None = None
    reboot_required: bool = False
    reboot_reason: str | None = None
