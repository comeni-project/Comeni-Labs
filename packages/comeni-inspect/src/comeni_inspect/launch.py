"""Run one inspection in its own process: the one way, for the API, the forge and the harness.

**Every failure is an answer, never an exception.** A hang, a crash, a kill, an empty or broken
report: each comes back as a report that is `unreadable`, with the reason. A caller never has to
check an exit code to know whether the piece read the file, so none can forget to.
"""

from __future__ import annotations

import io
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from comeni_inspect import wire


def runner_command(memory_bytes: int) -> list[str]:
    """The inspection runner, which caps its own memory (a parser that allocates past it dies,
    alone)."""
    return [sys.executable, "-m", "comeni_inspect.run", "--memory-bytes", str(memory_bytes)]


@dataclass(frozen=True)
class Launcher:
    command: Sequence[str]
    timeout_s: float
    environment: Mapping[str, str]
    """All the child sees of this process's environment: none of the server's secrets."""
    cwd: str = "/"
    """The child reads nothing from its working folder."""

    def launch(self, request: wire.Request, payloads: list[bytes]) -> wire.Report:
        buffer = io.BytesIO()
        wire.write_request(buffer, request, payloads)
        try:
            done = subprocess.run(list(self.command), input=buffer.getvalue(),
                                  capture_output=True, timeout=self.timeout_s,
                                  env=dict(self.environment), cwd=self.cwd, check=False)
        except subprocess.TimeoutExpired:
            # `run` kills the child on a timeout and waits for it before raising, so nothing is
            # left behind.
            return _unreadable("took too long")
        except OSError as error:
            return _unreadable(f"the inspector could not start: {type(error).__name__}")
        if done.returncode != 0:
            return _unreadable(f"the inspector stopped (exit {done.returncode})")
        try:
            return wire.Report.model_validate_json(done.stdout)
        except ValueError:
            return _unreadable("the inspector's report could not be read")


def _unreadable(reason: str) -> wire.Report:
    return wire.Report(type_id=None, facts={}, unreadable=reason)
