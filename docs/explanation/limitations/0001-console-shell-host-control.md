---
title: "L-0001: The Console's shell is host-level control"
description: Run → Console opens a shell with the Wiener worker's mounts, including the Docker socket.
---

# L-0001: The Console's shell is host-level control

- **Status:** Accepted, 2026-11-16; kept for 0.0.1 on 2026-12-06.
- **Tracked in:** [#525](https://github.com/comeni-project/Comeni-Labs/issues/525).

## Context

Run → Console shows a run's Nextflow output and opens a real shell in the run's folder, so a
person can look at `work/`, read a log, or rerun a command the way they would at their own
terminal. The operator's choice on 2026-11-16: "we are building this as a tool for now, later if
it goes into a platform we will figure something out". Design:
`docs/superpowers/specs/2026-11-16-run-console-design.md`.

The terminals are served by the `wiener-term` service (`wiener_api.terminal`). It runs in the
development stack and in production alike: the production overlay keeps it from the base
Compose file, and nginx proxies `/api/runs/<id>/terminal/` to it.

## Limitation

The shell runs where Nextflow runs, with the Wiener worker's mounts, **including the host's
Docker socket**. Anyone holding the Wiener token can therefore start containers on the host,
which is control of the host.

## Consequences

- Install Comeni only where everyone who can reach it is trusted with the host it runs on: one
  laboratory's own machine, not a shared or public server.
- What keeps it no worse than this:
  - every terminal route and the shell's WebSocket require the Wiener token, as every Wiener
    route does, and production refuses to start without one;
  - the data roots are mounted read-only;
  - the Console's assistant runs only read-only commands from an allowlist (`READ_ONLY`) and
    suggests anything else for the person to run.
- `tests/repo/test_compose.py::test_production_runs_every_service_nginx_proxies_to` keeps the
  production stack running `wiener-term`, behind the token.

## Revisit when

Comeni is hosted, shared between laboratories, or reachable by anyone not trusted with the host.
Known options, each with what it costs:

- **No shell**: the Console keeps Nextflow's output and the run's own actions. Loses the shell.
- **A shell in a per-run container without the Docker socket**: the shell sees the run's folder
  and the data, and cannot start containers. Loses rerunning a step by hand with Docker.
- **Per-user sandboxing**: each person's shell is confined to what they may touch. The most work.
