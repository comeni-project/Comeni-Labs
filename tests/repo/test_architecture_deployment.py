"""Deployment views generated from Compose: each service a node, holding the containers it runs."""

import json
import sys

from support.paths import FIXTURES, ROOT

sys.path.insert(0, str(ROOT / "tools"))

from archmodel.deployment import normalise, render  # noqa: E402

RAW = json.loads((FIXTURES / "architecture" / "compose-config.json").read_text())
CONTAINERS = {
    "postgres": ["comeni.mendel_db", "comeni.wiener_db"],
    "ollama": ["comeni.ollama"],
    "wiener-worker": ["comeni.wiener.worker"],
}


def _text(raw=RAW, root="/home/someone/Comeni-Labs"):
    return render("development", normalise(raw, root), CONTAINERS)


def test_a_service_becomes_a_node_holding_its_containers():
    text = _text()
    assert "environment development" in text
    assert "postgres = service 'postgres'" in text
    assert "instanceOf comeni.mendel_db" in text and "instanceOf comeni.wiener_db" in text
    assert "wiener_worker = service 'wiener-worker'" in text
    assert "instanceOf comeni.wiener.worker" in text


def test_profiles_mounts_and_the_docker_socket_are_described():
    text = _text()
    worker = text[text.index("wiener_worker = service"):]
    worker = worker[: worker.index("instanceOf")]
    assert "Docker socket" in worker
    assert "data folders (read-only)" in worker
    assert "built from this repository" in worker
    ollama = text[text.index("ollama = service"):]
    assert "profile ai" in ollama[: ollama.index("instanceOf")]


def test_deployment_is_independent_of_the_checkout_path():
    moved = json.loads(json.dumps(RAW).replace("/home/someone/Comeni-Labs", "/srv/elsewhere/c"))
    assert _text() == _text(moved, "/srv/elsewhere/c")
    assert "/home/someone" not in _text()


def test_a_deployment_view_per_environment():
    assert "deployment view development {" in _text()
