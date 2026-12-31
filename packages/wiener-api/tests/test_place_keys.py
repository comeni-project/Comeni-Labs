"""A run's place, held by the database, on real Postgres (keys and one source, decision 2).

Runs only when `WIENER_TEST_DATABASE_URL` names a migrated, throwaway Wiener database, as
`test_seq_race.py` does, and skips otherwise. Each test works in a lab of its own.
"""

import secrets
import threading
import time
from datetime import UTC, datetime

import pytest
import wiener_rows
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from wiener_api import repository
from wiener_api.models import Run
from wiener_postgres import URL, reachable

pytestmark = pytest.mark.skipif(not reachable(), reason="needs WIENER_TEST_DATABASE_URL (Postgres)")


@pytest.fixture
def lab():
    engine = create_engine(URL)
    maker = sessionmaker(bind=engine, expire_on_commit=False)
    name = "keys-" + secrets.token_hex(4)
    yield maker, name
    with engine.begin() as connection:
        for table in ("runner_check", "run", "run_artifact", "runner"):
            connection.execute(text(f"DELETE FROM {table} WHERE lab_id = :l"), {"l": name})
    engine.dispose()


def _run(session, lab_id: str, place: str) -> Run:
    artifact = wiener_rows.an_artifact(session, lab_id)
    return Run(id=secrets.token_hex(16), lab_id=lab_id, artifact_id=artifact, submitted_by="test",
               submitted_at=datetime.now(UTC), phase="queued", executor="ssh", runner=place,
               ingest_secret=secrets.token_hex(16))


def test_a_run_cannot_name_a_place_that_does_not_exist(lab):
    maker, name = lab
    with maker() as session, pytest.raises(IntegrityError, match="fk_run_runner"):
        session.add(_run(session, name, "nowhere"))
        session.commit()


def test_a_removal_racing_a_submit_waits_for_it_then_refuses(lab):
    """The submit holds its place (`FOR SHARE`) while it writes the run; the removal's lock
    (`FOR UPDATE`) waits for it, then finds the run waiting and changes nothing."""
    maker, name = lab
    with maker() as session:
        wiener_rows.a_place(session, "hpc", name)
        session.commit()
    blocked: list[str] = []

    def submit():
        with maker() as session:
            repository.runner(session, name, "hpc", lock="share")
            time.sleep(0.5)
            session.add(_run(session, name, "hpc"))
            session.commit()

    def remove():
        with maker() as session:
            blocked.extend(repository.put_places(session, name, [], "test"))
            session.commit()

    first = threading.Thread(target=submit)
    second = threading.Thread(target=remove)
    first.start()
    time.sleep(0.15)
    second.start()
    first.join()
    second.join()
    assert blocked == ["hpc has 1 run"]
    with maker() as session:
        assert repository.runner(session, name, "hpc").removed_at is None


def test_a_check_names_a_place_that_exists(lab):
    """Keys and one source: a place's check is held to its place, now that sources' checks have
    their own table."""
    from wiener_api.models import RunnerCheck

    maker, name = lab
    with maker() as session, pytest.raises(IntegrityError, match="fk_runner_check_runner"):
        session.add(RunnerCheck(lab_id=name, name="nowhere", checked_at=datetime.now(UTC),
                                problems=[]))
        session.commit()
