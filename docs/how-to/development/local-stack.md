# Local development stack

<!--
Serves: all four steps.
-->

This page is for people running or developing the alpha stack locally. If you only want to use
the product, start with [Install and open the app](../install.md).

## Bring it up

```bash
make dev
```

Install Docker with Compose 2.24.4 or newer, Python 3, Node.js and npm first.
Make reads `.env` through the Compose CLI, preserving dotenv quotes and interpolation;
exported environment values take precedence. This parsing needs the CLI but no running daemon.
Direct Python commands still need their configuration exported.

Startup creates `.env` from the example if absent, prepares writable runtime directories,
clones the registry into `.run/registry` and waits for Vite to become ready. Failures point to
`.run/vite.log`. Set `VITE_HOST_PORT`, `API_HOST_PORT` and `WEB_HOST_PORT` in `.env` when
running another checkout; Vite follows those backend ports and requires its own port to be free.

`make dev-refresh` fast-forwards a clean registry clone only when its history permits it.
Dirty, ahead or divergent clones retain their local changes and commits. Review and reconcile
such work in `.run/registry` explicitly before expecting upstream changes to appear.

When it finishes, use:

| Address | Use |
|---|---|
| `http://localhost:5173/` | app with Vite hot reload |
| `http://localhost/` | nginx serving the built frontend |
| `http://localhost:8000/docs` | Mendel API docs |
| `http://localhost:5173/runs` | runs board |
| `http://localhost:8010/` | this wiki, with live reload |

Use `:5173` while developing the frontend.

## Useful commands

```bash
make dev-logs
make migrate
make wiener-migrate
make dev-down
```

## Forget mode

`COMENI_MEMORY=forget` in `.env` makes `make dev`, `make prod` and their `-down` targets add
`docker-compose.forget.yml` last. PostgreSQL, Redis and ClickHouse keep their data in `tmpfs`.
Mendel's drafts, forge and workspace, and Wiener's run directory, move to `.run/forget/`, which
Make empties before start and after stop. Named volumes are not referenced, so kept data
survives a switch. Wiener's run directory stays a host path, at the same absolute path inside
and outside the container, because the host Docker daemon mounts task folders by that path.
Plain `docker compose` does not read the setting: pass `-f docker-compose.yml -f
docker-compose.forget.yml` yourself. [Install and open the app](../install.md) describes this
for users.

## Safety

The local development worker uses the Docker socket so it can launch Nextflow, which launches
containers. Treat that as root-equivalent access to your machine. Do not expose the development
stack to a network you do not control. Published development ports bind to `127.0.0.1`.
`make prepare` records the host socket's group as `DOCKER_GID_SOCK` in `.env` so the worker
and terminal can connect to Docker. Existing explicit values are preserved. If moving `.env`
to another machine, remove that value and run `make prepare` to detect its socket group.
An empty `WIENER_API_TOKEN` disables local run-management authentication. A set one is presented
by the web proxy on your behalf, so the browser never asks for it.

## Production overlay

```bash
make prod
make prod-down
```

`docker-compose.prod.yml` overlays the development compose file. Set a nonempty
`WIENER_API_TOKEN` before startup. The proxy does not present it here, because the web port is
public: a person enters it in the browser. Only the web port is published; application source comes
from the image while registry, drafts and workspace remain writable. See the
[operations guide](https://github.com/comeni-project/Comeni-Labs/blob/main/ops/README.md#application-deployment) for binding and image requirements.

Anyone holding that token can open Run → Console's shell, which has the host's Docker socket:
install the production stack only where everyone who can reach it is trusted with the host
([L-0001](../../explanation/limitations/0001-console-shell-host-control.md)).

See [Development services](../../reference/development-services.md) for service ownership
and [Configure a model](configure-model.md) for local or hosted model setup and troubleshooting.
