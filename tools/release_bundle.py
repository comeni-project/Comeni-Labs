"""Write a release's install bundle: a Compose file that only pulls, the settings template, and
the `comeni` script that installs, starts and stops it, generated from the development and
production Compose files.

    python3 tools/release_bundle.py --version 0.0.8 --out dist/

writes `dist/comeni-0.0.8/` and `dist/comeni-0.0.8.tar.gz`. The bundle is generated, never kept by
hand, so it cannot drift from `docker-compose.yml` and `ops/compose/prod.yml`:

- each service built from source runs a published image instead, pinned by `COMENI_VERSION`;
- container names are left to Compose, so a bundle never collides with another stack;
- the folders a checkout keeps under `.run/` and `workspace/` live under one absolute folder,
  `COMENI_HOME`, which is also where the paths that must be identical inside and outside the
  containers go (Wiener's run folders, the data and reference roots);
- the checkout's registry mount is dropped: a release uses the registry its image carries, which
  is current with every release (a named volume was filled once and went stale);
- the `ops/` files those services mount are copied into the bundle;
- services that only make sense beside a checkout are left out, each with its reason.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from dev_services import STATE_PATHS  # noqa: E402

PYTHON_IMAGE = "ghcr.io/comeni-project/comeni"
FORGE_IMAGE = "ghcr.io/comeni-project/comeni-forge"
"""The same image with git, for the forge: `comeni start --maintainer` sets COMENI_SERVER_IMAGE."""
WEB_IMAGE = "ghcr.io/comeni-project/comeni-web"
WEB_DOCKERFILE = "frontend/Dockerfile"

DEV_ONLY = {
    "wiki": "serves the checkout's docs/ folder, which a release does not carry",
}
"""Services left out of the bundle, and why."""

HOST_GATEWAY = "host.docker.internal:host-gateway"

REGISTRY_TARGET = "/app/registry"
"""Where the image carries its registry, the fallback when no signed registry release has been
fetched yet (production follows releases into `registries`). The checkout mounts its submodule
there; a release does not, so each release's own registry is used."""

COMPOSE_FILES = ("docker-compose.yml", "ops/compose/prod.yml")

LOGGING = {"driver": "json-file", "options": {"max-size": "10m", "max-file": "3"}}
"""Docker keeps container logs forever by default; a lab's disk would fill with them."""

RELEASE_DEFAULTS = {
    "WEB_BIND_ADDRESS": "127.0.0.1",
}
RELEASE_ENVIRONMENT = {
    "WIENER_PROXY_AUTHORIZATION": "${WIENER_PROXY_AUTHORIZATION:-}",
}
"""Values the production file fixes that a release install sets for itself. The web proxy adds
Wiener's token only while the port is this machine's own (`comeni` writes it on each start and
clears it with --share), so a person never copies a token from a file."""
"""Where a release install differs from the production Compose file. Comeni has no accounts and
its runs control the host's Docker, so the web port listens on this machine only unless the
person opens it (`comeni start --share`)."""


class BundleError(ValueError):
    """The Compose files mount something a bundle cannot carry."""


def production_config(root: Path = ROOT) -> dict:
    """The production configuration as Compose sees it, with variables and relative paths kept."""
    args = ["docker", "compose"]
    for name in COMPOSE_FILES:
        args += ["-f", str(root / name)]
    args += ["config", "--no-interpolate", "--no-path-resolution", "--format", "json"]
    done = subprocess.run(args, cwd=root, capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def _home(text: str) -> str:
    """A checkout's state paths, moved under `COMENI_HOME`."""
    text = text.replace("${PWD}/.run/", "${COMENI_HOME}/").replace("${PWD}/.run", "${COMENI_HOME}")
    return text


def _home_source(source: str) -> str | None:
    for prefix, under in (("./.run/", ""), (".run/", ""), ("./workspace", "workspace"),
                          ("workspace", "workspace")):
        if source == prefix.rstrip("/") or source.startswith(prefix):
            rest = source[len(prefix):].lstrip("/")
            return "${COMENI_HOME}/" + "/".join(p for p in (under, rest) if p)
    return None


def _release_environment(service: dict) -> None:
    environment = service.get("environment")
    if isinstance(environment, dict):
        for key, value in RELEASE_ENVIRONMENT.items():
            if key in environment:
                environment[key] = value
    elif isinstance(environment, list):
        service["environment"] = [
            f"{key}={RELEASE_ENVIRONMENT[key]}" if key in RELEASE_ENVIRONMENT else item
            for item in environment for key in [item.split("=", 1)[0]]
        ]


def bundle_services(config: dict) -> tuple[dict, set[str]]:
    """The bundle's services and the `ops/` files they mount."""
    services, ops = {}, set()
    for name, service in sorted(config["services"].items()):
        if name in DEV_ONLY:
            continue
        service = json.loads(_home(json.dumps(service)))
        service.pop("container_name", None)
        build = service.pop("build", None)
        if build is not None:
            web = build.get("dockerfile") == WEB_DOCKERFILE
            server = f"${{COMENI_SERVER_IMAGE:-{PYTHON_IMAGE}}}"
            service["image"] = f"{WEB_IMAGE if web else server}:${{COMENI_VERSION}}"
        if "volumes" in service:
            service["volumes"] = [v for v in service["volumes"]
                                  if v.get("target") != REGISTRY_TARGET]
        for volume in service.get("volumes", []):
            source = volume.get("source", "")
            if source.startswith(("${COMENI_", "${DOCKER_SOCKET")):
                # A path built from a variable reads to Compose as a volume name; it is a path
                # on the host (a folder at the same path inside, or the Docker socket).
                volume["type"] = "bind"
                volume.pop("volume", None)
                continue
            if volume.get("type") != "bind":
                continue
            moved = _home_source(source)
            if moved is not None:
                volume["source"] = moved
            elif source.startswith(("./ops/", "ops/")):
                ops.add(source.removeprefix("./"))
                volume["source"] = "./" + source.removeprefix("./")
            elif source.startswith(("${COMENI_", "${DOCKER_SOCKET")):
                pass
            else:
                raise BundleError(f"{name} mounts {source}, which a release bundle cannot carry")
        service.setdefault("logging", LOGGING)
        _release_environment(service)
        if "COMENI_AI_BASE_URL" in json.dumps(service.get("environment", {})):
            # A model server on this machine (Ollama, LM Studio) is host.docker.internal, which
            # Linux containers resolve only when mapped; Docker Desktop maps it itself.
            service.setdefault("extra_hosts", [HOST_GATEWAY])
        services[name] = service
    return services, ops


def _variables(services: dict) -> dict[str, str]:
    """Every variable the bundle reads, with its default ('' when required or empty)."""
    found: dict[str, str] = {}
    for match in re.finditer(r"\$\{([A-Z0-9_]+)(?::?([-?+])([^}]*))?\}", json.dumps(services)):
        name, kind, value = match.group(1), match.group(2), match.group(3) or ""
        default = value if kind == "-" and "${" not in value else ""
        found.setdefault(name, default)
    return dict(sorted(found.items()))


def required(services: dict) -> list[str]:
    """The variables production refuses to start without (`${VAR:?...}`): the passwords and
    tokens `comeni start` generates. Derived, so a new one cannot be missed."""
    return sorted(set(re.findall(r"\$\{([A-Z0-9_]+):\?", json.dumps(services))))

ASKED = {
    "COMENI_HOME": "the folder that holds every file Comeni writes (filled by ./comeni start)",
    "DOCKER_UID": "the user the services run as (filled with yours)",
    "DOCKER_GID": "that user's group (filled)",
    "DOCKER_GID_SOCK": "the group that owns /var/run/docker.sock (filled)",
}
SUPPLIED = {"COMENI_VERSION"}
"""Set by the `comeni` script from the bundle it belongs to, never kept in the settings: a newer
bundle runs its own images with the same settings."""


def settings_example(services: dict) -> str:
    lines = ["# Comeni's settings. ./comeni start copies this into the install's folder once",
             "# (settings.env) and fills in what it can; nothing here needs editing.", ""]
    secrets = set(required(services))
    for name, default in _variables(services).items():
        if name in SUPPLIED:
            continue
        if name in ASKED:
            lines.append(f"# {ASKED[name]}")
        if name in secrets:
            lines.append("# required: ./comeni start generates it")
            default = ""
        default = RELEASE_DEFAULTS.get(name, default)
        lines.append(f"{name}={default}")
    return "\n".join(lines) + "\n"


def comeni_script(services: dict, version: str) -> str:
    template = (ROOT / "ops/release/comeni.in").read_text()
    folders = sorted({_home_source(p).removeprefix("${COMENI_HOME}/") for p in STATE_PATHS})
    secrets = required(services)
    return (template.replace("@FOLDERS@", " ".join(folders))
            .replace("@SECRETS@", " ".join(secrets)).replace("@VERSION@", version))


def _unnamed(specs: dict | None, project: str) -> dict:
    """Volumes or networks without the names `docker compose config` derived from the checkout's
    project (`comeni-labs_comeni-pg`): left in, every install would share the checkout's database
    volume and network. A name the Compose files set on purpose (external) is kept."""
    out = {}
    for key, spec in (specs or {}).items():
        spec = dict(spec or {})
        if not spec.get("external") and spec.get("name") == f"{project}_{key}":
            spec.pop("name")
        if not spec.get("external") and "name" in spec:
            raise BundleError(f"{key} has the fixed name {spec['name']}: installs would share it")
        out[key] = spec
    return out


def write(version: str, out: Path, config: dict | None = None) -> Path:
    config = config if config is not None else production_config()
    services, ops = bundle_services(config)
    target = out / f"comeni-{version}"
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    project = config.get("name", "")
    compose = {"name": "comeni", "services": services,
               "volumes": _unnamed(config.get("volumes"), project)}
    networks = _unnamed(config.get("networks"), project)
    if any(networks.values()):
        compose["networks"] = networks
    header = (f"# Comeni {version}: generated by tools/release_bundle.py from docker-compose.yml\n"
              "# and ops/compose/prod.yml. Do not edit; change those and regenerate.\n")
    (target / "compose.yml").write_text(header + yaml.safe_dump(compose, sort_keys=False))
    (target / "settings.example").write_text(settings_example(services))
    script = target / "comeni"
    script.write_text(comeni_script(services, version))
    script.chmod(0o755)
    (target / "README.md").write_text(
        (ROOT / "ops/release/README.md.in").read_text().replace("@VERSION@", version))
    for path in sorted(ops):
        (target / path).parent.mkdir(parents=True, exist_ok=True)
        if (ROOT / path).is_dir():
            shutil.copytree(ROOT / path, target / path)
        else:
            shutil.copy2(ROOT / path, target / path)
    installer = out / "install.sh"
    template = (ROOT / "ops/release/install.sh.in").read_text()
    installer.write_text(template.replace("@VERSION@", version))
    installer.chmod(0o755)
    archive = out / f"comeni-{version}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(target, arcname=target.name)
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    print(write(args.version, args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
