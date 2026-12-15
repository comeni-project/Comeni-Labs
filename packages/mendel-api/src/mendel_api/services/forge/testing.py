"""A proposal's tests as Wiener runs, and deciding green (forge MVP 4; forge plan, slice 2a).

**Green counts only for the assembly it ran against.** Each attempt records the assembly's
digest (`proposals.assembly_digest`); the result reaches the proposal through `Proposal.tested`,
which keeps it only while that is still the current assembly.

Nothing here strands a proposal: a test that cannot be built or submitted fails at once, a Wiener
that stops answering fails after `SILENCE`, and the result of a set is recorded on the proposal
as it is when the set ends.
"""

import logging
from datetime import UTC, datetime, timedelta
from fnmatch import fnmatch
from pathlib import PurePosixPath

import sqlalchemy as sa
from comeni_core import yaml_strict
from comeni_core.declared.tooltest import ToolTest
from comeni_core.diagnostics import coded
from mendel_compiler import pipeline_file
from mendel_forge.model import Problem
from mendel_forge.proposals.draft import Refused
from mendel_forge.runner import FINISHED, RunnerUnavailable
from mendel_forge.testing import build_test_pipeline, module_files, params_for
from mendel_resolver import layers

from mendel_api import db, jobs
from mendel_api.models import ForgeTestRun
from mendel_api.services import bundle, catalogue
from mendel_api.services.forge import proposals, store
from mendel_api.services.wiener_runner import runner
from mendel_api.settings import active_registry, settings

log = logging.getLogger(__name__)

SILENCE = timedelta(hours=1)
"""How long Wiener may stop answering before a run counts as lost to us."""
NO_WIENER = coded("MF0514", "no Wiener is configured to run tests (MENDEL_WIENER_URL)")


async def start(proposal_id: str) -> None:
    """Queue the current assembly's tests. `Refused` when there is nothing assembled or no
    Wiener to run them."""
    _can_test(proposal_id)
    if store.load(proposal_id).assembly is None:
        raise Refused(coded("MF0506", "assemble the proposal first: tests run on an assembly"))
    try:
        queued = await jobs.enqueue("run_forge_tests", proposal_id,
                                    job_id=f"forge-tests:{proposal_id}")
    except Exception:  # noqa: BLE001 — said as a refusal the person can act on
        queued = False
    if not queued:
        raise Refused(coded("MF0506", "the tests could not be queued: try again"))


def start_blocking(proposal_id: str) -> None:
    """`start`, from synchronous code (the forge agent's tool): queued on its own connection."""
    _can_test(proposal_id)
    if store.load(proposal_id).assembly is None:
        raise Refused(coded("MF0506", "assemble the proposal first: tests run on an assembly"))
    try:
        queued = jobs.enqueue_blocking("run_forge_tests", proposal_id,
                                       job_id=f"forge-tests:{proposal_id}")
    except Exception:  # noqa: BLE001 — said as a refusal the agent can act on
        queued = False
    if not queued:
        raise Refused(coded("MF0506", "the tests could not be queued: try again"))


def _contract_ids(proposal_id: str) -> list[str]:
    proposal = store.load(proposal_id)
    return [f"{proposals.SOURCE}/{path}@{_version(path)}"
            for path in proposals.module_paths(proposal)]


def _version(path: str) -> str:
    return catalogue.read_module(proposals.SOURCE, path).row.tool_version


def _tests(proposal_id: str) -> tuple[list[ToolTest], layers.Layers]:
    proposal = store.load(proposal_id)
    stack = layers.load([active_registry(), *proposals._below(proposal),
                         proposals.draft_dir(proposal_id)])
    return [t for cid in _contract_ids(proposal_id) for t in stack.tests.get(cid, [])], stack


def _can_test(proposal_id: str) -> None:
    """`Refused` when a piece's tests need Wiener and none is configured."""
    from mendel_api.services.forge.work import works_of

    if not settings.wiener_url and any(w.needs_wiener for w in works_of(store.load(proposal_id))):
        raise Refused(NO_WIENER)


def submit_all(proposal_id: str) -> None:
    """Every piece tested by its kind's work: a tool's runs on Wiener, a measuring piece's golden
    examples here."""
    from mendel_api.services.forge.work import works_of

    for work in works_of(store.load(proposal_id)):
        work.test(proposal_id)


def submit_tools(proposal_id: str) -> None:
    """Submit every test as a run. One that fails to start is recorded and the rest still go."""
    now = datetime.now(UTC)
    drafted = proposals.assembly_digest(proposals.draft_dir(proposal_id))
    with db.session_scope() as session:
        attempt = (session.scalar(sa.select(sa.func.max(ForgeTestRun.attempt)).where(
            ForgeTestRun.proposal == proposal_id)) or 0) + 1
    try:
        tests, stack = _tests(proposal_id)
    except (ValueError, KeyError) as error:
        _record(proposal_id, attempt, "(all)", drafted, None, repr(error), now)
        conclude(proposal_id)
        return
    if not tests:
        _record(proposal_id, attempt, "(all)", drafted, None,
                "the assembly declares no test: nothing publishes untested", now)
    folder = proposals.draft_dir(proposal_id) / "measurers" / "measures"
    drafted_parsers = {p.parent.name for p in folder.glob("*/measurer.yml")}
    for test in tests:
        run_id, says = None, None
        try:
            run_id = _submit(test, stack, drafted_parsers)
        except (ValueError, KeyError, OSError, RunnerUnavailable) as error:
            log.warning("forge test %s of %s did not start: %s", test.name, proposal_id, error)
            says = str(error)
        _record(proposal_id, attempt, f"{test.contract}:{test.name}", drafted, run_id, says, now)
    conclude(proposal_id)


def _submit(test: ToolTest, stack: layers.Layers, drafted: set[str]) -> str:
    pipeline = build_test_pipeline(test, stack, parsers=drafted)
    archive = bundle.archive(pipeline_file.dump(pipeline), pipeline,
                             module_files(pipeline, stack))
    return runner().submit(archive, f"forge test: {test.contract} {test.name}",
                           params_for(test, pipeline))


def _record(proposal_id: str, attempt: int, name: str, drafted: str, run_id: str | None,
            says: str | None, now: datetime) -> None:
    with db.transaction() as session:
        session.add(ForgeTestRun(
            proposal=proposal_id, attempt=attempt, name=name, digest=drafted, run_id=run_id,
            state="running" if run_id else "failed", says=says, started_at=now, heard_at=now,
            finished_at=None if run_id else now))


def green(test: ToolTest, process: str, files: list[str]) -> list[Problem]:
    """Every expected output published by the tool's own process, by name. A folder output is
    published as the files inside it, so a pattern may also match a folder a file sits in (#472)."""
    prefix = f"{process.lower()}/"
    published = [f.removeprefix(prefix) for f in files if f.startswith(prefix)]
    names = {name for f in published
             for path in (PurePosixPath(f), *PurePosixPath(f).parents) if str(path) != "."
             for name in (str(path), path.name)}
    return [Problem(code="MF0515", says=f"output {e.port}: nothing published matches {e.pattern}")
            for e in test.expect if not any(fnmatch(name, e.pattern) for name in names)]


def parsers_green(measurers: dict[str, str], facts: list[dict]) -> list[Problem]:
    """Each drafted parser (`{measurer id: measurement}`) reported a value for its measurement
    in the run (#487). One that said *undetermined* fails with its reason."""
    problems = []
    for measurer, measurement in sorted(measurers.items()):
        mine = [f for f in facts if f.get("measurement") == measurement]
        if any(f.get("value") is not None and f.get("undetermined") is None for f in mine):
            continue
        reasons = sorted({f["undetermined"] for f in mine if f.get("undetermined")})
        says = (f"undetermined: {'; '.join(reasons)}" if reasons else "reported nothing")
        problems.append(Problem(code="MF0515", says=f"measurer {measurer}: {says}"))
    return problems


def _parsers(proposal_id: str, test: ToolTest) -> dict[str, str]:
    expected = {e.port for e in test.expect}
    found = {}
    folder = proposals.draft_dir(proposal_id) / "measurers" / "measures"
    for path in sorted(folder.glob("*/measurer.yml")):
        declared = yaml_strict.loads(path.read_text())
        if declared.get("uses") == test.contract and declared.get("output") in expected:
            found[declared["id"]] = declared["measures"]
    return found


def _declared(proposal_id: str, name: str) -> tuple[ToolTest, str]:
    """The test as assembled (`<contract>:<test>`), and its tool's process, from the draft."""
    contract_id, test_name = name.rsplit(":", 1)
    tool = proposals.draft_dir(proposal_id) / "tools" / contract_id.split("@", 1)[0]
    data = yaml_strict.loads((tool / "tests" / f"{test_name}.yml").read_text())
    data.pop("declares")
    contract = yaml_strict.loads((tool / "contract.yml").read_text())
    return ToolTest.model_validate(data), contract["nf_process"]


def _verdict(row: ForgeTestRun, phase: str) -> tuple[str, str | None]:
    if phase != "succeeded":
        return "failed", f"the run {phase} in Wiener"
    test, process = _declared(row.proposal, row.name)
    problems = green(test, process, runner().results(row.run_id))
    parsers = _parsers(row.proposal, test)
    if parsers:
        problems += parsers_green(parsers, runner().measured(row.run_id))
    return ("failed", "; ".join(p.says for p in problems)) if problems else ("passed", None)


def poll() -> int:
    """Read every open run; conclude each set that ended. Returns how many runs finished."""
    with db.session_scope() as session:
        open_runs = session.scalars(sa.select(ForgeTestRun).where(
            ForgeTestRun.state == "running")).all()
        session.expunge_all()
    finished, touched, now = 0, set(), datetime.now(UTC)
    for row in open_runs:
        try:
            phase = runner().state(row.run_id)
            state, says = _verdict(row, phase) if phase in FINISHED else (None, None)
        except RunnerUnavailable as error:
            if now - row.heard_at <= SILENCE:
                continue
            state, says = "failed", f"no answer from Wiener for an hour: {error}"
        except (OSError, ValueError, KeyError) as error:  # the draft moved under the run
            state, says = "failed", f"the result could not be read: {error!r}"
        with db.session_scope() as session:
            stored = session.get(ForgeTestRun, row.id)
            stored.heard_at = now
            if state is not None:
                stored.state, stored.says, stored.finished_at = state, says, now
        if state is not None:
            finished += 1
            touched.add(row.proposal)
    for proposal_id in sorted(touched):
        conclude(proposal_id)
    return finished


def latest(proposal_id: str) -> list[ForgeTestRun]:
    with db.session_scope() as session:
        attempt = session.scalar(sa.select(sa.func.max(ForgeTestRun.attempt)).where(
            ForgeTestRun.proposal == proposal_id))
        found = session.scalars(sa.select(ForgeTestRun).where(
            ForgeTestRun.proposal == proposal_id, ForgeTestRun.attempt == attempt)
            .order_by(ForgeTestRun.name)).all()
        session.expunge_all()
    return list(found)


def conclude(proposal_id: str) -> None:
    """End the latest set when none of it still runs: its result reaches the proposal, which
    keeps it only for the assembly it ran on."""
    runs = latest(proposal_id)
    if not runs or any(r.state == "running" for r in runs):
        return
    failed = [r for r in runs if r.state != "passed"]
    says = "; ".join(f"{r.name}: {r.says}" for r in failed) or None
    try:
        store.update(proposal_id,
                     lambda p: p.tested(runs[0].digest, passed=not failed, says=says))
    except Refused as error:  # published or closed meanwhile: the result is about the past
        log.info("tests of %s ended after it moved on: %s", proposal_id, error)
