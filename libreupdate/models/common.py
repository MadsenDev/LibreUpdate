from __future__ import annotations

from enum import Enum


class UpdateCategory(str, Enum):
    SECURITY = "security"
    BUGFIX = "bugfix"
    ENHANCEMENT = "enhancement"
    SYSTEM = "system"
    APPLICATION = "application"
    LIBRARY = "library"
    KERNEL = "kernel"


class RestartHint(str, Enum):
    NONE = "none"
    SERVICE = "service"
    REBOOT = "reboot"


class ImpactLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
