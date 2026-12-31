"""Demo runs, replayed through Wiener's own fold: `python -m wiener_api.demo`, JSON on stdin.

`make demo-seed --fake-runs` used to write the run, its events and its tasks into the database in
SQL, setting phases and task statuses by hand, so a demo run's stored state disagreed with its
events (audit 4, X14). Here each run is recorded as submitted, then each event is appended through
`projection.append`, exactly as a real run's are, so its state is what the fold makes of them.
Replaying again changes nothing: an event already recorded is skipped.

Wiener has no public "fake run" route on purpose; this runs only inside its own container.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from wiener_core.events import RunEvent

from wiener_api import db, repository
from wiener_api.models import Run
from wiener_api.services import projection
from wiener_api.settings import settings


class DemoRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    artifact_id: str
    name: str
    submitted_at_ms: int
    runner: str = "local"
    events: list[RunEvent]


class DemoRuns(BaseModel):
    model_config = ConfigDict(extra="forbid")

    runs: list[DemoRun]


def replay(session: Session, lab_id: str, runs: DemoRuns) -> list[str]:
    """Each run recorded as submitted when it is new, then its events appended in order."""
    for demo in runs.runs:
        row = repository.run(session, lab_id, demo.run_id)
        if row is None:
            # A demo run names a place that exists, as any run does: this computer is made if it
            # is not there; another place must be set up first (keys and one source).
            if demo.runner == repository.HERE:
                repository.here(session, lab_id, "demo")
            elif repository.runner(session, lab_id, demo.runner) is None:
                raise ValueError(f"no place called {demo.runner!r}; set it up before its demo runs")
            repository.add(session, lab_id, Run(
                id=demo.run_id, artifact_id=demo.artifact_id, submitted_by="demo",
                submitted_at=datetime.fromtimestamp(demo.submitted_at_ms / 1000, UTC),
                phase="queued", executor="local", runner=demo.runner,
                ingest_secret=f"{demo.run_id}demo", nextflow_run_name=demo.name))
            session.flush()
            row = repository.run(session, lab_id, demo.run_id)
        for event in sorted(demo.events, key=lambda e: e.seq):
            if event.seq > row.last_seq:
                projection.append(session, lab_id, demo.run_id, event)
    return [demo.run_id for demo in runs.runs]


def main() -> int:
    runs = DemoRuns.model_validate(json.load(sys.stdin))
    with db.session_scope() as session:
        print(json.dumps(replay(session, settings.lab_id, runs)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
