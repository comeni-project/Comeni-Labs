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


def test_optional_and_development_only_services_sit_in_their_own_boxes():
    raw = json.loads(json.dumps(RAW))
    raw["services"]["grafana"] = {"image": "grafana/grafana", "profiles": ["telemetry"]}
    raw["services"]["wiki"] = {"image": "squidfunk/mkdocs-material:9"}
    text = _text(raw)
    telemetry = text[text.index("telemetry = zone 'Telemetry (optional)' {"):]
    assert telemetry.index("grafana = service") < telemetry.index("\n    }\n")
    docs = text[text.index("docs = zone 'The docs site' {"):]
    assert docs.index("wiki = service") < docs.index("\n    }\n")
    assert "postgres = service" not in telemetry[: telemetry.index("\n    }\n")]
    assert "include development.telemetry.*" in text and "include development.docs.*" in text


def test_one_container_in_several_services_is_titled_by_each_service():
    raw = json.loads(json.dumps(RAW))
    raw["services"]["grafana"] = {"image": "grafana/grafana", "profiles": ["telemetry"]}
    raw["services"]["clickhouse"] = {"image": "clickhouse/server", "profiles": ["telemetry"]}
    shared = {**CONTAINERS, "grafana": ["comeni.telemetry"], "clickhouse": ["comeni.telemetry"]}
    text = render("development", normalise(raw, "/home/someone/Comeni-Labs"), shared)
    assert "instanceOf comeni.telemetry 'grafana'" in text
    assert "instanceOf comeni.telemetry 'clickhouse'" in text
    assert "instanceOf comeni.wiener.worker\n" in text


def test_the_docker_socket_is_named_wherever_it_comes_from():
    """The socket's host path is a setting (`DOCKER_SOCKET`, rootless Docker keeps it elsewhere);
    what marks host-level control is where it is mounted inside the container."""
    from archmodel.deployment import _describe

    service = {"build": {}, "volumes": [{"type": "bind",
                                          "source": "${DOCKER_SOCKET:-/var/run/docker.sock}",
                                          "target": "/var/run/docker.sock"}]}
    assert "has the Docker socket (host-level control)" in _describe(service)
