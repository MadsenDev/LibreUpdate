from __future__ import annotations

import os
from typing import Iterable


def is_root() -> bool:
    return os.geteuid() == 0


def wrap_privileged_command(args: Iterable[str]) -> list[str]:
    args_list = list(args)
    if is_root():
        return args_list
    return ["pkexec", *args_list]
