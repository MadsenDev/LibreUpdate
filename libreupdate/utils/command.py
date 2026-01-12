from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass
import selectors
from typing import Callable, Iterable


@dataclass(frozen=True)
class CommandResult:
    args: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str
    duration_s: float


class CommandError(RuntimeError):
    def __init__(self, result: CommandResult) -> None:
        super().__init__(f"Command failed with exit code {result.returncode}: {' '.join(result.args)}")
        self.result = result


def run_command(
    args: Iterable[str],
    timeout_s: float | None = 30.0,
    check: bool = False,
) -> CommandResult:
    args_tuple = tuple(args)
    start = time.monotonic()
    env = os.environ.copy()
    env["LC_ALL"] = "C"
    completed = subprocess.run(
        args_tuple,
        capture_output=True,
        text=True,
        timeout=timeout_s,
        env=env,
    )
    duration = time.monotonic() - start

    result = CommandResult(
        args=args_tuple,
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
        duration_s=duration,
    )

    if check and result.returncode != 0:
        raise CommandError(result)

    return result


def run_command_stream(
    args: Iterable[str],
    on_output: Callable[[str], None] | None = None,
    timeout_s: float | None = 300.0,
) -> CommandResult:
    args_tuple = tuple(args)
    start = time.monotonic()
    env = os.environ.copy()
    env["LC_ALL"] = "C"

    output_lines: list[str] = []
    process = subprocess.Popen(
        args_tuple,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
    )
    assert process.stdout is not None
    selector = selectors.DefaultSelector()
    selector.register(process.stdout, selectors.EVENT_READ)
    timed_out = False
    while True:
        if timeout_s is not None and (time.monotonic() - start) > timeout_s:
            timed_out = True
            process.kill()
            break
        if process.poll() is not None:
            break
        events = selector.select(timeout=0.2)
        for key, _mask in events:
            line = key.fileobj.readline()
            if not line:
                continue
            line = line.rstrip("\n")
            output_lines.append(line)
            if on_output is not None:
                on_output(line)

    if process.stdout:
        for line in process.stdout:
            line = line.rstrip("\n")
            output_lines.append(line)
            if on_output is not None:
                on_output(line)

    returncode = process.wait()
    if timed_out:
        output_lines.append(f"Command timed out after {timeout_s:.0f}s.")
        returncode = 124
    duration = time.monotonic() - start

    return CommandResult(
        args=args_tuple,
        returncode=returncode,
        stdout="\n".join(output_lines),
        stderr="",
        duration_s=duration,
    )
