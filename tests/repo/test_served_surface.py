"""What Mendel serves: every route, the mount, and each worker's jobs, against a recorded list.

**Why a snapshot.** Moving the agent into `mendel-agent` (#660) splits two route files and both
workers' job lists across packages, and composes them again in `mendel_agent`. A route or a job
left out of that composition is not an error anywhere: the app starts, and one button 404s. This
holds the composed surface to the one `main` served before the move.

Regenerate only for a deliberate change: `SERVED_SURFACE_WRITE=1 uv run pytest <this file>`.
"""

import json
import os

from arq.worker import get_kwargs
from starlette.routing import Mount
from support.paths import ROOT

FIXTURE = ROOT / "tests" / "fixtures" / "served-surface.json"


def served_surface(app, worker, ai_worker) -> dict:
    """Routes are read from the OpenAPI document, the served contract: FastAPI 0.165 keeps an
    included router as one nested entry in `app.routes`. Mounts are not in the document."""
    routes = [["MOUNT", r.path, None] for r in app.routes if isinstance(r, Mount)]
    for path, methods in app.openapi()["paths"].items():
        routes += [[method.upper(), path, op.get("operationId")] for method, op in methods.items()]

    def names(settings):
        """Read as arq reads them: `get_kwargs` takes the class's own `__dict__`, so a job list
        inherited from a base class is not there (found on the dev stack, #660)."""
        functions = get_kwargs(settings).get("functions", [])
        return sorted(getattr(f, "name", None) or f.__name__ for f in functions)

    return {"routes": sorted(routes, key=lambda r: (r[1], r[0])),
            "worker": names(worker), "ai_worker": names(ai_worker)}


def _current() -> dict:
    from mendel_agent.ai_worker import AIWorkerSettings
    from mendel_agent.main import create_app
    from mendel_agent.worker import WorkerSettings

    return served_surface(create_app(), WorkerSettings, AIWorkerSettings)


def test_the_served_surface_is_unchanged():
    found = _current()
    if os.environ.get("SERVED_SURFACE_WRITE"):
        FIXTURE.write_text(json.dumps(found, indent=1) + "\n")
    assert found["routes"] and found["worker"] and found["ai_worker"]
    assert found == json.loads(FIXTURE.read_text())
