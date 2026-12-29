# Condition B abstains: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `mendel build <starter> --abstain` stops before emitting when a choice nobody could settle is left, and says which; a starter with measured facts builds.

**Architecture:** A second no-model resolver behind the existing `AmbiguityResolver` port records its fallback as `abstain`, and the IR gains one question, "which choices are open?", that the CLI asks after resolving. Under `--abstain` the build writes `pipeline.yml` (the record graders read) but no Nextflow, and exits with its own status.

**Tech Stack:** Python 3.12, Pydantic v2, pytest; packages `mendel-resolver`, `comeni-core`, `mendel-compiler`.

**Spec:** `docs/superpowers/specs/2026-12-29-case-study-readiness-design.md`, sections 1 and 2.

## Global Constraints

- A single-candidate tier-4 decision blocks only when it is an unknown fact a tool reads (`FactDecision`); a single candidate that leaves the setting to the tool does not block (spec § 1, decided).
- Without `--abstain`, `mendel build` behaves exactly as today: `tests/artifact/test_starter.py::test_a_starter_builds_the_example_byte_for_byte` stays green.
- Diagnostics are declared in `packages/comeni-core/src/comeni_core/diagnostics.yml` and raised through `coded()`; the new code is the next free `MD06xx` (today's highest is `MD0613`).
- `--abstain` belongs to `build` alone; on any other verb it is a parser error, as `--check` and `--dry-run` are (`mendel_compiler/cli/__init__.py`).
- No live model calls in tests.

## Review Focus

1. A starter where the alignment rule cannot apply (`read_length` unknown): the build must stop, not emit STAR or HISAT2 by registry order.
2. The example starter (`examples/rnaseq.yml`) under `--abstain`: its only flagged decision, `star_align.seq_platform`, has one candidate that leaves the setting to the tool, so it must **emit**.
3. A human-answered tier-4 decision replayed through `upgrade` is not open (`IR.needs_review` already excludes answered keys; `open_choices` must too).
4. `--abstain` on `emit`, `upgrade` or `publish`: refused by the parser, not silently ignored.
5. A starter carrying `source: measured` entries with inspector `pieces`: builds, and the decisions that read those facts cite them as measured.

## Ruling carried from the spec

The spec says an abstaining build records an open decision as `chosen: null`. That cannot hold for a tool choice: the graph past it is built from the chosen contract. So the resolver still supplies a value so resolution can finish, records it as `by: abstain` with a reason that says it was left open, and the build refuses to emit. Graders read the status from the record, where a tier-4 decision settled by nobody is not resolved (the protocol's status table, row 4). Cost if wrong: decisions downstream of an open tool choice are recorded against an arbitrary branch; the protocol already grades only the decision its scenario names.

---

### Task 1: The abstaining resolver

**Files:**
- Modify: `packages/mendel-resolver/src/mendel_resolver/ports.py`
- Modify: `packages/mendel-resolver/src/mendel_resolver/__init__.py` (export)
- Test: `packages/mendel-resolver/tests/test_abstaining_resolver.py`

**Interfaces:**
- Produces: `AbstainingResolver().resolve(ambiguity: Ambiguity) -> Resolution` with `by="abstain"`, `confidence=0.0`, `value=ambiguity.candidates[0]`; raises `NoCandidatesError` on no candidates. `ABSTAIN: ResolverId = "abstain"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_it_records_the_choice_as_left_open():
    resolution = AbstainingResolver().resolve(ambiguity(candidates=["a", "b"]))
    assert resolution.by == "abstain"
    assert resolution.confidence == 0.0
    assert "left open" in resolution.why

def test_it_refuses_an_ambiguity_with_no_candidates():
    with pytest.raises(NoCandidatesError):
        AbstainingResolver().resolve(ambiguity(candidates=[]))
```

(`ambiguity(...)` builds an `Ambiguity` the way `packages/mendel-resolver/tests` already does; reuse its helper if one exists.)

- [ ] **Step 2: Run, expect FAIL** — `uv run pytest packages/mendel-resolver/tests/test_abstaining_resolver.py -q` → ImportError.
- [ ] **Step 3: Implement** beside `FlagOnlyResolver`. Reason text: `f"nothing decided {subject!r}; left open by an abstaining build — the value is a placeholder, not a choice"`. If `ResolverId` is a closed vocabulary, add `abstain` to it.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat(resolver): a resolver that leaves choices open`.

### Task 2: Which choices are open

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/plan/ir.py`
- Test: `tests/artifact/test_abstain.py` (built from starters, so it exercises the real decision records)

**Interfaces:**
- Consumes: Task 1's `AbstainingResolver`.
- Produces: `IR.open_choices() -> list[str]`: the keys from `needs_review()` whose decision is a `FactDecision`, or has two or more candidates; sorted.

- [ ] **Step 1: Write the failing tests**, building through `orchestrate.build` with `resolver=AbstainingResolver()`:

```python
def test_an_unknown_read_length_leaves_the_aligner_open(tmp_path):
    ir = built(starter_without("read_length"))
    assert any(key.startswith("star_align") or "align" in key for key in ir.open_choices())

def test_a_setting_left_to_the_tool_is_not_open():
    ir = built(EXAMPLE_STARTER)
    assert "star_align.seq_platform" in ir.needs_review()
    assert "star_align.seq_platform" not in ir.open_choices()
```

`starter_without(name)` copies `examples/rnaseq.yml` into `tmp_path` without that measurement. Confirm the first test's exact key by printing `ir.needs_review()` once at Step 2 and pin it in the assertion.

- [ ] **Step 2: Run, expect FAIL** (`AttributeError: open_choices`).
- [ ] **Step 3: Implement** `open_choices` on `IR`, next to `needs_review`, reading the decision records it already holds.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat(core): the IR says which choices are open`.

### Task 3: `mendel build --abstain`

**Files:**
- Modify: `packages/mendel-compiler/src/mendel_compiler/cli/parse.py` (flag), `cli/__init__.py` (refuse on other verbs), `cli/resolve_verbs.py` (resolver choice, the stop)
- Modify: `packages/comeni-core/src/comeni_core/diagnostics.yml` (new `MD06xx`), then `uv run python tools/generate_diagnostics_doc.py`
- Test: `tests/artifact/test_abstain.py`

**Interfaces:**
- Consumes: `AbstainingResolver`, `IR.open_choices()`.
- Produces: exit status `3` when choices are open; `pipeline.yml` written, no `main.nf`; stderr lines `  OPEN  <key>` and the coded diagnostic.

- [ ] **Step 1: Write the failing tests**

```python
def test_an_abstaining_build_stops_before_emitting(tmp_path, capsys):
    out = tmp_path / "out"
    assert main(["build", str(starter_without("read_length")), "--abstain", "--out", str(out), "--root", str(ROOT)]) == 3
    assert (out / "pipeline.yml").exists()
    assert not (out / "main.nf").exists()
    assert "OPEN" in capsys.readouterr().err

def test_the_example_still_emits_under_abstain(tmp_path):
    out = tmp_path / "out"
    assert main(["build", str(EXAMPLE_STARTER), "--abstain", "--out", str(out), "--root", str(ROOT)]) == 0
    assert (out / "main.nf").exists()

@pytest.mark.parametrize("verb", ["emit", "upgrade", "publish"])
def test_abstain_belongs_to_build(verb):
    with pytest.raises(SystemExit):
        main([verb, "x.yml", "--abstain"])
```

- [ ] **Step 2: Run, expect FAIL** (unknown argument).
- [ ] **Step 3: Implement.** In the starter branch of `resolve_verbs`, `resolver = AbstainingResolver()` when `args.abstain`. After `pipeline_file.write(...)` and before `emitted(...)`, if `args.abstain` and `ir.open_choices()`: print each as `  OPEN  <key>`, print the coded diagnostic, return `3`. Declare the diagnostic (`emitted_by: compiler`, `refuses: true`, a `fix` that says which facts or rules would settle each choice).
- [ ] **Step 4: Run, expect PASS**; also `uv run pytest tests/artifact/test_starter.py -q` (unchanged behaviour without the flag).
- [ ] **Step 5: Commit** `feat(cli): an abstaining build stops where nothing decided`.

### Task 4: A starter with measured facts builds

**Files:**
- Test: `tests/artifact/test_abstain.py`

**Interfaces:**
- Consumes: the existing `Measured` model (`comeni_core/goal/profile.py:36`: `source: measured`, `pieces`, `evidence`).

- [ ] **Step 1: Write the test**: copy the example starter, replace its `read_length` entry with `{measurement: read_length, value: 150, source: measured, pieces: [<the read_length piece ref the inspector reports>], evidence: {records: 1000}}`, build it, and assert the alignment decision's premise cites `read_length` as measured. Take the piece reference's exact shape from an inspector report in `packages/comeni-inspect/tests`.
- [ ] **Step 2: Run.** If it passes first time, break it on purpose (set `source: said` while keeping `pieces`) and confirm the model refuses it, so the test is shown to exercise the measured path. Record that in the guard ledger only if it becomes a guard.
- [ ] **Step 3: Commit** `test: a starter may carry measured facts`.

### Task 5: Documentation, changelog, checks

**Files:**
- Modify: `docs/reference/pipelines/cli.md` (the flag, exit status 3, the diagnostic), `CHANGELOG.md` (Unreleased, mendel-compiler and mendel-resolver)
- Run: `code-health` skill on the branch diff (adds a kind of resolver: one interface, no switch on `by`)

- [ ] **Step 1:** Write the docs and changelog lines.
- [ ] **Step 2:** `eval make check $TRUTH` → all green.
- [ ] **Step 3:** Commit `docs: the abstaining build`.
