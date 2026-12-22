"""One way to run an inspection in its own process: every failure is an unreadable report."""

import sys

from comeni_inspect import wire
from comeni_inspect.launch import Launcher

REQUEST = wire.Request.model_validate({
    "format": {"id": "f", "version": "1.0.0", "path": "/x"},
    "codec": None, "measures": [], "files": [], "cap_bytes": 1})


def _launch(script: str, timeout_s: float = 10.0) -> wire.Report:
    return Launcher([sys.executable, "-c", script], timeout_s, {}).launch(REQUEST, [])


def test_a_killed_child_is_unreadable():
    report = _launch("import os, signal; os.kill(os.getpid(), signal.SIGKILL)")
    assert report.unreadable and "stopped" in report.unreadable


def test_empty_stdout_is_unreadable():
    assert _launch("pass").unreadable == "the inspector's report could not be read"


def test_a_timeout_is_unreadable():
    assert _launch("import time; time.sleep(30)", timeout_s=0.5).unreadable == "took too long"


def test_a_good_report_is_returned():
    report = _launch("print('{\"type_id\": \"fastq.reads\"}')")
    assert report.unreadable is None and report.type_id == "fastq.reads"
