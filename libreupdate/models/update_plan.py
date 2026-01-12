from __future__ import annotations

from dataclasses import dataclass, field

from .update_item import UpdateItem


@dataclass(frozen=True)
class UpdatePlan:
    selected: tuple[UpdateItem, ...] = field(default_factory=tuple)
    excluded: tuple[UpdateItem, ...] = field(default_factory=tuple)
    transaction_summary: dict[str, int] = field(default_factory=dict)
