"""Which updates to open, and which open ones to move forward (forge plan, slice 1): pure, so the
same inputs always give the same list."""

from datetime import UTC, datetime, timedelta

from mendel_forge.proposals.policy import (
    Open,
    OpenProposal,
    Rebase,
    Settings,
    Upstream,
    decide,
    tool_of,
)
from mendel_forge.proposals.proposal import ModuleChange, State
from mendel_forge.state import Held

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)
OLD = NOW - timedelta(days=10)
A, B = "a" * 40, "b" * 40


def _held(path: str, sha: str = A) -> Held:
    return Held(module_id=f"nf-core/{path}", contract_id=f"nf-core/{path}@1",
                version="1", upstream_path=path, sha=sha, tool=tool_of(path))


def _up(path: str, commit: str = B, at: datetime = OLD) -> Upstream:
    return Upstream(path=path, commit=commit, at=at)


def test_tool_of_is_the_first_segment():
    assert tool_of("samtools/sort") == "samtools" and tool_of("fastp") == "fastp"


def test_the_same_commit_means_nothing():
    assert decide([_held("fastp")], [_up("fastp", A)], Settings(), [], NOW) == []


def test_two_modules_of_one_tool_make_one_proposal():
    found = decide([_held("samtools/sort"), _held("samtools/index")],
                   [_up("samtools/sort"), _up("samtools/index")], Settings(), [], NOW)
    assert len(found) == 1 and isinstance(found[0], Open)
    assert found[0].tool == "samtools"
    assert [c.module for c in found[0].change.changes] == ["samtools/index", "samtools/sort"]
    assert found[0].change.changes[0] == ModuleChange(module="samtools/index", held=A, upstream=B)


def test_a_change_younger_than_the_cooldown_waits():
    young = NOW - timedelta(days=2)
    assert decide([_held("fastp")], [_up("fastp", at=young)], Settings(), [], NOW) == []
    assert decide([_held("fastp")], [_up("fastp", at=young)],
                  Settings(cooldown=timedelta(days=1)), [], NOW) != []


def test_a_tool_waits_for_its_newest_change_to_settle():
    found = decide([_held("samtools/sort"), _held("samtools/index")],
                   [_up("samtools/sort"), _up("samtools/index", at=NOW - timedelta(hours=1))],
                   Settings(), [], NOW)
    assert found == []


def test_ignored_and_pinned_tools_are_skipped():
    held, up = [_held("fastp"), _held("star/align")], [_up("fastp"), _up("star/align")]
    assert decide(held, up, Settings(ignored=frozenset({"fastp"}),
                                     pinned=frozenset({"star"})), [], NOW) == []


def test_the_limit_counts_open_proposals_and_keeps_the_oldest():
    held = [_held("fastp"), _held("star/align"), _held("bwa/mem")]
    up = [_up("fastp", at=OLD), _up("star/align", at=OLD - timedelta(days=5)),
          _up("bwa/mem", at=OLD - timedelta(days=1))]
    busy = [OpenProposal(id="p9", tool="multiqc", state=State.REVIEWING,
                         changes=(ModuleChange(module="multiqc", held=A, upstream=B),))]
    found = decide(held, up, Settings(limit=2), busy, NOW)
    assert [f.tool for f in found] == ["star"]


def test_an_open_proposal_behind_upstream_is_rebased_and_one_up_to_date_is_left():
    behind = OpenProposal(id="p1", tool="fastp", state=State.IN_REVIEW, changes=(
        ModuleChange(module="fastp", held=A, upstream="c" * 40),))
    found = decide([_held("fastp")], [_up("fastp")], Settings(), [behind], NOW)
    assert found == [Rebase(proposal_id="p1", change=found[0].change)]
    assert found[0].change.changes[0].upstream == B
    current = behind.model_copy(update={"changes": (
        ModuleChange(module="fastp", held=A, upstream=B),)})
    assert decide([_held("fastp")], [_up("fastp")], Settings(), [current], NOW) == []


def test_merged_and_closed_proposals_do_not_count_or_block():
    gone = OpenProposal(id="p1", tool="fastp", state=State.CLOSED, changes=())
    found = decide([_held("fastp")], [_up("fastp")], Settings(limit=1), [gone], NOW)
    assert [f.tool for f in found] == ["fastp"]


def test_the_same_inputs_give_the_same_list():
    held = [_held(p) for p in ("fastp", "star/align", "bwa/mem")]
    up = [_up(p) for p in ("bwa/mem", "fastp", "star/align")]
    first = decide(held, up, Settings(limit=9), [], NOW)
    assert first == decide(list(reversed(held)), list(reversed(up)), Settings(limit=9), [], NOW)
    assert [f.tool for f in first] == ["bwa", "fastp", "star"]


def test_an_open_import_or_redraft_blocks_an_update_and_is_never_rebased():
    """Found on the walk (2026-12-11): an open import of fastqc carries no changes, and the policy
    rebased it into an update, replacing its reason. Only an update moves forward; any other open
    proposal for the tool just keeps a second one from opening."""
    importing = OpenProposal(id="p1", tool="fastp", state=State.REVIEWING, changes=())
    assert decide([_held("fastp")], [_up("fastp")], Settings(), [importing], NOW) == []


def test_open_imports_do_not_use_up_the_limit():
    """Final review, issue 6: the migrated open proposals (imports, re-drafts) counted against the
    limit, so no update could open. Only updates count; any open proposal still keeps its own tool
    from a second one."""
    imports = [OpenProposal(id=f"i{n}", tool=tool, state=State.REVIEWING, changes=())
               for n, tool in enumerate(("agat", "fastqc", "star"))]
    found = decide([_held("fastp"), _held("star/align")], [_up("fastp"), _up("star/align")],
                   Settings(limit=1), imports, NOW)
    assert [f.tool for f in found] == ["fastp"]
