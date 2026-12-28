"""What is stopped before a pre-upgrade backup: everything Compose runs but the database, read from
Compose, so a new service that writes cannot be missed (whole-branch review of audit 5)."""

import importlib.util

from support.paths import ROOT


def _tool():
    spec = importlib.util.spec_from_file_location("backup", ROOT / "tools/backup.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_service_but_the_database_is_stopped():
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)

        class Done:
            stdout = "postgres\nredis\napi\nwiener-worker\nsome-new-writer\n"
        return Done()

    _tool().stop_writers(["docker", "compose", "-f", "x.yml"], run=run)
    assert calls[-1] == ["docker", "compose", "-f", "x.yml", "stop", "redis", "api",
                         "wiener-worker", "some-new-writer"]


def test_the_makefile_names_no_services_to_stop():
    text = (ROOT / "Makefile").read_text()
    assert "WRITERS" not in text
