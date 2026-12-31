"""Two workers claiming at once, on real Postgres (the run queue in Postgres, spec 2026-12-31).

SQLite has no row locks, so this runs only when `WIENER_TEST_DATABASE_URL` names a migrated,
throwaway Wiener database, as `test_seq_race.py` does, and skips otherwise.
"""

import secrets
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
import wiener_rows
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from wiener_api import repository
from wiener_api.models import Run
from wiener_postgres import URL, reachable

pytestmark = pytest.mark.skipif(not reachable(), reason="needs WIENER_TEST_DATABASE_URL (Postgres)")


@pytest.fixture
def two_queued():
    """Two queued runs in a lab of their own, so nothing else in the database is claimed."""
    engine = create_engine(URL)
    maker = sessionmaker(bind=engine, expire_on_commit=False)
    lab = "race-" + secrets.token_hex(4)
    ids = [secrets.token_hex(16), secrets.token_hex(16)]
    with maker() as session:
        artifact_id = wiener_rows.an_artifact(session, lab)
        wiener_rows.a_place(session, lab_id=lab)
        for i, run_id in enumerate(ids):
            session.add(Run(id=run_id, lab_id=lab, artifact_id=artifact_id, submitted_by="test",
                            submitted_at=datetime.now(UTC) - timedelta(minutes=5 - i),
                            phase="queued", executor="local", ingest_secret=secrets.token_hex(16)))
        session.commit()
    yield maker, lab, ids
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM run WHERE lab_id = :l"), {"l": lab})
        connection.execute(text("DELETE FROM run_artifact WHERE lab_id = :l"), {"l": lab})
        connection.execute(text("DELETE FROM runner WHERE lab_id = :l"), {"l": lab})
    engine.dispose()


def test_two_workers_claiming_at_once_take_two_runs_and_neither_waits(two_queued):
    """The first claimer holds the oldest run's row; the second, a moment later, passes over it
    (`SKIP LOCKED`) and takes the other at once, instead of waiting or taking the same one."""
    maker, lab, ids = two_queued
    got: dict[str, tuple[str | None, float]] = {}

    def claim(who: str, hold: float):
        with maker() as session:
            started = time.monotonic()
            row = repository.next_claimable(session, lab, set())
            got[who] = (row.id if row else None, time.monotonic() - started)
            time.sleep(hold)
            session.commit()

    first = threading.Thread(target=claim, args=("first", 0.6))
    second = threading.Thread(target=claim, args=("second", 0))
    first.start()
    time.sleep(0.15)
    second.start()
    first.join()
    second.join()
    assert got["first"][0] == ids[0], "the oldest run is claimed first"
    assert got["second"][0] == ids[1], "the second claimer took the other run"
    assert got["second"][1] < 0.4, "the second claimer waited on a locked row"
