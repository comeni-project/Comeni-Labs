"""Deployment views, generated from the Compose files (C4's supplementary deployment diagram).

`docker compose -f … config --no-interpolate --format json` merges the files (the production file
is an overlay that uses Compose's own `!reset`) without reading `.env` or the shell, so the result
is the same on every machine once the checkout's path is replaced by `.`. Each service becomes a
node holding the containers whose `metadata.compose` names it.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from comeni_flow.likec4 import quote

ENVIRONMENTS = {
    "development": ("Development", ["docker-compose.yml"]),
    "production": ("Production", ["docker-compose.yml", "ops/compose/prod.yml"]),
}
"""Each environment and the Compose files merged for it. The `forget` and `ollama-rocm` overlays
change storage and the GPU, not what runs where, so they are not environments."""


def available() -> bool:
    return shutil.which("docker") is not None


def config(root: Path, files: list[str]) -> dict:
    """The merged Compose model, uninterpolated and with the checkout's path made relative."""
    argv = ["docker", "compose", *[a for f in files for a in ("-f", f)],
            "config", "--no-interpolate", "--format", "json"]
    env = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", "")}
    done = subprocess.run(argv, cwd=root, env=env, capture_output=True, text=True, check=True)
    return normalise(json.loads(done.stdout), str(root.resolve()))


def normalise(raw: dict, root: str) -> dict:
    """Replace the checkout's absolute path with `.` everywhere, so output is machine-free."""
    return json.loads(json.dumps(raw, sort_keys=True).replace(root, "."))


def _ident(name: str) -> str:
    return name.replace("-", "_")


def _describe(service: dict) -> str:
    parts = []
    if "build" in service:
        parts.append("built from this repository")
    elif "image" in service:
        parts.append(f"image {service['image']}")
    for profile in service.get("profiles", []):
        parts.append(f"profile {profile} (optional)")
    for volume in service.get("volumes", []):
        source = str(volume.get("source", ""))
        # By where it lands: the host path is a setting (DOCKER_SOCKET; rootless Docker).
        if volume.get("target") == "/var/run/docker.sock":
            parts.append("has the Docker socket (host-level control)")
        elif volume.get("read_only") and "DATA_ROOT" in source:
            parts.append("reads your data folders (read-only)")
        elif volume.get("type") == "volume" and source and "/" not in source and "$" not in source:
            parts.append(f"keeps volume {source}")
    return "; ".join(parts)


ZONES = {"telemetry": "Telemetry (optional)", "docs": "The docs site"}
"""Boxes for services a reader can set aside: the optional telemetry stack and the docs site."""


def _zone(name: str, service: dict) -> str | None:
    if "telemetry" in service.get("profiles", []):
        return "telemetry"
    return "docs" if name == "wiki" else None


def _service(name: str, service: dict, containers: dict[str, list[str]], pad: str,
             shared: set[str]) -> list[str]:
    lines = [f"{pad}{_ident(name)} = service {quote(name)} {{"]
    description = _describe(service)
    if description:
        lines.append(f"{pad}  description {quote(description)}")
    # A container several services run (the telemetry store) would show one title three times.
    lines += [f"{pad}  instanceOf {element}" + (f" {quote(name)}" if element in shared else "")
              for element in sorted(containers.get(name, []))]
    return lines + [f"{pad}}}"]


def render(environment: str, model: dict, containers: dict[str, list[str]]) -> str:
    """One deployment environment and its view, as LikeC4 text."""
    title = ENVIRONMENTS.get(environment, (environment.title(), []))[0]
    lines = ["deployment {", f"  environment {environment} {{", f"    title {quote(title)}"]
    services = sorted(model.get("services", {}).items())
    running = [e for n, _ in services for e in set(containers.get(n, []))]
    shared = {e for e in running if running.count(e) > 1}
    for name, service in services:
        if _zone(name, service) is None:
            lines += _service(name, service, containers, "    ", shared)
    for zone, zone_title in ZONES.items():
        inside = [(n, s) for n, s in services if _zone(n, s) == zone]
        if inside:
            lines.append(f"    {zone} = zone {quote(zone_title)} {{")
            for name, service in inside:
                lines += _service(name, service, containers, "      ", shared)
            lines.append("    }")
    lines += ["  }", "}", "", "views {", f"  deployment view {environment} {{",
              f"    title {quote('Deployment: ' + title.lower())}",
              f"    description {quote('Where each container runs, from the Compose files')}",
              f"    include {environment}.*, {environment}.**"]
    lines += [f"    include {environment}.{zone}.*" for zone in ZONES
              if any(_zone(n, s) == zone for n, s in services)]
    lines += ["  }", "}"]
    return "\n".join(lines) + "\n"


def containers_by_service(model_json: dict) -> dict[str, list[str]]:
    """Compose service → container ids, from the exported model's `metadata.compose`."""
    found: dict[str, list[str]] = {}
    for element in model_json["elements"].values():
        names = (element.get("metadata") or {}).get("compose")
        for name in (n.strip() for n in names.split(",")) if names else []:
            found.setdefault(name, []).append(element["id"])
    return found
