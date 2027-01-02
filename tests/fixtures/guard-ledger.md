# The guard ledger

**Append-only.** One row per guard, recording the day someone broke the code it watches and
watched it fail. A guard with no row here has not been shown to be able to fail, and a guard
that cannot fail is indistinguishable from one that works.

This file is [A14](2026-08-06-plan-1-to-1.7-audit.md)'s closure condition. A14 is critical and
open until every guard in `tests/` has a row — not every *test*: a guard is a test whose purpose
is to refuse something. Four instances were found in one day; the fifth, sixth and seventh were
found while writing the plan that closes them, which is why the rule is now in force from task
one of Plan 1.9 rather than scheduled as its last part.

**How to add a row.** Break the code under test — the smallest edit that reintroduces the defect,
not a deleted line of the test — run the guard, and paste what you saw. Then restore, and re-run.
Three questions have to be answered, in this order:

1. **Did it fail?** If not, the guard is inert. That is a finding, not a fix.
2. **Does the message name the defect?** A `KeyError` deep in a helper is a fail, not a pass:
   the next reader has to be led to the thing that broke.
3. **Did the revert reach the code the guard names?** A17's first reproduction landed in a
   function the runtime guard never calls, so the guard reported green about a probe that had
   never executed.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|

## Round two, 2026-08-07 — seeded from the audit

Recorded by the two round-two reviewers under
[the brief](2026-08-07-round-two-brief.md). These are summarised from
[the audit's *Clean — attacked and held*](2026-08-07-round-two-audit.md) section rather than
re-run, and are marked as such: they are inherited evidence, not evidence this ledger watched.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-07 | `test_audit_regressions.py` A3 | the path-shaped parameter refusal | 7 parametrised failures | names the value and the field |
| 2026-08-07 | `test_audit_regressions.py` A5 / A15 (`param:`) | the overlay displacement record | failed | names both layers |
| 2026-08-07 | `test_ports.py` A8 | `_PicksLast` / `_PicksFirst` port choice | failed under both fixtures | the two-fixture design is correct |
| 2026-08-07 | `test_audit_regressions.py` A9 | the symlink refusal in `layers.load` | failed | names the link |
| 2026-08-07 | `test_audit_regressions.py` A10 | contract `extra="forbid"` | failed | names the key |
| 2026-08-07 | `test_audit_regressions.py` A11 | the duplicate-param refusal | failed | names the param |
| 2026-08-07 | `test_registry_drift.py` (`8dbde51`) | the drift comparison | failed | the former A14 instance, now able to fail |
| 2026-08-07 | `test_generated_types.py` | `.pyi` completeness | failed | names the missing symbol |
| 2026-08-07 | `test_conformance.py` M0101 | the process-name check | failed | names the contract |
| 2026-08-07 | `test_resolve.py`, `test_router.py` | invariant 8's tie handling | 7 failures across two files | names the tie |
| 2026-08-07 | `test_purity.py` | a plain `import socket` in a pure package | failed | names the file and the import |
| 2026-08-07 | `test_digest.py` forgery | `_hex(name.encode())` → `name` | **12 passed** | **inert — this is A21**, closed by Part F |

## Plan 1.9

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-07 | `test_egress.py` positive leaf rule (A2) | nine probes added one at a time to a real payload | each failed | see Plan 1.9 Task A2 |
| 2026-08-07 | `test_purity.py` / `test_purity_runtime.py` (A3) | `ctypes` removed from the banlist and the watch list | both failed, naming the file | the first reproduction landed in `entry_params()`, which the runtime guard never calls — **3 passed** on a probe that had never run |
| 2026-08-07 | `test_layered.py` (B1) | `min(origin[k] …)` → `max` in `DELETE_GROUP` | **nothing failed** | the reduction can never differ; it is now an assertion |
| 2026-08-07 | `test_audit_regressions.py` A23 | `stack()` stops recording displacement for a replaced key | failed | `assert [] == [('strandedness', 'lab-registry', 'comeni-registry-examples')]` — names the key and both layers |
| 2026-08-07 | `test_audit_regressions.py` A23 (single layer) | `stack()` records a displacement for every arriving key | failed | `Left contains 4 more items, first extra item: Displacement(kind=MEASUREMENTS, key='n_samples', winning_layer='comeni-registry-examples', displaced_layer='comeni-registry-examples')` — a layer displacing itself reads as absurd, which is the point |
| 2026-08-07 | `stack()`'s `origin[key] != layer.index` | dropped the condition | **nothing failed** | it can never be false — a repeat inside one layer raises first. Now an assertion, like the `min`/`max` above |
| 2026-08-07 | `test_audit_regressions.py` A24 | vocabulary displacements never reach `Layers.displaced` | failed | `assert [] == [('fastq.reads', 'lab-registry', 'comeni-registry-examples')]` |
| 2026-08-07 | `test_audit_regressions.py` A35 (`add_states`) | the merge replaces the state set instead of extending it | failed | the A35 blame message itself fired — `layer 'lab-registry' replaced the declared states of 'fastq.reads'` |
| 2026-08-07 | `test_audit_regressions.py` A35 (blame) | `layers.load` re-raises `UnknownStateError` unjoined | failed | `assert 'lab-registry' in "'trimmed' is not a declared state for 'fastq.reads'; allowed: ['phix_removed']"` — which is the misdirection, verbatim |
| 2026-08-07 | `test_audit_regressions.py` A25 | — (new guard) | failed before the fix | `AttributeError: 'PipelineIR' object has no attribute 'displaced'` |
| 2026-08-07 | `test_lockfile.py` layer drift | positional layer comparison → compare the name *sets* | failed | `assert any("layer stack changed" ...)` against `['layer lab has changed…', 'layer comeni-registry-examples has changed…']` — it reports drift, but the wrong drift, which is what a name-keyed comparison always does |
| 2026-08-07 | `test_audit_regressions.py` A22 | `router.route` builds the step from `registry.layer_of` instead of the pin | failed | `assert 'comeni-registry-examples' == 'lab-registry'` — the artifact asserting the opposite of what happened, which is A22 verbatim |
| 2026-08-07 | `test_audit_regressions.py` A22 (the type) | `RouteStep.from_layer` gets its `= None` default back | failed | `DID NOT RAISE ValidationError` — the guard is the type; without a test the revert would have been invisible, since the one existing call site passes the field |
| 2026-08-07 | `test_audit_regressions.py` A26 (`.yaml`, nested) | `_files` back to `glob("*.yml")`, one level | failed, 5 tests | **message quality: poor.** `RuleValidationError: No contract declares a parameter named 'seq_platform'. Parameters that do exist: (none)` — a cascade three steps from the cause. `test_layered.py`'s own `test_files_are_found_recursively_and_yaml_counts` names it exactly, which is why the mechanism has its own tests |
| 2026-08-07 | `test_audit_regressions.py` A26 (residue) | `_every_file_is_claimed` skips every file | failed | `DID NOT RAISE ValueError` |
| 2026-08-07 | `test_marks.py` identifier | `isascii()` dropped from `_is_identifier` | **nothing failed on the first pass** | the narrowing was untested *and* unjustified; both fixed — two unicode cases added, and the docstring now says the refusal is deliberate rather than a claim about Groovy, which does allow them |
| 2026-08-07 | `test_marks.py` `Line` | `AfterValidator(_single_line)` removed | failed | `DID NOT RAISE ValidationError` on `"a\nprintln 'x'"` |
| 2026-08-07 | `test_audit_regressions.py` A34 (`nf_process`) | — (new guard: the field was a bare `str`) | failed before the fix | `DID NOT RAISE ValidationError` — reproduced first as an emitted `main.nf` carrying `println 'OWNED'` in the `include` and `process` blocks |
| 2026-08-07 | `test_audit_regressions.py` A27 (`_render_comment`) | the emitter passes `reason` through unrendered | failed | the smuggled line comes out as `println 'OWNED'` rather than `// println 'OWNED'` |
| 2026-08-07 | `test_audit_regressions.py` A27 (config) | `_render_process_name` accepts anything | failed | `DID NOT RAISE ValueError` |
| 2026-08-07 | `test_publish.py` A28 (`emitted`) | — (new field) | failed before the fix | `KeyError: 'emitted'` — the bundle carried no artifact at all |
| 2026-08-07 | `test_upgrade.py` A28 (verdict) | the verdict comes from `diff_ir` again | failed, 4 tests | including `assert 'the generated pipeline differs: nextflow.config' in '…'` on an `ext_args` edit the diff cannot see — A28 verbatim |
| 2026-08-07 | `test_upgrade.py` A28 (`emitted: None`) | `None` treated as "compare anyway" | failed | the bundle predating the record claimed identity, which is the `gate: None` distinction reopened |
| 2026-08-07 | `test_audit_regressions.py` A29 | `resolve()` stops calling `_declared_types` | failed, 3 tests | `DID NOT RAISE UnknownTypeError` — including through `mendel upgrade`, the verb whose goal comes from a stranger's bundle |
| 2026-08-07 | `test_audit_regressions.py` A16 (`EdgeRef`) | `AfterValidator(_edge_ref)` dropped | failed | `DID NOT RAISE ValidationError` on `PT-4471023.fastq.gz` as a source decision |
| 2026-08-07 | `test_audit_regressions.py` A16 (`ContractId`) | `AfterValidator(_contract_id)` dropped | failed | `DID NOT RAISE ValidationError` on `not-a-contract` as a producer decision |
| 2026-08-07 | `test_construction.py` A18 | the probe A18 was found with — `from … import DataProfile as _DP; _DP.model_construct(...)` in `resolve.py` | failed | `these construct one directly: packages/mendel-resolver/src/mendel_resolver/resolve.py:314` — names the file and the line |

## Part F — does the guard call its subject, or restate it?

One question per guard, asked of the fixture rather than of the assertion: **does the test
build its inputs by calling the code under test, or by writing down what that code does?**
A test that restates its subject is guarding its own copy of it, and the copy does not move
when the original does.

| guard | fixture built by | verdict |
|---|---|---|
| `test_digest.py` forgery | **restating** the entry format, twice over — the name half *and* the `_FILE`-tagged content half | **A21.** Fixed: `entry_hash` and `content_hash` are public and the forgery is built through both |
| `test_digest.py` the rest | calling `digest_of` / `digest_of_directory` and comparing two runs | calls its subject |
| `test_lockfile.py` | `Lockfile.of(...)` on a real resolved IR; drift asserted through `drift_against` | calls its subject |
| `test_registry_drift.py` | runs `tools/check_registry_drift.py` as a subprocess against two real trees | calls its subject — the strongest form here, since it is the tool itself |
| `test_generated_types.py` | runs `tools/generate_types.py --check`, and reads the *module's* public surface with `dir()` to assert completeness | calls its subject twice over |
| `test_conformance.py` | mutates real contracts and vendored modules, then calls `check()` | calls its subject |

Only the digest test restated anything, and it was the one already known to be inert. No
new findings above A36 from this sweep — recorded because a sweep that finds nothing is
only worth having if it says what it looked at.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-07 | `test_digest.py` forgery (rewritten) | `_hex(name.encode())` → `name`, the A9-era fix | **12 passed** before the rewrite; **fails** after | `assert 'sha256:2396…' != 'sha256:2396…'` — the two digests are visibly identical, which is the finding stated as an assertion |
| 2026-08-07 | `digest.py` `_FILE` | `b"file\x00"` → `b""` | **nothing failed, 436 passed** | **new finding, recorded as A36** — a domain separator between one entry kind and nothing |
| 2026-08-07 | `test_audit_regressions.py` A31 | `_StrictLoader` stops noticing a repeated key | failed | `DID NOT RAISE DuplicateKeyError` on a contract carrying `priority: 0` and `priority: 999` |
| 2026-08-07 | `test_audit_regressions.py` A32 | `Ambiguity`'s `model_config` removed — the state it was found in | failed, 2 tests | `DID NOT RAISE ValidationError` on `extra=1`; the projection test failed alongside it |
| 2026-08-07 | `test_egress.py` projection totality | `type_id`/`required` removed from `AmbiguityRequest` | failed | `SourceAsked.type_id has nowhere to go in AmbiguityRequest, so a model behind door 2 would never be told it` |
| 2026-08-07 | `test_audit_regressions.py` A33 | `_choose`'s tier-4 reason back to `chosen by id order` | failed | `'chosen by id order' is contained here: re@0.6.10; chosen by id order` — **and the first version of this test asserted over an empty loop**, which is recorded in its docstring |

## Part I — the residue

Every test file with no row above, swept by reverting one guard in the code it watches. Nine
of ten probes failed loudly; the tenth is **A37**.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-07 | `test_emit.py`, `test_runnable.py` | `_render_literal` stops escaping quotes and backslashes | 2 failed | `test_a_quote_in_a_value_does_not_break_or_escape_the_literal` |
| 2026-08-07 | `test_emit.py` | `_channel_name` stops replacing `.` and `-` | 3 failed | names the workflow block that stopped wiring |
| 2026-08-07 | `test_contract.py`, `test_alternatives.py` | `ModuleContract.load` skips `check_against(vocab)` | 2 failed | `test_rejects_contract_using_undeclared_state` |
| 2026-08-07 | `test_vocabulary.py` | `validate` accepts every state | 1 failed | `test_validate_rejects_undeclared_state` |
| 2026-08-07 | `test_measurement.py`, `test_profile.py`, `test_profiling.py` | `check` accepts every enum value | 2 failed | `test_an_enum_accepts_only_its_declared_values` |
| 2026-08-07 | `test_replay.py` | `_still_applies` always true | 3 failed | `test_a_record_whose_candidates_changed_is_not_replayed` |
| 2026-08-07 | `test_port_alternatives.py` | only the first alternative is tried | 3 failed | `test_the_second_alternative_routes_when_the_first_cannot` |
| 2026-08-07 | `test_ir.py`, `test_resolution_applies.py` | `needs_review()` returns `[]` | 2 failed | `test_needs_review_lists_only_required_items` |
| 2026-08-07 | `test_lockfile.py` | `layer_name` ignores the manifest | 1 failed | `test_two_layers_sharing_a_name_do_not_collapse` — note `test_registry_layer.py` did *not* catch it; the row is honest about which file did |
| 2026-08-07 | `test_registry.py`, `test_pinning.py` | `producers_of` drops priority from its key | **nothing failed — 441 passed** | **A37.** The fixture's higher-priority contract also sorted first by id, so the two orderings agreed. Fixture fixed; the revert now fails two tests |

**Still without a row**, and honestly so: `test_counts.py` (the slow lane — reverting inside
it means a Docker run per probe, and it is the only test of the v1 criterion, so it is the
one place where "watched failing" costs minutes rather than seconds), `test_end_to_end.py`,
`test_conformance_cli.py`, `test_goal_location.py`, `test_ir_profile.py`, `test_modulespec.py`,
`test_spine_contracts.py`, `test_rules.py`, `test_gates.py`, `test_measurement_types.py`,
`test_ir_provenance.py`. Several of these were exercised incidentally by probes above —
`test_end_to_end` and `test_runnable` fail under most of them — but *incidentally* is not
*recorded*, and this ledger's whole point is the difference.

**A14 therefore does not close with Plan 1.9.** Saying so is the same call Plan 1.8 made and
it was right then too.

## Plan 1.10 — the pipeline file

Not a sweep. These are guards that were **watched failing in the ordinary course of the
work**, which is the cheapest kind of row to earn and the kind this ledger most wants: no
probe was written, the change itself broke them.

| date | guard | what broke it | what happened | message |
|---|---|---|---|---|
| 2026-08-09 | `test_diagnostics_registry.py` | a row hand-edited in `docs/reference/cli.md` | 1 failed | `test_the_generated_table_is_current` (Task 2, recorded then) |
| 2026-08-09 | `test_egress.py` | a bare `user_note: str` planted two levels down inside `EmittedFile` | 1 failed | `test_no_payload_carries_an_undeclared_string` (Task 4) |
| 2026-08-09 | `test_construction.py` | `_DP` / `_P` aliased constructions in a pure package | 2 failed | both sole-constructor tests (Task 4) |
| 2026-08-09 | `test_construction.py` | `Pipeline(version=1)` added to `pipeline_file.py`, the file whose `model_validate` is exempted | 1 failed, naming the line | the exemption is per **spelling**, not per file, so the narrowed allowlist still bites |
| 2026-08-09 | `test_audit_regressions.py` (A11) | `Step`'s `MD0212` duplicate-setting validator landing | 1 failed | A11's own fixture builds the duplicate the validator now refuses — the guard was retargeted, from *the emitter survives one* to *one cannot be constructed* |

### A guard that passed for the wrong reason

`test_a27_prose_reaching_the_pipeline_file_is_refused_at_materialisation`, written this task,
passed on its first run and should not have. It smuggled a multi-line `reason` through a
binding on `nf-core/samtools/sort`, which declares `params: []` — so `_settings` dropped the
binding before `Why` ever saw the prose. Nothing was being tested.

Two things came out of it. The test now uses a contract that declares a param, and the reason
it passed is itself a finding: **`_settings` drops a binding whose contract declares no such
param, silently.** That is recorded at the site and left to Task 9, whose subject is exactly
this one level up.

It is the same shape as A21 — a guard that restates its subject instead of calling it — and it
is the argument for this ledger existing: a green test says nothing until somebody has seen it
red.

### Task 7 — the slow lane earns a row

`test_counts.py` has been in the residue list since Plan 1.9, on the honest ground that
reverting inside it costs a Docker run per probe. Task 7 paid it once.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-09 | `test_counts.py` | `featurecounts`' `min_mqs` route removed — `params: []` restored | 1 failed, ~40s | `test_a_resolved_setting_reaches_the_tool`, printing the whole command line: `featureCounts \` with an empty `${args}` |

Reverting the **route** rather than the assertion is the point. Changing `-Q 0` to `-Q 9`
would prove only that the string comparison runs; removing the contract's route proves the
guard watches the mechanism it names. That distinction is A21 in one sentence.

The two older rows in this file remain unearned — `test_the_spine_produces_a_counts_matrix`
and `test_featurecounts_ran_with_the_strandedness_that_was_measured` were not individually
probed, and this row does not cover them.

### Task 8 — three probes, and a mechanism that was never watched at all

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-09 | `test_audit_regressions.py` | `_still_open` drops the `source is not HUMAN` clause | 1 failed | `test_an_answered_setting_leaves_needs_review_and_appears_in_overrides` |
| 2026-08-09 | `test_audit_regressions.py` | `_still_applies` restores the membership check on a `[None]` domain | **4 failed** | starting with `test_a_human_override_on_a_parameter_is_replayed_at_all` |
| 2026-08-09 | `test_audit_regressions.py` | an override collapsed to `Tier.STRUCTURAL` — the *wrong* fix, not the absent one | 2 failed | `test_an_override_keeps_the_tier_it_displaced`, naming the tier |

The third probe is the one worth copying. Reverting a fix asks "does the guard notice it is
gone"; applying the **plausible wrong fix instead** asks "does the guard notice it is wrong",
which is the question a reviewer actually has. Collapsing a human override to tier 1 is what
a reasonable person would write, and it fails here for a stated reason.

### The mechanism nobody had watched

`human_override` on a parameter had never worked. `ReplayResolver._still_applies` checked
membership in a candidate list that is literally `[None]` for parameters, so every override
was discarded, counted as newly asked, and the answer thrown away.

Nothing caught it because every existing replay test used producers or sources, which have
real candidate lists. The parameter case had unit tests for `_chosen`, for `_still_applies`,
and for the record type — and none for the one path that carries a person's answer to a
parameter end to end. **Coverage of the parts is not coverage of the path**, which is the
same lesson as A8: a `DecisionRecord` can state a choice the pipeline did not make, and only
a test that follows the value all the way sees it.

### Task 9 — and a rule that shipped inert

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-09 | `test_replay.py` | `stale` merged back into `fresh` | 5 failed | including the pre-existing `test_a_record_whose_candidates_changed_is_not_replayed`, which had been asserting the merge |
| 2026-08-09 | `test_upgrade.py` | `MD0203` downgraded from a refusal to a warning | 2 failed | `test_an_orphaned_override_refuses_and_names_the_code` |
| 2026-08-09 | `test_audit_regressions.py` | `MD0216` back to a silent drop | **nothing failed — 523 passed** | see below |

**`MD0216` shipped inert, and the probe is the only reason anyone knows.** The refusal was
written, `make verify` was green, and reverting it broke nothing at all: no test covered the
rule. A guard was then written, the probe repeated, and it fails now.

This is A14's finding arriving on the same afternoon as A14's ledger row, in code written by
whoever wrote the row. It is worth recording plainly rather than quietly fixing, because the
lesson is not "remember to write a test" — the rule *had* tests around it, three files of them,
and 523 passed over a change that removed it. The lesson is that **green is not evidence**, and
the only thing that distinguishes a guard from a decoration is somebody having seen it red.

**Two tests that passed for the wrong reason, both found by `MD0216` itself.** Both A27 tests
hung their smuggled value on a `nf-core/samtools/sort` binding, and that contract declares
`params: []` — so the value was dropped before anything looked at it, and neither test asserted
what its name said. `MD0216` refusing is what surfaced them: the fixtures started failing, and
the reason they failed was that they had never worked. A guard catching *another test* is the
cheapest audit there is.

### Task 10 — four probes on the verb surface

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-09 | `test_upgrade.py` | `_frozen_against_moved_contracts` returns `[]` | 1 failed | `test_a_replayed_value_frozen_against_a_moved_contract_is_reported` |
| 2026-08-09 | `test_upgrade.py` | `--dry-run`'s early return removed, so it writes | 4 failed | starting with `test_dry_run_writes_nothing` |
| 2026-08-09 | `test_upgrade.py` | the in-place refusal on `upgrade --out` removed | 1 failed | `test_upgrade_refuses_to_write_into_the_directory_it_read` |
| 2026-08-09 | `test_publish.py` | `_refuse_a_divergent_directory` removed from `upgrade` and `publish` | 2 failed | both `MD0213` and `MD0214` on the door with no undo |

`test_publish.py` and `test_upgrade.py` were both in the residue list; both have rows now.

### Task 11 — the egress guard was not watching the door it was given

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-09 | `test_egress.py` | roots collected from `vars(egress)` again, not `DOORS` | 2 failed | `test_every_door_is_walked_by_the_checks_below`, naming the door |
| 2026-08-09 | `test_conformance_cli.py` | `_dead_ext_routes` removed from the check | 1 failed | `test_md0108_a_prefix_route_on_a_module_that_ignores_it_is_refused` |
| 2026-08-09 | `test_egress.py` | `Pipeline` back to a plain `BaseModel` | 2 failed | `test_the_publication_payload_is_frozen` |

**The first row is the finding, not the probe.** `_payload_types()` had always collected its
roots by scanning `vars(egress)` for `EgressPayload` subclasses. That was correct while every
payload lived in that module, and it silently stopped being correct the moment the publication
payload moved to `comeni_core.pipeline`: the guard walked three doors out of four, and the one
it dropped was the door with no undo. Ten tests passed.

Nothing was leaked — the payload had only just been swapped — but the shape is the one this
ledger exists for. A guard that derives its subject from *where a type happens to live* rather
than from *the declaration of what it guards* stops guarding without failing. The roots come
from `DOORS` now, and a new test asserts every door is in the walked set, so the same move
cannot be silent twice.

With the guard actually looking it immediately found four undeclared `str` fields on the new
payload. That is the cost of the hole stated precisely: not a leak, but four fields that had
crossed into the payload without anyone examining them.

## Round three, 2026-08-10 — the first sweep over Plan 1.10's surface

Run under [the round-two brief](2026-08-07-round-two-brief.md), narrowed by the operator to clean
code and documentation-against-behaviour. Every row is a **real removal of the condition**
followed by the full fast suite (`pytest -m "not slow"`), then restore. Findings are
[A38–A43](2026-08-10-round-three-audit.md).

Rows that caught, and named the right thing:

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | `test_audit_regressions.py` | `MD0216`'s orphaned-setting refusal | 1 failed | `test_a_binding_with_no_declared_param_refuses_instead_of_vanishing` |
| 2026-08-10 | `test_audit_regressions.py` | `MD0212` duplicate setting on a step | 1 failed | `test_a11_a_duplicate_binding_is_refused_before_it_can_reach_a_compare` |
| 2026-08-10 | `test_pipeline_file.py` | `MD0212` duplicate **step id** (the other half) | 1 failed | `test_two_steps_sharing_an_id_are_refused` |
| 2026-08-10 | `test_pipeline_file.py` | `MD0207` version refusal | 1 failed | `test_a_newer_version_is_refused` |
| 2026-08-10 | `test_pipeline_file.py` | `MD0211` channel params vs expression | 1 failed | `test_channel_params_disagreeing_with_its_expression_is_refused` |
| 2026-08-10 | `test_routes.py` | `MD0204` template must mention `{value}` | 2 failed | `test_a_template_must_mention_the_value` |
| 2026-08-10 | `test_routes.py` | `MD0204` template forbidden off composing routes | 1 failed | `test_a_template_is_illegal_where_the_route_takes_one_value` |
| 2026-08-10 | `test_routes.py` | `MD0205` `via: ext` without a key | 1 failed | `test_ext_requires_a_key` |
| 2026-08-10 | `test_routes.py` | `MD0205` key on a non-`ext` route | 1 failed | `test_a_key_on_a_non_ext_route_is_refused` |
| 2026-08-10 | `test_routes.py` | `MD0209` illegal directive name | 2 failed | `test_an_unknown_directive_is_refused` |
| 2026-08-10 | `test_runnable.py` | `_render_literal`'s Groovy quote escaping | 1 failed | `test_ext_args_is_escaped_like_any_other_literal` |

Rows that **stayed green** — these are [A42](2026-08-10-round-three-audit.md), and they are a
different shape from A14's inert guard. In each the refusal is **live and correct**; there is
simply no test over it, so a deletion is invisible.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | *(none)* | `MD0215` — input names exactly one of `source`/`channel` | **542 passed** | — |
| 2026-08-10 | *(none)* | `MD0201` — substitutable-class refusal in `emit` | **542 passed** | — |
| 2026-08-10 | *(none)* | `MD0204` — a template is one line (`marks.py`) | **542 passed** | — |
| 2026-08-10 | *(none)* | `ext.args` fragments name-sorted (`emit.py:226`) | **542 passed** | — |
| 2026-08-10 | *(none)* | process scope `sorted(set(blocks))` (`emit.py:279`) | **542 passed** | — |

**The last two rows are the ones to read.** `_ext_scope`'s docstring predicts exactly this —
*"With one setting that sort is unobservable, which is exactly why a test carrying one cannot see
a sort bug — and byte-identical emission depends on it"* — and no test with two settings on one
step was ever written. Invariant 10 rests on an ordering the suite cannot observe.

**A probe of mine was invalid and is recorded rather than deleted.** The first `MD0207` attempt
changed the message from `MD0207:` to `MD0207x:` and stayed green, and I nearly filed it. The
refusal is guarded; the probe was wrong, because `test_a_newer_version_is_refused` asserts
`"MD0207" in err` and `MD0207x` contains that substring. The transferable lesson is question 3 in
this file's own instructions — *did the revert reach the code the guard names* — and the smaller
one is that **a substring assertion on a diagnostic code does not pin the code**.

### Round three, second sweep — the replay/upgrade/publish boundary (A50–A54)

Two more inert guards, both found by the third cold reviewer and re-run here. Both are the
producer-with-no-consumer shape: the fix they attest to exists, but nothing observes its removal.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | *(none)* | `resolve.py:70` — drop `*measurements.displaced` (the A23 fix) | **542 passed** | — |
| 2026-08-10 | *(none)* | `cli.py:187` — `args.out.resolve()` → plain `==` (the A53 guard's real work) | **542 passed** | — |

The first is A51: `layers.load()` records displacements for all four kinds and `resolve()` reads
two, so the A23 fix can be undone with a green suite — its tests assert on `load().displaced` and
never on the artifact. The second is A53: the "never in place" guard's `.resolve()` is doing all
the work and no test exercises a second spelling of the same path.

**Not added as a normal caught row, but recorded:** `_still_applies`'s `[None]` special case *is*
guarded — reverting it fails five replay tests. That is the parameter-override fix from Plan 1.10,
and it is the one piece of this subsystem with a guard that watches its subject.

## Plan 1.11 — closing round three (A44–A54 fixes)

Each refusal added by the fixing plan, reverted and watched failing before the fix was committed.

### A44 — test_data escaped and validated

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | `test_emit.py` | `_render_test_data` back to raw double-quote | 1 failed | `test_render_test_data_escapes_like_a_literal` |
| 2026-08-10 | `test_marks.py` | dropped the `_test_data_ref` validator | 5 failed | `test_test_data_ref_rejects_an_injection[...]` |

**Trap recorded, again.** `git checkout <file>` to restore after the probe reverted the
*uncommitted fix*, not just the probe — exactly the 2026-08-08 journal warning. Re-applied by
edit. Use a script that restores only the probed lines, or commit the fix before probing.

### A45 — NfTemplate grammar

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | `test_marks.py` | grammar neutered to the old newline-only check | 6 failed | `test_nf_template_rejects_injection[...]` |

Restored from memory, not `git checkout` (the A44 trap). The residue char-class and the
`${meta.x}`/`${task.x}` interpolation check are one guard; reverting either alone would leave
the other catching a subset, so both were removed together and all six injection shapes returned.

### A38 — via: meta and via: directive emit

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | `test_pipeline_file.py` | `_directive_scope` skips every setting | 1 failed | `test_via_directive_reaches_nextflow_config` |
| 2026-08-10 | `test_pipeline_file.py` | `_meta_injection` not applied in `_calls` | 1 failed | `test_via_meta_reaches_the_channel_meta_map` |
| 2026-08-10 | `test_emit.py` | completeness set narrowed to `{Via.EXT}` | 1 failed | `test_every_via_member_emits_or_is_refused` |

The emitted Groovy was validated in real Nextflow 25.10.4, not only asserted: `nextflow config
-profile test` parses the directive block (exit 0) and `nextflow lint` accepts the meta-injection
`main.nf`. The completeness guard's honest probe is a *missing* member (`{Via.EXT}`), not
`set(Via)` — the latter is tautological and stays green.

### A40 — MD0208, two writers for one destination

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | `test_pipeline_file.py` | `Step._no_two_writers_for_one_destination` disabled | 1 failed | `test_two_ext_settings_on_one_prefix_are_refused` |
| 2026-08-10 | `test_pipeline_file.py` | Pipeline meta-vs-measurement check disabled | 1 failed | `test_a_meta_setting_shadowing_a_measurement_is_refused` |

Two halves, one code. The ext half is A40's reproduction (two settings on `prefix`); the meta
half is the collision the spec named and Task 3 (A38) made reachable. The meta check is a
conservative global over-approximation — any measurement key present collides with a meta setting
of that name, no dataflow trace — because a false rename is cheaper than a silent overwrite of a
measured fact. A `test_two_ext_args_settings_still_compose` companion asserts the `args` family is
exempt, so the fix does not break composition.

### A46 — one writable home for a tier-4 answer

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | `test_pipeline_file.py` | MD0218 contradiction refusal disabled | 1 failed | `test_value_and_human_override_may_not_contradict` |
| 2026-08-10 | `test_pipeline_file.py` | upgrade back to `previous.decisions` (not `replayable_decisions()`) | 1 failed | `test_editing_the_value_answers_for_emit_and_upgrade` |

Two halves. `settings[].value` is the single writable answer: the refusal (MD0218) rejects a
stored `human_override` that contradicts it, and `replayable_decisions()` derives the override
from the value so `upgrade` replays the same answer `emit` already reads. The sync fires only
where the value differs from the resolver's `chosen`, so a resolver's (or a future model's) own
answer keeps its review flag rather than being relabelled HUMAN.

### A52 — a duplicate decision key is refused

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | `test_pipeline_file.py` | MD0219 duplicate-decision-key refusal disabled | 1 failed | `test_a_duplicate_decision_key_is_refused` |

`ReplayResolver`'s `setdefault` kept the first record and dropped a second's `human_override` in
silence — its own comment already called that corruption. Refused at load now, beside MD0212's
duplicate-step-id check.

### A48 — a pipeline.yml with no goal is refused

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | `test_pipeline_file.py` | `Pipeline.goal` back to `default_factory=Goal` | 1 failed | `test_a_pipeline_with_no_goal_is_refused` |

Plan 1.10 Task 6 made `goal` keyword-only on `Pipeline.of()` for this reason, but the model field
kept its default and the model is what a hand-edited file loads through. Now required. Two tests
that constructed a bare `Pipeline()` were passing incidentally — `test_a4_...gate...` broke and was
fixed, and `test_egress`'s frozen check was passing for the wrong reason (construction failing
before the frozen assignment) and now passes a real goal.

### A49 — a refused emit leaves the directory untouched

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | `test_pipeline_file.py` | emit back to write-main.nf-then-render-config | 1 failed | `test_a_refused_emit_writes_nothing` |

`emit_config` raises MD0201 on a non-substitutable value; writing `main.nf` first left the
directory half-regenerated, and the retry then refused with MD0214 — blaming the user for a
change emit itself made. Both files render in memory before either is written now.

### A50 — publish certifies the artifact on disk and re-resolves nothing

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | `test_publish.py` | publish routed back through `upgrade`'s re-resolution path | 1 failed | `test_publish_does_not_re_resolve_against_the_installed_registry` |

`publish` shared `upgrade`'s block, so it re-resolved against whatever `--registry` was installed
— an overlay could swap the pipeline, erase the human overrides, and stamp a gate on a result
nobody read, at the door with no undo. It now branches early like `emit`: it needs no registry,
refuses a directory that diverged from its `pipeline.yml`, gates the files on disk, and stamps the
verdict. **A design consequence:** publish no longer re-runs conformance, because conformance is a
property of a contract against its module and publish reads no contracts. That guarantee relocated
to `build`, where it always ran; `test_conformance_guards_the_door_at_build_since_publish_no_longer_re_resolves`
records the move.

### A51 — displacements of all four kinds reach the artifact

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | `test_pipeline_file.py` | `resolve()`'s `displaced` back to `[*measurements.displaced, *registry.displaced]` | 2 failed | `test_a_vocabulary_displacement_reaches_the_artifact`, `test_a_rules_displacement_reaches_the_artifact` |

A23/A24 gave measurements and vocabularies a `Displacement`, but `resolve()` assembled
`PipelineIR.displaced` from measurements+contracts alone, so an overlay `vocabularies/` (the one
kind that rewrites emitted Groovy verbatim) or `rules/` block reached the published artifact
recording nothing — the A23 fix was untested at the artifact and half-inert. `RuleTable` now
carries its own `displaced` list like the other three kinds, and `resolve()` reads all four off
its arguments, so completeness is a property of the arguments rather than of the caller.

### A53 — `upgrade --out` refuses another pipeline's directory

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | `test_upgrade.py` | the in-place self-guard's `.resolve()` back to `==` | 1 failed | `test_upgrade_self_guard_sees_a_relative_out` |
| 2026-08-10 | `test_upgrade.py` | the different-digest `--out` refusal deleted | 1 failed | `test_upgrade_refuses_to_overwrite_another_pipeline` |

The in-place refusal only compared `--out` to the *source's* directory, and it compared
unresolved paths — a relative `--out` naming the source slipped through (the `.resolve()` was
never watched). And a `--out` holding some *third* pipeline was overwritten with no trace: its
overrides, digests and gate evidence gone. `upgrade` now refuses a `--out` whose `pipeline.yml`
has a different content digest than the one being upgraded, unless `--force`; a byte-identical
occupant (an idempotent re-upgrade) is still allowed, and an empty `--out` stays the normal case.

### A54 — `source: human` requires a matching non-null human_override

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | `test_pipeline_file.py` | the MD0220 cross-check in `Pipeline._readable_and_unambiguous` | 1 failed | `test_human_source_requires_a_matching_override` |

`why.source: human` is what clears a tier-4 review, and `source` is declared vocabulary the
resolver sets — not proof. A resolver (a future `mendel-ai` adapter included) could return
`source=HUMAN` for a value no human saw and empty `needs_review()` by assertion. The artifact was
also internally inconsistent — the honest override path recorded `source: human` on the value with
`human_override: null` on the decision (resolve.py never wrote the override back), which is the
same inconsistency read as a bug. Two changes close it: `resolve()` records `human_override` on the
`ParamDecision` whenever `resolution.source is HUMAN`, so the decision carries the evidence; and
`Pipeline` refuses (MD0220) any `source: human` setting without a matching non-null override.

### A41 — a contract that fails to load is blamed on the contract, not the goal

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | `test_pipeline_file.py` | the missing-`via` catch in `ModuleContract.load` (`_missing_via` re-raise) | 1 failed | `test_a_contract_missing_via_emits_MD0200_and_blames_the_contract` |

A `Param` with no `via:` is a real refusal — MD0200, the value reaches no tool — but Pydantic
reported it as a bare `Field required` on `params.N.via`, and the CLI wrapped every
`ValidationError` as "this goal is not valid": the one file the operator did not write, blamed for
a contract author's omission. `load` now re-raises the missing-`via` case with its code and the
contract named, and the CLI wrapper blames "contract" rather than "this goal" for any
`ModuleContract`-titled validation error. Other `ValidationError`s (`nf_process`, `nf_include`,
the model-level route checks) are left untouched, so their tests keep asserting exactly what they did.

### A42 — the round-three refusals that had no watched revert

A42 named guards that fired in no test. Each is reverted and watched below. Two were already
covered and are noted rather than duplicated: **MD0204's multi-line template** is the `NfTemplate`
grammar, watched by the A45 row (Task 2, `test_nf_template_*`); and **MD0201 at build** (a
non-substitutable value in a contract) rides `test_routes.py`'s route checks.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-10 | `test_pipeline_file.py` | `StepInput._exactly_one_source` (`MD0215`) neutered to `if False` | 2 failed | `test_a_step_input_naming_both_a_source_and_a_channel_is_refused`, `..._neither_...` |
| 2026-08-10 | `test_pipeline_file.py` | `_ext_scope`'s `sorted(step.settings, key=name)` → declaration order | 1 failed | `test_ext_args_fragments_emit_name_sorted_whatever_the_setting_order` |
| 2026-08-10 | `test_emit.py` | `_process_scope`'s `sorted(set(blocks))` → `sorted(blocks)` | 1 failed | `test_a_contract_used_by_two_steps_emits_its_process_block_once` |
| 2026-08-10 | `test_pipeline_file.py` | `_ext_scope`'s `if not substitutable(...)` (`MD0201` at emit) neutered | 1 failed | `test_a_refused_emit_writes_nothing` |

The `ext.args` name-sort had two redundant sorts — one at materialisation (`_settings`), one at
emit (`_ext_scope`) — so an end-to-end build could not watch either alone: whichever you revert,
the other re-sorts. The test reverses a materialised step's settings by hand and calls `_ext_scope`
directly, which is the only place the emit-time sort is observable. Likewise the process-block
dedup needed one contract in two steps, stood in for by the same step twice.

## Round four, 2026-08-11 — the guards themselves, and the last file with no row

Run under [the round-two brief](2026-08-07-round-two-brief.md), findings
[A55–A69](2026-08-11-round-four-audit.md). Two kinds of row: probes that **caught** (recording the
last test file that had no row, `test_pipeline_totality.py`, so A14's file-level residue is now
exhausted), and probes that **stayed green** — the four guards defeated this round, which are
findings, not fixes.

### Caught — `test_pipeline_totality.py` earns its rows

The last file in Plan 1.9's residue list without a row. Four guards; three are sound.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-11 | `test_pipeline_totality.py` | `ModuleRef.container` dropped (the schema-draft failure its docstring names) | 1 failed | `LockedContract.container` — names the exact field, the `sealed`-profile one |
| 2026-08-11 | `test_pipeline_totality.py` | a stale `NOT_CARRIED` entry (`PipelineIR.nodes` added back to `Pipeline`) | 1 failed | `test_nothing_is_excused_that_is_actually_carried`, naming the field |
| 2026-08-11 | `test_pipeline_totality.py` | `StepInput.states` `list` → `frozenset` with no serializer | 1 failed | `test_no_field_of_pipeline_is_a_frozenset`, naming it |
| 2026-08-11 | `test_pipeline_totality.py` | a `ModuleContract` field added to `ModuleRef` | 1 failed | `test_pipeline_holds_no_registry`, naming it — and `test_egress.py` caught it too |

### Stayed green — the four guards, defeated (A55–A67)

Each is a **real reintroduction** of the property the guard names, followed by the full fast suite,
then restore. These are the round-four criticals and importants; they are recorded here as A14's
whole point — a guard that stays green over the defect it exists to catch is inert.

| date | guard | what was reverted | what happened | finding |
|---|---|---|---|---|
| 2026-08-11 | `test_egress.py` | a `@computed_field` returning PHI-shaped text on `PromptRequest` | **15 passed** — crosses door 1 | A57 (critical) |
| 2026-08-11 | `test_egress.py` | a `@model_serializer` returning three undeclared keys on `PromptRequest` | **15 passed** | A57 (critical) |
| 2026-08-11 | `test_purity.py` | a pure file calling `yaml.unsafe_load` on a `!!python/object/apply:os.system` document | **1 passed**, and it executes | A58 (critical) |
| 2026-08-11 | `test_purity_runtime.py` | a real watched socket opened inside `layers.load` (before the hook arms) | **2 passed** | A59 (critical) |
| 2026-08-11 | `test_purity.py` | `from importlib import import_module as _load` + `urllib.request` in `gates.py` | **1 passed** | A60 (important) |
| 2026-08-11 | `test_construction.py` | `_P = Pipeline; _P.model_construct(...)` in `pipeline_file.py` | **2 passed** | A62 (important) |

The positive controls — spelling `socket`/`Pipeline`/`DataProfile` directly, a bare `str` or `dict`
leaf on a payload, a fifth `DOORS` entry, a watched socket inside `resolve()` — all **fired and
named the defect**, recorded in the audit's *Clean — attacked and held*. The findings are the gaps
between what the positive controls catch and what these probes carry: a serialisation hook, a
third-party capability, an unwatched stage, an aliased name.

### Standing on the unmodified tree (no revert needed — A64, A66)

Two findings reproduce with no probe: `AmbiguityRequest` and `EmittedFile` carry newlines and paths
through bare-`str` `Mark`s (A64), and `Emitted`'s nested evidence is mutable after review because
`frozen` is one level deep (A66). A guard that never has to be reverted to show the gap is the
cheapest finding there is, and neither is guarded at all.

### A68 — the totality guard's own imprecision

`test_pipeline_totality`'s main guard checks field *names* in a flat set. `ModuleRef.digest` removed
→ **4 passed** (`EmittedFile.digest` supplies the name); `Displacement.winning_key` removed → **4
passed** (`Displacement` is carried verbatim, so the field leaves both sides at once). 47 of 78
fields (60%) are compared against themselves. The row above records the three guards in that file
that *are* sound; this records that its headline guard is not.

**A14 does not close.** The file-level residue is exhausted (`test_pipeline_totality.py` was the
last), but four critical findings survived — which is A69: the residue was the wrong measure.

### Lifecycle relaunch — A70, a guard that goes silent on a supported state

| date | guard | what was reverted | what happened | finding |
|---|---|---|---|---|
| 2026-08-11 | `test_publish.py` divergence guard | `emitted:` block stripped from `pipeline.yml` (archived/hand-authored state) + `main.nf` replaced with an unrelated workflow | **`gate preview: PASS`, exit 0** — the bogus `main.nf` certified and its digest stamped as emitted | A70 (important) |

Not a revert of a line — a revert of a *precondition*. `_refuse_a_divergent_directory`'s `MD0213`/
`MD0214` both short-circuit when `pipeline.emitted is None`, and no test covers that path. With the
`emitted:` block **present**, the same corrupted `main.nf` is refused with `MD0214`
(`test_publish_refuses_a_hand_edited_main_nf`) — so the guard's efficacy depends entirely on a field
a hand-authored file legitimately lacks. Publish is the door with no undo.

## Round four fixes (Plan 1.12)

Every guard this plan writes, reverted and watched. `MD0216` shipped inert in Plan 1.10 because
its refusal was written, `make verify` was green, and nothing covered it — so a fix without a
watched revert is a fix nobody has evidence for.

### A55 — a resolved value executing as Groovy

| date | guard | what was reverted | what happened | verdict |
|---|---|---|---|---|
| 2026-08-13 | `test_a_raw_ext_value_cannot_smuggle_groovy` | `Setting._a_raw_ext_value_cannot_be_groovy`'s `substitutable` clause replaced with `and False` | **FAILED** — `DID NOT RAISE ValidationError` | live |
| 2026-08-13 | `test_the_closure_branch_is_unreachable_from_a_raw_value` | `_ext_scope`'s `if not substitutable(...)` short-circuited with `if False and …` | **FAILED** — `DID NOT RAISE ValueError` | live |
| 2026-08-13 | end-to-end, the audit's own attack | nothing — run against the *fixed* tree | `mendel emit` exit **2**, `MD0221`, `/tmp/A55_PROOF` absent | fix confirmed |

Two layers on purpose, and each was watched alone. The load-time validator is what protects a
shared `pipeline.yml`; the emit-time refusal is what stops the emitter depending on a validator
having run, which `model_construct` skips — that is **A62**, still open and carried.

The third row is the one that matters most: the audit reproduced A55 by editing `settings[].value`
to `${['sh','-c','id > …'].execute().text}` on a `key: prefix` setting and running `mendel emit`.
Re-run against this tree, it is refused before emission and no file is written.

**Two guards that did *not* need reverting, recorded because absence of a probe is not absence of
a check:** `test_an_ordinary_raw_ext_value_still_loads` and
`test_an_unanswered_raw_ext_value_still_loads` are over-refusal guards. The second is load-bearing
— `value: null` is an unanswered tier-4 setting, and an earlier draft of the validator that did not
skip `None` refused the shipped spine at load. Invariant 6 says tier 4 is flagged, not fatal.

### A method note, learned the expensive way on 2026-08-13

**Do not undo a probe with `git checkout <file>` while the fix is uncommitted.** It restores the
file to HEAD, which is the *pre-fix* state — the probe and the fix are removed together, and the
tests then pass for the wrong reason. The A55 validator was wiped exactly this way and had to be
re-applied. Revert a probe by replacing the string you inserted, or commit the fix before probing.

This is the same family as Plan 1.11's wrong-worktree near-miss: the verification command ran
happily against a tree that did not contain the work.

### A58 — `yaml.unsafe_load` on the purity allowlist

Three spellings reach the same capability, so there are three probes. The check resolves the
*module* behind a local name rather than matching the text `yaml.`, because a spelling-matched
check is what A60 is.

| date | guard | what was reverted | what happened | verdict |
|---|---|---|---|---|
| 2026-08-13 | `..._cannot_name_an_unsafe_yaml_loader` | `"unsafe_load"` dropped from `BANNED_ATTRIBUTES["yaml"]` | **FAILED** — 3 of 3 loader tests | live |
| 2026-08-13 | `..._an_aliased_yaml_loader_is_caught_too` | `modules.get(node.value.id, "")` → `node.value.id`, i.e. match the spelling | **FAILED** — `import yaml as y` walked past | live |
| 2026-08-13 | `..._the_strict_loader_is_the_one_exemption` | `and not exempt` removed from the attribute route | **FAILED** — and `test_pure_packages_import_nothing_impure` failed with it | live |
| 2026-08-13 | `..._a_loader_imported_as_a_bare_name_is_caught` | (written after the implementation, see below) | **FAILED** before the route existed | live |

The third probe failing the *whole-repo* scan as well is the useful part: it shows the exemption
is load-bearing rather than decorative, and that `yaml_strict.py` really is the only file naming
a loader. `mendel-compiler` only ever calls `yaml.safe_dump`, so the ban needed no second
exemption — a stronger result than the plan assumed.

**One branch was written inert and removed rather than shipped.** The bare-name route
(`from yaml import unsafe_load`) was first written with an `if not exempt` guard copied from the
attribute route. Probe C showed that branch is unreachable — `yaml_strict.py` uses the attribute
form — so it was a condition no file could take. That is precisely `MD0216`'s shape from Plan
1.10, caught this time by probing rather than after the fact, and the route is now unconditional.

### A method note on probing, learned twice on 2026-08-13

**Restore from a file copy, not by reversing the string edit.** Probe B replaced
`modules.get(node.value.id, "")` with `node.value.id`; reversing that replaced the *first*
occurrence of `node.value.id` in the file, which was the unrelated `dotted = …` line, and left
the scan silently wrong while the suite still ran. `cp` the file aside before probing and `cp` it
back. This is the second shape of the same lesson as the A55 row's `git checkout` note: the
verification ran happily against a tree that was not what anyone thought it was.

### A59 — the runtime hook did not watch the stage that reads stranger files

| date | guard | what was reverted | what happened | verdict |
|---|---|---|---|---|
| 2026-08-13 | `test_a_real_build_opens_no_socket_and_spawns_no_process` | `__import__('socket').socket().close()` inserted before `layers.load`'s `return` — the audit's own probe | **FAILED** — where round four recorded `2 passed` on the identical probe | live |
| 2026-08-13 | `..._the_watched_region_covers_the_stage_that_reads_stranger_files` | `state["armed"] = True` moved back below `layers.load` | **FAILED** — `layered.py`, `yaml_strict.py` and `layers.py` absent from the covered set | live |
| 2026-08-13 | composed A58 + A59 | `import yaml` + `yaml.unsafe_load(...)` inside `layers.load` | **FAILED** — caught statically by A58's rule, in the stage A59 now watches | live |

The first row is the finding, reproduced and closed: the same probe that was invisible to round
four now fails the guard.

**The coverage assertion is the row that matters for A14.** Moving one arm line is two minutes of
work and silently reversible — the next person who needs a fixture loaded before arming moves it
back and nothing says so. Asserting *which pure files executed under the hook* is what makes the
region non-narrowable, and probe 2 is the evidence that assertion is not inert. A69 is the same
lesson at a different scale: measure the thing, not a proxy for it.

**`import` could not serve as the coverage signal**, which the plan had assumed it would. Every
module is imported above the arm line on purpose — a hook cannot be uninstalled, so importing
under it would attribute the standard library's own start-up to us — so no import event fires
inside the region at all. `open` is the right signal for the opposite reason: the stage A59 found
unwatched is precisely the stage that reads files somebody else wrote.

### A method note: a probe must be runnable, not merely present

The composed A58+A59 probe was first written as a bare `yaml.unsafe_load(...)` inside
`layers.py` — and the scan reported **green**. That looked like a gap in A58's fix for about a
minute. It was not: `layers.py` does not import `yaml`, so the probe would have raised
`NameError` before reaching anything, and a check that fired on it would have been firing on a
name that cannot resolve. Adding the `import yaml` the real attack needs, the scan refuses it.

The lesson generalises past this file. **A probe that cannot execute proves nothing in either
direction** — green does not mean the guard is weak, and red would not have meant it was strong.
Round three's `MD0216` was a refusal nothing exercised; this is its mirror image, a probe nothing
could run. Both look like evidence and are not.

### A57 — the egress guard reasoned about annotations, not about the dump

| date | guard | what was reverted | what happened | verdict |
|---|---|---|---|---|
| 2026-08-13 | the whole file, seven rules | `@computed_field` returning a patient path added to the **real** `PromptRequest` | **FAILED** in three rules at once — the leaf allowlist, the bare-`str` rule and the free-text marker | live |
| 2026-08-13 | `test_no_payload_replaces_its_own_dump` | `@model_serializer` returning `{"prompt": …, "site": "/mnt/phi/site-4"}` on the real `PromptRequest` | **FAILED** | live |
| 2026-08-13 | `_serialised_hints` | reverted to returning `model_fields` only | **FAILED** — the computed-field test | live |

Round four ran both probes against the unmodified tree and got **15 passed** for each. The dump
in the first probe is unchanged by the fix — `{"prompt":"count genes","context":"/data/patients/…"}`
still crosses if you ship it — but it can no longer do so *quietly*, which is the whole claim
this file makes.

**Two routes, two different shapes, and the asymmetry is the finding's real content.** A computed
field has a return annotation, so it goes through the same leaf check as a declared one — that is
`_serialised_hints`, and six rules now ask it. A `@model_serializer` replaces the dump wholesale
and leaves *no* per-key annotation to check, so nothing can be asserted about its contents and the
only enforceable rule is that a payload may not define one.

**One rule deliberately kept `model_fields`:** `test_every_ambiguity_field_can_cross_the_door`
asks whether each ambiguity field has somewhere *to go*, and a computed field is not a
destination — nothing can be assigned to it. Widening it would have been a mechanical change that
made the rule quietly wrong, which is worth more than the consistency it would have bought.

### The `FREE_TEXT_FIELDS` comment (round four's uncounted caveat)

Not a probe — a correction. The comment above that set read "Exactly two fields may carry it" over
a set of **seven**. It had been wrong for three plans, and it is the same drift family as A33 in
`CLAUDE.md` invariant 14. The number is now deliberately *not* repeated in prose: a count beside a
literal set is two sources of truth, and only one of them executes.

### A56 — a resolver certifying its own answer as human

| date | guard | what was reverted | what happened | verdict |
|---|---|---|---|---|
| 2026-08-13 | `test_a_resolver_cannot_certify_its_own_answer_as_human` | the evidence check dropped — `honoured = resolution.source is HUMAN`, i.e. A54's behaviour | **FAILED** — `needs_review()` empty and `human_override='nefarious'` recorded | live |
| 2026-08-13 | `test_a_replayed_override_backed_by_its_record_is_still_honoured` | (the over-correction guard) | **FAILED** during development, before the CLI threaded `prior` | live |

**The second row is not decoration.** The first version of this fix cut the honest path along
with the dishonest one: `mendel upgrade` demoted a genuinely replayed override and re-flagged a
question a person had already answered — issue #10's shape, a mechanism that runs and changes
nothing. Three A46/A54 regression tests caught it. A guard against over-refusal earns its place
whenever a fix is a refusal.

**What the fix actually establishes, stated honestly.** `Resolution.source` is still a field any
resolver can set to anything; nothing here makes a resolver truthful. What changed is that the
*evidence* now arrives through a different argument than the claim — `resolve(prior=…)`, from the
caller's records — so no single object supplies both. A hostile *caller* is out of scope, and
always was: the caller is our own CLI.

An unbacked claim is **demoted, not refused**. Invariant 6 asks that tier 4 stay flagged, and
demotion restores exactly that; raising would let a broken adapter halt a laboratory's build,
trading a denial of service for a guarantee demotion already gives.

**`prior` defaults to empty, and that is the safe direction** — a verb that forgets it over-flags
rather than under-flags. A2's rule ("an optional guard is the guard the next verb forgets") argues
for making it required; the counter is that `build` legitimately has no records, so a required
argument would be `prior=[]` at every call site, which is a parameter nobody reads. Recorded
because it is a real trade and the next person may disagree.

### A70 — publish certifying an unchecked `main.nf`

| date | guard | what was reverted | what happened | verdict |
|---|---|---|---|---|
| 2026-08-13 | `test_publish_refuses_a_pipeline_with_no_emitted_record` | the `MD0222` branch short-circuited with `if False and …` | **FAILED** — publish certified the bogus `main.nf` at exit 0, as round four did | live |
| 2026-08-13 | end-to-end, the audit's own attack | nothing — run against the *fixed* tree | `mendel publish` exit **2**, `MD0222`; round four's run was `gate preview: PASS`, exit 0 | fix confirmed |
| 2026-08-13 | `test_emit_still_works_on_a_pipeline_with_no_emitted_record` | (over-refusal guard) | passes — `emit` restamps the record | live |
| 2026-08-13 | `test_upgrade_reports_a_missing_emitted_record_rather_than_refusing` | (scope guard) | passes — `upgrade` reports, does not refuse | live |

**The last two rows are the point of the task, not padding.** A refusal on the wrong verb is its
own defect: refusing in `emit` would leave an archived pipeline with no way forward at all, since
`emit` is the *cure* — it regenerates the files and restamps `emitted:`, after which `MD0213` and
`MD0214` mean something again.

**`upgrade` was left alone after reading the test that broke.** The first version of this fix put
`MD0222` on every verb sharing `_refuse_a_divergent_directory`, and
`test_a_pipeline_predating_the_record_says_so_rather_than_claiming_identity` failed. That test is
not an obstacle — it documents `upgrade` already answering this honestly, printing "predates the
emitted-artifact record" and never "byte-identical". The distinction that decides it is what each
verb *does* with the answer: `upgrade` produces a report a person reads, and `publish` stamps a
verdict onto the artifact itself. Only one is a claim about files nobody checked, and only one has
no undo. The scope test above exists so that asymmetry stays a decision rather than becoming an
oversight somebody "fixes" later.

**What A70 was not:** the reviewer was also asked whether A50's build-time conformance relocation
holds. It does — `build`, `upgrade` and `profile` all run `conformance.check` unconditionally
before emitting, and no genuinely-built pipeline reaches publish with unchecked contracts. A70 is
`main.nf` ↔ `pipeline.yml` correspondence, a different question, and A50 is not reopened.

## Plan 1.13 — closing the design audit's correctness findings

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-14 | `test_join.py::test_by_sample_emits_join` (A92) | `if arg.join is Join.BY_SAMPLE:` in `emit._argument`, so both branches combine | failed | `assert '.join(' in 'SAMTOOLS_SORT.out.bam.combine(ch_annotation_gtf.map { it[1] })'` — names the expression it got |
| 2026-08-14 | `test_audit_regressions.py::test_a125_…` | `tied = [c for c in ordered if rank(c)[:2] == best[:2]]` → `tied = ordered` | failed | `At index 0 diff: 'nf-core/hisat2/align@2.2.2' != 'nf-core/minimap2/align@2.28.0'` — names the contract that should not have been offered |
| 2026-08-14 | `test_audit_regressions.py::test_a126_…` ×2 | `ProducerAsked.key()` back to `f"{node_id}.{subject}"` | both failed | `assert ['minimap2_al...lignment.bam'] == ['producer:alignment.bam']`, and the legacy record stopped replaying |
| 2026-08-14 | `test_audit_regressions.py::test_a118_…` | `_computed_over(...)` → `None` in `_validate` | failed | `DID NOT RAISE RuleValidationError` — and the two negatives kept passing, which is the half that matters |
| 2026-08-14 | `test_purity.py` (unplanned) | nothing — `import re` was added to `mendel-resolver` for MD0300 | **failed unprompted** | `rules.py imports re, which is not on this package's allowlist` |

| 2026-08-14 | `test_egress.py::test_every_tier_four_question_can_actually_cross_the_door` | `candidates: list[CandidateRef]` → `list[ContractId]` | failed | `Input should be a valid string … input_value=None` |

**A129's revert is the clearest single result in this table, because of what did *not* fail.**
With the defect restored, both tests ran:

```
test_every_ambiguity_field_can_cross_the_door               PASSED
test_every_tier_four_question_can_actually_cross_the_door   FAILED
```

The pre-existing test compares field *names*, and names were never the problem — every field had
somewhere to go while two of the three question kinds could not get through on their **values**.
That is the shape A14 is about: a guard that cannot fail for the defect it appears to cover. Both
are kept. The name test catches a *new* field with nowhere to land, which is the quiet half of
A32 and still worth having; the new one catches a payload that cannot be built.

**`test_purity.py` failed without being reverted, which is the strongest evidence in this
table.** Nobody set out to test it: Task 4 needed `re` for `_computed_over`, and the allowlist
caught the addition on the next `make verify` and named the file and the module. That is a guard
demonstrating it is live in the course of ordinary work rather than under a staged revert — the
distinction A14 is about. The widening was then argued for in a comment beside the entry rather
than slipped in, which is what the allowlist exists to force.

**The A92 guard has two halves and only one of them is a revert.** The emitter half is above. The
other half is `test_two_samples_join_pairwise_and_combine_cross_products`, which runs Nextflow on
two samples and asserts `join` gives 2 correctly-paired outputs while `combine` gives 4 — it
carries the wrong branch as a parametrised case *on purpose*, so the two are proven to differ
rather than merely asserted to. That is not a revert-and-watch; it is the failing observation
itself, kept. It runs in 6s with no Docker, because the process it builds has no container.

## Plan 1.14 — the explanation

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-14 | `test_upgrade.py::test_a_pipeline_written_before_a_schema_change_…` | `predates_schema` branch in `cli._check_directory` → `if False:` | failed | `assert "MD0213" not in err` — names the file it claimed was edited |
| 2026-08-14 | `pipeline_file.is_stale`'s `predates_schema` short-circuit | removed | **nothing failed — the guard was inert** | see below |
| 2026-08-14 | `test_upgrade.py::test_emit_does_not_call_a_schema_change_an_edit_either` | the same short-circuit, once the test existed | failed | `assert 'MD0213' not in '5 modules, …enerating.'` |

**An inert guard, found in code written the same hour, which is the whole of A14 in one row.**
Task 0 put the schema check in two places: `cli`'s `upgrade` branch and `pipeline_file.is_stale`.
Reverting the `is_stale` half changed nothing — `upgrade` returns at the `cli` branch and never
reaches it — so that half was protecting the `emit` verb, which nothing tested. Without it an
archived pipeline would be told it had been edited every time somebody regenerated it, **by the
one verb whose job is to cure exactly that**.

The lesson is not that the code was wrong; it was right and untested. It is that *writing* a
guard and *watching it fail* are different acts, and only the second one tells you which of them
you actually wrote. `test_emit_does_not_call_a_schema_change_an_edit_either` is the missing half,
and the row above it is kept as the record that it was missing.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-14 | `test_pipeline_file.py::test_editing_a_value_and_leaving_its_reason_is_refused` (A104) | `for_value=value.value` in `_why` | failed | `assert code != 0` — emit accepted the edit again |
| 2026-08-14 | `test_publish.py::test_publish_refuses_to_certify_a_value_whose_reason_is_false` | the same line | failed | publish certified it at exit 0, which is A104 exactly |
| 2026-08-14 | `test_pipeline_file.py::test_emit_clears_the_gate_verdict_when_the_file_was_edited` | nothing — a walrus named `stale` shadowed the `MD0213` boolean | **failed unprompted** | `assert 'lint' is None` |

**The third row is not a revert either, and it is the useful one.** Writing `MD0223` as
`if stale := stale_reasons(pipeline)` shadowed a boolean read twelve lines below to decide
whether a `publish`ed gate verdict survives an edit — so an edited pipeline kept its
certification. Nobody staged that; an existing A47 guard caught it on the first `make verify`
after the change. Two unprompted catches in two plans (`test_purity.py` in 1.13, this in 1.14),
both from guards written for something else, is the argument for running the *whole* gate rather
than the tests you think you touched.
| 2026-08-14 | `test_runnable.py::test_an_asserted_fact_and_a_measured_one_are_distinguishable` (A80) | the asserted branch in `_meta_entry` reworded to `"measured"` | failed | `assert 'goal' in 'measured; signal et al. 2022 …'` — the artifact claiming a profiling run that never happened |
| 2026-08-14 | `test_upgrade.py` ×3 + `test_pipeline_file.py::test_a_schema_change_…` | nothing — `MetaEntry.why` was made required | **failed unprompted** | the committed v1 fixture stopped parsing, which is a required field breaking archived pipelines |

**A third unprompted catch, and this one came from a fixture rather than a guard.** Making
`MetaEntry.why` required is right for construction and wrong for *reading*: a document written
before the field existed cannot answer, and requiring it of one asserts that the provenance is
missing rather than that it was never recorded. The committed pre-1.13 pipeline caught that
within a minute of the change. The backfill says so in the file — *"provenance was not recorded:
this pipeline predates schema 2"* — and `test_a_v1_file_says_its_provenance_was_never_recorded`
pins the claim, because a migration that quietly invents a citation is worse than one that
refuses.

That fixture was committed an hour earlier for a different reason entirely (Task 0's digest
test). It has now caught a second, unrelated compatibility break. Committing it was the cheapest
thing in this plan.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-14 | `test_runnable.py::test_every_positional_literal_says_why_it_is_that_value` (A81) | `because:` on samtools/sort's `literal: bai` | failed | `a positional literal must say why it is that value … nf-core/samtools/sort@1.21.0 input 2 = 'bai'` |

**The guard found a third literal the audit missed.** A81 named two — `SAMTOOLS_SORT(…, 'bai')`
and `STAR_ALIGN(…, false)` — because those are what the *shipped spine* routes.
`nf-core/hisat2/align` has one too (`save_unaligned`), and it only appears in a pipeline when
the measured read length is under 70 bp. Written as a sweep over `registry.all()` rather than
over the spine, which is why it counted three where a reviewer reading a build counted two.

`Why.reason` is a `Line`, so YAML's `>` folded scalar broke the build on its trailing newline —
*"contains a control character. This text is written into a generated file"*. That is an
existing guard doing its job on prose nobody had tried to put there before; the contracts use
`>-`.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-14 | `test_runnable.py::test_the_ext_args_premise_survives_the_module_it_names` (A82) | STAR's `ext_args` back to the bare-string form | failed | `assert 'gzip' in 'declared by the contract with no stated reason'` |

**The revert degrades to a visible gap rather than to a wrong answer**, which is the half worth
recording. Dropping the premise does not restore the old sentence about TrimGalore; it produces
*"declared by the contract with no stated reason"* — greppable, honest, and obviously unfinished.
A compatibility path that invents a plausible reason would have passed this test and made the
artifact worse.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-14 | `test_audit_regressions.py::test_a79_…` | `because()` back to taking the block's `cite` | failed | `assert 'Dobin' not in 'rule producer_of:alignment.bam matched {'read_length': '< 70'}: Kim …; Dobin …'` |
| 2026-08-14 | `test_egress.py::test_free_text_lives_only_where_declared` | nothing — `axis_reason` was added to two payload-reachable models | **failed unprompted** | `Extra items in the left set: ('Why', 'axis_reason'), ('ResolvedValue', 'axis_reason')` |
| 2026-08-14 | `packages/mendel-resolver/tests/test_rules.py` ×8 + `test_resolve.py` | nothing — `MD0301` was added | **failed unprompted** | eleven fixtures had no `because` or `cite` at all |

**The egress guard made the free-text count something somebody had to argue for**, which is
exactly what invariant 14's literal list is for. Two fields were added, taking the count from
seven to nine — the fourth time it has moved, and the fourth time by a *refactor* rather than by
a new kind of string crossing: this is one field splitting in two, same author, same source,
same door. `CLAUDE.md`'s count was updated with the reasoning rather than the number alone,
since that sentence is the one the invariant itself admits drifts (A33).

**`MD0301` failed eleven fixtures on arrival**, and that is the check having real negatives
rather than a problem. Each was a minimal rule written before a justification was required; all
eleven now carry one. The one in `test_resolve.py` was more interesting — it asserted the
block's `because` appeared in the row's `reason`, which is precisely the conflation A79 is, so
the assertion moved to `axis_reason` rather than being deleted.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-14 | `test_audit_regressions.py::test_a76_…` | `from_layer=from_layer` on the tier-2 branch | failed | `tier 2 must say which layer documented it` / `assert None == 'acme-lab'` |
| 2026-08-14 | `test_audit_regressions.py::test_a128_…` | the `chosen.priority_because` fallback in `_choose`'s caller | failed | `assert 'nf-core/rnaseq' in ''` |

**Task 1 had already half-closed A76 without either of us noticing.** The finding is that a
value moving 0 → 30 produced a *byte-identical* `why:`; `Why.for_value` (Task 1) made the two
blocks differ before this task touched anything, so the `base.why != lab.why` assertion passed
on arrival. What was still broken is the part that matters to a reader: `from_layer: null` on a
value an overlay supplied, and a reason — `contract default for min_mqs` — that names the field
it is explaining rather than justifying it. Worth recording, because "the test passes" and "the
finding is closed" came apart here, and only writing the assertions separately showed it.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-14 | `test_audit_regressions.py::test_a91_a_positional_parameter_…` | the `from_setting` branch in `emit._argument` | failed | `STAR_ALIGN(…, ch_annotation_gtf, null)` — the answered value vanishing, which is what `MD0224` refuses |
| 2026-08-14 | `test_emit.py::test_every_via_member_emits_or_is_refused` (A38) | nothing — `Via.POSITIONAL` was added | **failed unprompted** | `emit.py handles {EXT, META, DIRECTIVE}; Via also has {POSITIONAL}` |
| 2026-08-14 | `test_audit_regressions.py::test_a_binding_with_no_declared_param_…` | nothing — `samtools/sort` gained a param | **failed unprompted** | `the fixture needs a param-less one` |

**A38's tripwire is the best-designed guard in this repository and it proved it here.** It exists
so that adding a `Via` member forces a decision — wire it into `emit.py` or refuse it at load,
never leave it recording a value that reaches no tool. Adding `POSITIONAL` failed it immediately,
before any of this task's own tests existed. Updating it was a deliberate edit with a stated
reason rather than a widening.

**And a fixture that guards its own assumption caught a second thing.** `test_a_binding_with_no_
declared_param_refuses_instead_of_vanishing` asserts *"the fixture needs a param-less one"*
before using `samtools/sort` — which stopped being param-less the moment `index_format` became
routable. Naming the requirement instead of assuming it turned a confusing downstream failure
into one line.

**`MD0108`'s new meta arm refused a test fixture on arrival**, which is the check having real
negatives: A38's `via: meta` test routed an invented `tag` that featureCounts never reads —
precisely the deadness the arm exists to catch, and precisely where A91 hid. The fixture now
routes `single_end`, a key the module does read, with a goal that supplies no `paired`
measurement so the key is free.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-14 | `test_upgrade.py::test_a77_…` and `::test_a111_…` | `_replayed_reason(record)` back to `record.reason` | both failed | the hand-written sentence replaced by *"selected the first of 1 candidates without judgement — please review"* under `source: human` |
| 2026-08-14 | `test_egress.py::test_free_text_lives_only_where_declared` | nothing — `override_reason` was added | **failed unprompted** | `('ParamDecision', 'override_reason')` |

**The tenth free-text field is the first that is not a refactor**, and the guard is what forced
that to be noticed and argued rather than absorbed. The nine before it are written by a contract
author, a rule author or the resolver; this one is written by *the person answering a tier-4
question*, in the artifact, after resolution — a new author at a new moment. The sentence in
`CLAUDE.md` claiming every increase had been a refactor was true when written and is now false,
so it was corrected rather than left to drift, which is A33's own lesson applied to A33's own
paragraph.

**Writing the test walked straight into A112**, before the task reached it. Setting
`why.source: human` by hand was refused by `MD0220` — whose message said *"set the decision's
human_override to the value"*, contradicting `pipeline-schema.md`'s *"it is not where you write
one"* two paragraphs above. The test could not be written correctly by following the diagnostic.
Both now say the same thing: edit `settings[].value` and the reason beside it, and leave `source`
alone.

---

## Plan 1.15 Task 0 — a contract declares the roles it fills (A119, A123)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-15 | `test_roles_through_the_loader.py::test_a_contract_naming_an_undeclared_role_stops_the_build` | the `roles.check(...)` loop in `layers.load()` | failed | `DID NOT RAISE UnknownRoleError` |
| 2026-08-15 | `test_roles.py` ×4 (core) | the same loop | **nothing failed** | see below — this is the row worth keeping |
| 2026-08-15 | `test_roles.py::test_a_role_name_is_snake_case_on_a_contract` | `AfterValidator(_role_name)` on `RoleName` | failed | `DID NOT RAISE ValidationError` for `Alignment`, `ribo-depletion`, `2pass`, `_hidden`, `trailing_` |
| 2026-08-15 | `test_roles.py::test_a_vocabulary_cannot_declare_a_role_no_contract_could_name` | the `_role_name` call in `RoleVocabulary.kind()`'s `parse` | failed | `DID NOT RAISE` for a vocabulary declaring `Ribo-Depletion` |
| 2026-08-15 | `layers.py::_every_file_is_claimed` (A26) | nothing — `registry/roles/` was added before the kind was wired in | **failed unprompted** | `registry layer … contains roles/roles.yml, which nothing reads` |

**Two inert guards were found in code written the same hour, and one guard caught the author.**

**The `roles.check` loop was protecting nothing.** `packages/comeni-core/tests/test_roles.py`
called `RoleVocabulary.check` directly — four green tests proving the function works and proving
nothing about whether anything *calls* it. Deleting the loop from `layers.load()` left all four
green. `test_roles_through_the_loader.py` exists for that reason and for no other: it loads a
real layer stack through the real loader, which is the only thing that can fail when the call
goes away. Same shape as Plan 1.9's three, and as A14 generally.

**The `RoleName` validator was also inert**, and chasing it found a defect rather than just a
missing test. `RoleVocabulary.kind()`'s `parse` returned bare strings, so a vocabulary could
declare `Ribo-Depletion` — which loads — while every contract naming it was refused by
`RoleName`. A declaration nothing can legally use: legal, silent, useless, and the same family
as A122's rule that can never fire. Validating both sides is the fix; the asymmetry was only
visible because the validator was being reverted.

**`_every_file_is_claimed` failed unprompted and was right.** `registry/roles/` was added before
`RoleVocabulary.kind()` was wired into `layers.load()`, so its file was hashed into the layer
digest and read by nothing — exactly A26. Its message also named the four kind directories as a
literal, which would have been wrong the moment a fifth existed, so it now derives them from
`DeclaredKind`. Same reasoning as invariant 14's *"the guard's roots come from `DOORS` rather
than from what happens to live in `egress.py`"*.

**One revert was invalid and is recorded as such.** The first attempt at removing the
vocabulary-side validation cut the file mid-block and produced a collection error rather than a
test failure. A guard that "fails" because the module will not import has not been watched — it
was redone with valid syntax, and the row above is the valid one.

## Plan 1.15 Task 1 — the premise layer (A108, A120)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-15 | `test_premises.py::test_an_asserted_fact_is_not_a_measured_one`, `…_a_human_override_is_evidence_of_the_same_quality_…`, `…_a_goal_declared_purpose_is_a_premise` | `origin=_BY_SOURCE[entry.source]` → always `PremiseOrigin.MEASURED` | **3 failed** | `assert <PremiseOrigin.MEASURED: 'measured'> is <PremiseOrigin.ASSERTED: 'asserted'>` |
| 2026-08-15 | `test_premises.py::test_nothing_may_declare_a_measurement_named_required_states` | the `_RESERVED in measurements.ids()` refusal | failed | `DID NOT RAISE PremiseError` |
| 2026-08-15 | `test_premises.py::test_required_states_is_present_and_empty_rather_than_absent` | writing the premise only when the goal named states | failed | `KeyError: 'required_states'` |
| 2026-08-15 | `tests/test_purity.py::test_pure_packages_import_nothing_impure` | nothing — `premises.py` imports `enum` | **failed unprompted** | `premises.py imports enum, which is not on this package's allowlist` |
| 2026-08-15 | `make types` (`tools/generate_types.py --check`) | nothing — `registry/measurements/purpose.yml` was added | **failed unprompted** | `profile.pyi is stale` |
| 2026-08-15 | `tests/test_registry_layer.py::test_the_layer_loads_from_its_new_home` | nothing — the same file | **failed unprompted** | `At index 2 diff: 'purpose' != 'read_length'` |

**The plan predicted the wrong outcome for its own guard, and the prediction was pessimistic.**
Step 5 said to collapse the provenance mapping, confirm the measured case still passes, and
confirm that *"no test fails — the asserted case has no guard yet, which is Task 8's."* Three
tests failed. That sentence was written against the four-test draft of this task; the corrected
version added the human-override and `purpose` cases, and each of them pins the asserted side
independently. **A stale prediction of inertness is the one kind that costs nothing to be wrong
about**, because the revert is run either way — which is the argument for running it rather than
reasoning about it, in the same shape as A14 itself.

**Two guards failed unprompted for the same one-line cause**, and the pair is the useful part:
`registry/measurements/purpose.yml` is *data*, and adding it broke a generated stub and a
literal list in a test. Neither is in `mendel-resolver`, and neither would have been found by
running the task's own test file. `make check` is what found them, which is the case for
running the whole gate on a change that looks confined to one package.

**`test_purity.py`'s allowlist did what its own comment asks of it.** `re` was added on
2026-08-14 with a written argument, and the comment beside it says the guard *"is supposed to
make an addition something somebody argues for"*. `enum` is the second such addition and got
the same treatment: `PremiseOrigin` is a closed vocabulary and every other one in this
repository is a `StrEnum`, so the alternative — bare string constants — would have made an
undeclared origin representable and would have cost `_BY_SOURCE` its totality. This is the first
time `mendel-resolver` has *declared* a vocabulary rather than read one from `comeni-core`,
which is why the entry was not already there.

**`tools/generate_types.py` had two line-wrapping forms and needed three.** `purpose`'s four
enum values make the return annotation 101 characters on a line of its own, so the fallback that
exists to keep the generated stub lint-clean produced a stub that failed `ruff check` — the
exact outcome its own comment names as the thing to avoid (*"a generated file that fails `ruff
check` is a generated file somebody edits by hand"*). Latent since the generator was written;
reachable only by declaring a measurement with long values. The third form wraps inside
`Literal[`, which has no length at which it stops working. **Shortening the declared values to
fit would have let a line limit edit the vocabulary**, which is why it was fixed in the tool.

**Task 0 residue, found by a test rather than by review.** `registry/registry.yml` still said
`kinds: [contracts, measurements, rules, vocabularies]` while `registry/roles/` sat beside it.
Nothing reads that field — `tests/test_registry_layer.py` pins it and nothing else — and that is
the point of it: it is the layer's account of itself to a stranger who opens the directory, and
a self-description that drifts is worse than none.

**`MD0302` shipped in Task 0 with no `diagnostics.yml` entry**, which the plan's own Global
Constraints require of every new code. It was invisible because `tests/test_diagnostics_registry.py`
validates codes passed to `Diagnostic(...)`, and `roles.py` raises a bare `ValueError` with the
code in the string — so the registry could not see it. Both `MD0302` and this task's `MD0303`
are declared now. The general case is issue #18, the half-declared error surface, and this is
one more instance of it: a code in an f-string is a code no registry knows about.

## Plan 1.15 Task 2 — a derived fact fills a gap and never overwrites (A122, R15)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-15 | `test_premises.py::test_a_derivation_never_overwrites_a_measurement` | `if derivation.fact in premises: continue` in `_derive` | **nothing failed** | — this is the row worth keeping |
| 2026-08-15 | `test_premises.py::test_a_derivation_whose_row_would_match_still_never_overwrites`, `…_never_overwrites_an_earlier_derivation_either` | the same line, after the guard was strengthened | **2 failed** | `assert 'reverse' == 'forward'` |
| 2026-08-15 | `test_premises.py::test_a_derivation_with_no_rows_is_refused` | the `if not self.rows` refusal on `Derivation` | failed | `DID NOT RAISE` |

**The never-overwrite guard was inert, and the plan predicted it would not be.** Step 5 said to
delete the line and *"confirm `test_a_derivation_fills_a_gap_and_never_overwrites` fails on the
second assertion with `'reverse' != 'forward'`"*. It does not, and the reason is in the fixture
rather than in the code: R15's row is `when: {strandedness: absent}`, so once `strandedness` is
measured **the row fails its own predicate** and the never-overwrite rule is never reached. The
test was passing for a reason unrelated to what it claimed to check, which is the definition of
the thing A14 is about.

The plan's fixture had the same shape, so this would have been missed by following the plan
exactly and reading carefully. **Only running the revert finds it** — the third time in two
plans that the revert has caught code written the same hour, after Plan 1.14 Task 0 and Plan 1.15
Task 0.

**The replacement conditions on a different fact from the one it derives**, so the row matches
and only the rule stands between a measurement and a default. A second test covers derivation
against derivation, where `absent` cannot mask the same way.

**The rule was also written narrower than the plan specified, deliberately.** The plan has
`if fact in measurements.ids() and fact in premises`, scoping never-overwrite to *declared
measurements* — spec §3.1's wording. Dropping the first clause makes it never-overwrite-anything,
so two derivations of the same new fact resolve first-wins rather than last-wins. Last-wins would
make the answer depend on which file `stack()` reached first, which is invariant 10. First-wins
is also what `ReplayResolver` already does with duplicate keys, so this is one convention rather
than a second one. Task 11 should refuse the duplicate at load; until it does, the resolution is
at least not order-dependent.

### Task 2b — the aggregate half (R19, spec §3.2), after the operator's call on representation

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-15 | `test_premises.py::test_an_aggregate_over_a_scalar_reduces_to_that_scalar` | the scalar branch of `_aggregate`'s `values` | failed | `KeyError: 'cohort_max_read_length'` |
| 2026-08-15 | `test_premises.py::test_a_list_is_refused_where_the_measurement_is_not_per_sample` | the `not measurement.per_sample` refusal in `check` | failed | `DID NOT RAISE` |
| 2026-08-15 | `test_premises.py::test_a_derivation_declaring_both_rows_and_an_aggregate_is_refused` | covered by Task 2's `_can_fire` revert | failed | `DID NOT RAISE` |

**A scalar reduces to itself, and that is a decision rather than a convenience.** A per-sample
measurement written as one value is the claim that the cohort is uniform, so its max, min and
mean are all that value. Without the branch, `cohort_max_read_length` exists for a three-sample
profile and vanishes for a one-sample one — **a fact that appears and disappears with the shape
of the input is a fact no rule can be written against**, and the rule would fail by silently
not firing rather than by any diagnostic.

**The stub generator was wrong before it was stale, which is the more expensive of the two.**
`tools/generate_types.py`'s own header says *"stale costs autocomplete, never correctness"*, and
that guarantee held only while every measurement was scalar. With `read_length` declared
`per_sample`, `--check` passed — the file was current — while the overload it contained said
`int | None` for a value the loader accepts as `list[int]`. `--check` cannot see that class of
error at all: it compares the generated file against itself. Fixed in `_returns`, and the
fallback overload and the `Measured` declaration in the header were wrong in the same way.

## Plan 1.15 Task 3 — one predicate evaluator, and a row's tier is its text (A121)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-15 | `test_predicates.py::test_a_row_testing_no_premise_positively_is_tier_2`, `…_present_earns_tier_3_and_absent_does_not` | `tier_of_row`'s `if expected != ABSENT` | **2 failed** | `assert <Tier.DATA_PROFILED: 3> is <Tier.CONVENTION: 2>` |
| 2026-08-15 | `test_predicates.py::test_an_unknown_predicate_is_refused_rather_than_ignored` | the `MD0305` raise, falling through to `return False` | failed | `DID NOT RAISE PredicateError` |
| 2026-08-15 | `test_predicates.py::test_a_comparison_against_a_cohort_is_refused_rather_than_raising_TypeError` | the `isinstance(actual, list)` refusal | failed | `TypeError` from `predicates.py:88` — which is the guard's own argument, printed |

**Revert C is the clearest evidence in this ledger of what a diagnostic buys.** Removing the
refusal does not make the comparison work; it makes it raise `TypeError: '>=' not supported
between instances of 'list' and 'int'` from inside the resolver, naming neither the rule nor the
fact nor the file. The guard exists to convert that into `MD0312`, which names the fact, says it
is a cohort of three values, and prints the `derives:` aggregate that would have been right.

**`present` and `absent` look like a pair and are not one**, and `tier_of_row` is where that
matters. `present` is a test on the data — something measured this — so a row conditioned on it
did tier-3 work. `absent` is a test on the *absence* of data, which is exactly the case with no
measurement behind it, so it is tier 2: value plus citation. Reverting the clause collapses both
into tier 3 and two tests catch it, which is the pair being genuinely two guards rather than one
written twice.

**`predicates.py` imports `Premise` under `TYPE_CHECKING` only.** `premises.build_premises` calls
`matches`, so a runtime import in the other direction is a cycle. Nothing in the evaluator reads
a premise beyond whether it exists and what its `value` is, so the annotation is the only thing
that needs the name — and stating that in the module docstring is what stops somebody
"fixing" the odd-looking import later.

**Task 2's inlined `_matches` is deleted rather than left beside this one.** Its own docstring
said Task 3 would replace it, and a second matcher that agrees today is the shape `_comparison`'s
docstring already warns about: *"two copies of this predicate is how a rule passes validation and
then fails to fire."*

## Plan 1.15 Task 4 — a decision names a role, and cannot collide (A119, A123, R20)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-15 | `test_roles_through_the_loader.py::test_the_shipped_registry_loads_with_every_contract_classified` (+2, +10 errors) | `roles: [alignment]` deleted from `star-align.yml` | **3 failed, 10 errored** | `these contracts fill no role: ['nf-core/star/align@1.11.0']`, and `MD0306` breaking every build |
| 2026-08-15 | `test_rules.py::test_two_decisions_for_one_target_in_one_file_is_MD0309` | the `target.key() in seen` check | failed | `DID NOT RAISE RuleValidationError` |
| 2026-08-15 | `test_rules.py::test_a_rule_for_a_parameter_no_contract_declares_will_not_load` | the `MD0308` declared-by-every-filler check | failed | `DID NOT RAISE` |
| 2026-08-15 | `test_rules.py::test_a_decision_on_a_role_nothing_fills_is_refused` | the `if not fillers` check | failed | `DID NOT RAISE` |

**Task 0's open row is closed, and by more than the test that was written for it.** The ledger
recorded *"`test_roles.py` ×4 — nothing failed"* against the `roles.check` loop, because those
four tests called the function directly. Deleting `roles:` from one contract now fails three
tests in the loader file **and errors ten more**, because the shipped `implementation: alignment`
rule names STAR and STAR no longer fills that role — `MD0306` refuses the whole build. A role
declaration went from a field nothing consulted to one the rule table depends on, which is what
made the guard real rather than the guard being rewritten.

**`MD0309` and `stack()`'s duplicate-key refusal are not redundant and neither can see the
other's case.** `MD0309` is per *file*, caught in `parse`, and its message can name the file and
the key. `stack()`'s is per *layer*, across files, and is the one mechanism shared by every kind
— which is root B's whole point and why a per-kind exception type was not reintroduced here. Two
tests, one for each, with the argument written into both docstrings.

**A fixture went inconsistent the hour the check landed**, and this is the good version of that
event. `test_a_role_declared_only_by_an_overlay_satisfies_a_base_contract` *replaced* STAR's
`alignment` role with `long_read_alignment` to prove an overlay-declared role loads. That fixture
was fine while nothing read the role and became a contradiction the moment the rule table did —
so the test failed for `MD0306` rather than for anything it was about. Adding the overlay role
beside the base one is the fix, and the comment beside it says why, because the next person to
edit that line will reach for the substitution again.

**The shipped rule migrated at Task 4 rather than Task 11**, which the plan did not anticipate.
`DecisionTarget` changes incompatibly here, so leaving `registry/rules/rnaseq.yml` in the old
format would put `make check` red for seven tasks — and the Global Constraints say `drift` is the
only gate that may be red, for exactly the reason A14 gives: a gate red for unexamined reasons
trains everybody to ignore it. Migrating one block now costs nothing and keeps that rule intact.

**`make verify`'s slow tests are what proved the migration.** `test_counts.py` runs the spine on
real data and asserts featureCounts got the strandedness that was measured — so a role-keyed
lookup that silently stopped finding the aligner rule would show up there and nowhere else in the
686 tests. It passed, which is the evidence that `implementation:alignment` routes what
`producer_of:alignment.bam` used to.

## Plan 1.15 Task 5 — a step can be absent, and a convention cannot block routing (§8.2)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-15 | `test_presence.py::test_removing_a_conventionally_required_state_still_routes` (+2) | `trimmed` moved back to `state_required` on `star-align.yml` | **3 failed** | `nothing produces fastq.reads with states ['trimmed']` — the finding itself, printed |
| 2026-08-15 | `test_presence.py` ×4 | the `absent_roles & set(c.roles)` filter in `route()` | **4 failed** | `TypeError`/`nf-core/trimgalore@0.6.10` still in the plan |
| 2026-08-15 | `test_presence.py::test_the_spine_still_inserts_trimming_when_no_rule_removes_it`, `test_spine_contracts.py::test_counts_matrix_is_reachable_from_raw_reads` | the conventional alternative in `InputPort.alternatives()` | **2 failed** | trimming absent from a pipeline no rule touched |
| 2026-08-15 | `test_presence.py::test_a_presence_absent_rule_removes_the_step_from_a_built_pipeline` | the `fired.value == "absent"` test in `resolve()` | failed | the step is still in `ir.nodes` |

**Revert A prints the finding.** `nothing produces fastq.reads with states ['trimmed']` is
exactly what a rule saying *"skip trimming"* produced before the split: not a shorter pipeline
but an unbuildable one. The guard's message and the audit finding are the same sentence, which is
the most useful thing a revert can produce.

**Revert C is the half that is easy to get wrong, and it fails loudly.** Removing the
*conventional* alternative from `alternatives()` does not merely stop the fallback — it deletes
trimming from every pipeline, including ones no rule touches, because the goal's raw `fastq.reads`
then satisfies the aligner directly and TrimGalore is never inserted. A conventional requirement
has to keep driving insertion, and `test_the_spine_still_inserts_trimming_when_no_rule_removes_it`
exists solely to pin that. It was written *before* the implementation for that reason, and the
revert confirms it is not decorative: it and the spine reachability test are the only two that
notice.

**The end-to-end test was added because the wiring was otherwise untested.** `presence_for` had
existed since Task 4 and nothing called it; `resolve()` calling it is a separate fact from the
method being correct. Four green tests over a role check no loader ran is exactly what Task 0
recorded, so the test goes through `resolve()` on a real layer stack with a real rule file.
Revert D — the one line in `resolve()` — fails it and nothing else, which is the point.

**`state_conventional_because`, not `state_required_because`.** The plan's file list names the
latter, and it would read as justifying `state_required` — the one field it is not about. The
distinction between the two fields is the entire content of §8.2, so a name that blurs them is
the wrong name. §4.7's rule applied to a field name rather than to a value.

**`presence: present` currently does nothing, deliberately and not silently.** It is the default
branch of a presence decision — *"absent below 50bp, otherwise present"* — where "present" means
leave routing alone, which is a real answer rather than a dead one. Forcing a step that routing
would not otherwise insert is a different feature, is spec §4.1's open half, and is carried.

## Plan 1.15 Task 6 — one decision may land on several tools (§4.2)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-15 | `test_rules.py::test_one_decision_lands_on_two_tools` (+2) | `Decision.targets()` returning `[self.decides[0]]` | **3 failed** | the effect set is missing `param:alignment:star_ignore_sjdbgtf` |
| 2026-08-15 | `test_rules.py::test_both_targets_of_one_decision_are_validated` | `_validate`'s loop cut to `targets()[:1]` | failed | `DID NOT RAISE` for a second target naming an unfilled role |
| 2026-08-15 | `test_rules.py::test_two_decisions_cannot_both_land_on_one_target_across_files` | `_no_target_is_decided_twice()` | failed | `DID NOT RAISE` |

**A revert was applied to the wrong call site and reported a false result.** The first attempt at
the middle row edited `for target in decision.targets():` with a one-occurrence string replace,
and that string appears **five times** in the file — it hit `_no_target_is_decided_twice`, not
`_validate`. The run failed one test, which looked like a plausible outcome, and the row would
have been recorded as evidence for a guard that had never been touched.

What caught it was that the failure was the *wrong* test: the reverted line was supposed to break
"both targets are validated" and instead broke "two decisions cannot land on one target", which
is a different guard's test. **A revert whose failure does not match its prediction has not been
watched** — the probe that followed printed the real exception and its origin and showed
`MD0306` still firing from the untouched loop. Recorded because the near-miss is the useful part:
this is the second time in this plan that an apparently sensible revert result was not what it
appeared to be, after Task 2's inert never-overwrite guard.

**The composite stacking key opens A119 again, and the third row is where it is closed.** A
multi-target decision replaces as a whole, so its `stack()` key is the whole set — which makes a
second decision naming only *one* of those targets a different key. It stacks happily beside it
and both fire on that target. `MD0309`'s per-file check cannot see it, because they are in
different files; `stack()`'s per-layer check cannot see it either, because to it they are two
different keys. `_no_target_is_decided_twice` runs after assembly, which is the only place both
are visible at once.

The composite key was kept rather than abandoned because half a replacement is the worse failure:
an overlay redeciding one of two targets would leave the base layer's other target in force under
a justification the overlay never wrote.

## Plan 1.15 Task 7 — a decision exits at the tier its evidence earned (A113, A76, A128)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-15 | `test_earned_tiers.py::test_a_tier_2_row_must_carry_a_citation` | the `MD0313` tier-2 citation rule | failed | `DID NOT RAISE RuleValidationError` |
| 2026-08-15 | `test_earned_tiers.py::test_only_one_candidate_is_not_a_forcing_constraint`, `test_pinning.py::…cannot_produce_what_was_asked` | the single-candidate branch back to `Tier.STRUCTURAL` | **2 failed** | `assert <Tier.STRUCTURAL: 1> is <Tier.CONVENTION: 2>` |
| 2026-08-15 | `test_earned_tiers.py::test_the_presence_of_a_forced_step_is_still_tier_1` | the consumer's `because` threaded into `_satisfy_port` | failed | `'alignment.bam' not in 'required by the pipeline'` |
| 2026-08-15 | `test_earned_tiers.py::test_a_step_the_goal_asked_for_says_so` | the goal loop's `because` | failed | `'the goal' not in 'required by the pipeline'` |
| 2026-08-15 | `test_earned_tiers.py::test_a_tier_states_its_own_review_level` etc. | `Why.review_level` returning `ReviewLevel.NONE` | **nothing failed** | — this is the row worth keeping |
| 2026-08-15 | `test_earned_tiers.py::test_the_artifact_states_the_review_level_beside_the_tier` | the same, after the guard was written | failed | `assert <ReviewLevel.NONE: 'none'> is <ReviewLevel.ADVISORY: 'advisory'>` |

**`Why.review_level` was inert in code written the same hour, for a reason worth naming.**
`ResolvedValue.review_level` has computed the same thing since Plan 1, so the test written for
Task 7 Step 5 — `assert selection.review_level is ADVISORY` — passed against a field that already
existed and said nothing about the new one. **The new field is on `Why`, which is the model
`pipeline.yml` is made of and the one a stranger opens**, and every test in the new file stayed
green when it was reverted.

The replacement builds a real `Pipeline` and reads `step.why.review_level` and
`step.presence.review_level`. This is the fourth inert guard this plan has found by reverting, and
the second where the reverted code and the test were written within an hour of each other.

**A113's split shows up in the artifact, which is where it was always going to matter.** The
sorter now reads:

```yaml
  why:
    tier: 2
    reason: uncontested — nothing else in this stack fills bam_sorting
    review_level: none
  presence:
    tier: 1
    reason: nf-core/subread/featurecounts@2.0.6 requires 'alignment.bam' here
```

Two questions that were one field, and the tier is what made the conflation visible: *"the only
contract that produces this"* claimed the inputs forced a choice, when what forced it was the
contents of the registry. Install a second sorter tomorrow and the same pipeline becomes a real
choice — which is the definition of a convention, not a structural constraint.

**`Step.presence`, not `Step.exists`.** The first name was a `Why` in a field that reads as a
boolean. The second matches `effect: presence` in the rule format, so the field a reader finds in
the artifact and the word they would write in a rule are the same word. `test_pipeline_totality`
is what forced the question — it keys on field *names*, so `exists` left `IRNode.presence` looking
uncarried.

**Three gates caught this task rather than one.** `test_pipeline_totality` found the missing home,
`test_a_schema_change_bumps_the_version` found the unbumped `SCHEMA_VERSION` (now 3), and
`test_a78_a_rule_row_that_justifies_nothing_is_refused` found that its own fixture had become a
`MD0313` case rather than an `MD0301` one — its `when: {}` row now exits at tier 2 and is refused
for a more specific reason. That last one is a fixture drifting under a new rule, which is the
same event Task 4 hit and is worth expecting once per task from here.

## Plan 1.15 Task 8 — a decision records the premise it rested on, version 3 (A108, A127)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-15 | `test_resolve.py::test_tier_3_rule_sets_value_and_marks_advisory` | `premise=pin.premise` on a resolved **param** | **nothing failed** | — see below |
| 2026-08-15 | the same, after the guard was written | the same line | failed | `assert [] == [('strandedness', 'reverse', <PremiseOrigin.ASSERTED>)]` |
| 2026-08-15 | `test_pipeline_file.py::…states_the_premise_value_not_the_predicate` (+2) | `reason_line`'s premise clause | **3 failed** | `'read_length is 150' not in 'rule implementation:alignment: STAR's seed-and-extend…'` |
| 2026-08-15 | `test_pipeline_file.py::…records_the_premise_it_rested_on` (+5) | `_premises_read` recording nothing | **6 failed** | `assert [] == [('read_length', 150)]` |
| 2026-08-15 | `test_pipeline_file.py::…records_the_premise_it_rested_on` (+3) | the origin hardcoded to `measured` | **4 failed** | `assert <PremiseOrigin.MEASURED> is <PremiseOrigin.ASSERTED>` |

**Two paths carry a premise and only one had a guard.** A selection's premise travels through
`RouteStep.selection_premise` in the router; a param's travels through `Pin.premise` in
`_resolve_param`. Every test written for this task read `star_align.why` — a *selection* — so
reverting the param line left all of them green. The two are different code paths reaching
different fields, and a task that adds both needs a guard on both.

**One revert was invalid and is recorded as such.** Hardcoding the origin to
`PremiseOrigin.MEASURED` referenced a name `rules.py` does not import, so the module failed to
import and 46 tests **errored**. A guard that "fails" because the module will not load has not
been watched — the same finding Task 0 recorded, now twice in one plan. Redone with a literal
`"measured"`, which pydantic coerces, and the corrected row is the one above.

**The plan's field shape is unrepresentable, and the guard said so in three sentences.**
`premise: dict[str, Any]` beside `premise_origin: dict[str, str]` was refused by
`tests/test_egress.py` as a mapping, as an `Any`, and as a bare `str` key — `Why` is reachable
from door 4, publication, the door with no undo. One `PremiseRecord` carrying id, value and
origin is the better shape regardless: two parallel mappings can disagree about their key sets
and nothing would notice.

**What the artifact says now**, which is the whole point of the task:

```yaml
  why:
    tier: 3
    reason: 'rule implementation:alignment where read_length is 150, asserted, not measured:
      STAR''s seed-and-extend search is built for long reads…'
    premise:
    - id: read_length
      value: 150
      origin: asserted
```

It said `matched {'read_length': '>= 70'}` — a Python dict repr embedded in YAML with doubled
quotes, reporting the **predicate** and never the value. A reader learned the rule tested `>= 70`
and never learned that `read_length` was 150, or that nothing had measured it. Both forms ship:
the sentence for a person, the records for `ProfilePolicy` (issue #2). Shipping only the mapping
would have repeated, one level up, the exact defect this plan exists to fix.

## Plan 1.15 Task 9 — completeness is checked against the declared domain (A124)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-15 | `test_rules.py::test_a_gap_in_an_ordered_domain_is_refused` (+2) | the `_check_exhaustive` call | **3 failed** | `DID NOT RAISE RuleValidationError` |
| 2026-08-15 | `test_rules.py::test_a_gap_in_an_ordered_domain_is_refused` | the interval comparison, always `None` | failed | `DID NOT RAISE` |
| 2026-08-15 | `test_rules.py::test_an_extensible_enum_still_needs_a_catch_all` | the `measurement.extensible` branch | failed | `DID NOT RAISE` |
| 2026-08-15 | `test_rules.py::test_an_enum_missing_a_value_is_refused` | the missing-values raise | failed | `DID NOT RAISE` |
| 2026-08-15 | `test_rules.py::test_rows_over_several_premises_are_not_checked_for_completeness` | `_sole_premise`'s `any(len(row.when) > 1 …)` clause | **nothing failed** | — the clause is unreachable |
| 2026-08-15 | the same test (+2) | `_sole_premise`'s `len(tested) != 1` guard | **3 failed** | `MD0311` refusing a legitimate two-premise table |

**An unreachable condition, found the same hour it was written.** `_sole_premise` read
`if len(tested) != 1 or any(len(row.when) > 1 for row in rows)`, and the second clause cannot be
true when the first is false: a row carrying two keys puts two facts in `tested`, so the length
check already catches it. Reverting it changed nothing. Deleted rather than kept as reassurance —
**an unreachable condition reads to the next person as a case somebody thought about**, which is
worse than its absence. Same shape as `stack()`'s `origin[key] != layer.index` in Plan 1.9, and
the fifth time this repository has found one by reverting.

The corrected revert, against the clause that does the work, refuses a legitimate two-premise
table and fails three tests — including one that exists only to pin that this is *out of scope*
rather than approximated.

**Six shipped fixtures were incomplete tables**, in four files. That is the largest fixture
consequence of any task in this plan, and it is the finding rather than an inconvenience: every
one of them was a rule that answered part of its premise's domain and demoted silently to tier 4
for the rest. `test_resolve.py`'s strandedness rule answered `reverse` and neither of the other
two declared values; three audit-regression fixtures tested `>= 70` with nothing below it.

**Completing them did not break the one test that needs a miss.**
`test_rule_miss_demotes_to_tier_4_and_flags` carries an *empty* profile, so every row fails its
own predicate whatever the table covers. A complete table and a miss are different things, which
is exactly the distinction `MD0311` exists to keep — and it was worth checking rather than
assuming, because a completeness check that made misses unreachable would have removed tier 4's
own test.

**The obvious fix would have been worse than the defect**, which is why the check reads the
declared domain rather than demanding a catch-all. A catch-all tests no premise positively, so it
earns tier 2 under `MD0313` — demanding one on every decision would have demoted the shipped
aligner rule's last branch from tier 3 to tier 2 and taken Kim et al. 2019 with it. A124 asking
for completeness and §6.1 asking for a premise are in tension, and the declared domain is what
resolves it.

## Plan 1.15 Task 10 — a param declares its domain, so a computed `then` is a type error (A118)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-15 | `test_rules.py::test_a_then_outside_the_params_domain_is_refused` (+1) | the `domain is not None` branch | **2 failed** | `DID NOT RAISE RuleValidationError` |
| 2026-08-15 | `test_rules.py::test_a_then_outside_a_declared_range_is_refused` | `ParamDomain.refuse`'s maximum check | failed | `DID NOT RAISE` |
| 2026-08-15 | `test_rules.py::test_a_computed_then_on_an_undeclared_param_is_still_refused` | `_computed_over`, as though a domain replaced it | failed | `DID NOT RAISE` |
| 2026-08-15 | `test_rules.py::test_two_implementations_disagreeing_about_a_domain_fall_back` | `_domain_of`'s unanimity check, taking the first | **nothing failed** | — no fixture had two disagreeing domains |
| 2026-08-15 | the same, after the guard was written | the same | failed | `MD0300` refusing a value legal for the other implementation |

**The unanimity branch had no fixture that could reach it**, which is the sixth inert guard this
plan has found by reverting. Two implementations of one role declaring *different* domains for
one parameter is the case `_domain_of` exists to handle, and nothing in the tree had two — so
`return first` passed everything. The replacement adds a second quantifier declaring
`strandedness` as `[yes, no, reverse]` where featureCounts declares it as `0..2`, which is a real
disagreement between two real tools rather than a contrived one.

Taking the first would decide which contract is right by **load order**, in the one place where
getting that wrong refuses a legitimate rule rather than merely reordering output. Falling back to
the heuristic refuses less and invents nothing. Refusing the disagreement outright would be
stronger, needs a code of its own, and is carried rather than smuggled in.

**`_computed_over` is kept, and the third row is why.** Most contracts declare no domain — one of
the five shipped params deliberately declares none, because the list of sequencing platforms
cannot be enumerated — so retiring the heuristic would trade it for nothing. The negative that
keeps it honest survives too: `paired` is a declared measurement, so a substring test would refuse
`paired-end`, a legitimate value killed by a check nobody could disable.

**A fixture's `then: 99` became illegal**, which is the check working on its own test suite:
featureCounts' `-s` takes 0, 1 or 2, and the row-order fixture had been using 99 as an arbitrary
sentinel. It reads better as 2-then-1 anyway, since the point is that the *first* matching row
wins.

**And an overlay fixture had one value in common with the base again.**
`test_a_higher_layer_replaces_a_whole_decision_block` was repaired in Task 9 to discriminate on
three distinct values; narrowing the domain to 0–2 collapsed `forward` back onto the base's value.
Rotated, so all three differ. Twice in two tasks for the same test, which is what a fixture
carrying its discriminator implicitly costs.

**YAML 1.1 parses bare `yes` and `no` as booleans**, and htseq-count's actual spelling of
strandedness is `yes`/`no`/`reverse`. The fixture failed with *"Input should be a valid string,
input_value=True"* until they were quoted — a real trap for a contract author, so the quoting
carries a comment rather than looking like a style choice.

## Plan 1.15 Task 11 — the corpus wired in, the format retired, drift green (A75, issue #36)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-15 | `test_rule_corpus.py::test_a_coded_refusal_tells_the_reader_how_to_read_it` (+1) | `_with_pointer` returning the message unchanged | **2 failed** | `'run: mendel explain MD0306' not in …` |
| 2026-08-15 | `test_rule_corpus.py::test_the_corpus_rule[R20]` | `EXPECTED["R20"]` set to a code nothing emits | failed | the expectation discriminates |
| 2026-08-15 | `test_rule_corpus.py::test_every_attempt_has_a_rewrite_…` (+1) | `rules/R11.yml` deleted | **2 failed** | a rewrite going missing is caught |
| 2026-08-15 | `test_rule_corpus.py::test_the_corpus_rule[R17]` | a rule file emptied to `version: 1` | **nothing failed** | — this is the row worth keeping |
| 2026-08-15 | the same, after the guard was rewritten | the same | failed | `R17 declares nothing, which is the dead-rule pathology itself` |

**A seventh inert guard, and it was in the test written to prove the format works.** The corpus
test asserted `loaded.rules.decisions or loaded.rules.derivations` — which the *shipped registry's
own rule* satisfies. Emptying a corpus rule file to `version: 1` left it green: the fixture
contributed nothing and the base layer answered on its behalf.

The first repair was also wrong. Counting entries and requiring the count to rise fails R01 and
R12, which legitimately **replace** the shipped `implementation:alignment` block — an overlay
replacing a base decision is invariant 11 working, not a defect. The assertion that holds is that
every key the rule *file* claims is in force **and the corpus layer is what decided it**, with the
keys read from the file rather than from the loader: asking the loader which keys it loaded and
then asserting it loaded them is a tautology.

**Two reverts that were not reverts.** Weakening `assert expected in str(caught.value)` to
`assert caught`, and `assert attempts == written` to `assert attempts or written`, both left every
test green — as they must, because weakening an assertion cannot fail unless what it asserts is
already false. **A revert has to break the subject, not the claim about it.** Redone against the
subject: a wrong expected code, and a deleted rewrite.

**And one attempted revert was rejected as invalid before it was recorded.** Renaming R01's role
consistently in both the rule and its target left the test green, and correctly: the property is
that the table agrees with the file, and a consistent rename keeps them agreeing. A revert that
does not contradict the property is not evidence about the guard.

**`check_registry_drift.py` could not see the fifth kind.** Its `KINDS` was the literal
`("contracts", "measurements", "rules", "vocabularies")`, so `roles/` was invisible — the check
would have reported no drift *because it was not looking*, with a green line to say so. Derived
from `DeclaredKind` now. **Third literal of this shape the repository has had to fix** in one
plan: `registry.yml:kinds` in Task 1, `_every_file_is_claimed`'s message in Task 0, and this.

**One edit landed in the wrong checkout.** The shell's working directory reset to the main
checkout after a `cd` into the registry repository, and the next edit went there. It was caught
by `make drift` reporting *"no drift: 27 shared files agree"* — impossible in the worktree, where
fifteen files differed — and reverted with `git checkout`. Recorded because the *symptom* was a
gate turning green, which is the one direction nobody investigates.

## Round four's carried findings, closed 2026-08-15 (issues #24–#36)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-15 | `test_purity.py::test_an_aliased_dynamic_importer_is_caught` | the alias resolution before matching `DYNAMIC_IMPORTERS` | failed | an aliased importer obtained `urllib` with the scan green |
| 2026-08-15 | `test_purity.py::test_a_stdlib_transport_is_banned` ×6 | the six added prefixes | **6 failed** | `logging.handlers`, `poplib`, `imaplib`, `socketserver`, `multiprocessing`, `wsgiref` |
| 2026-08-15 | `test_construction.py::test_an_assignment_alias_is_resolved` (+2) | the assignment/subclass/fixpoint arms of `_aliases_of` | **3 failed** | `_P = Pipeline` denoted the class without an import-as |
| 2026-08-15 | `test_purity.py::test_every_package_is_classified` | a package name removed from all three lists | failed | a package the file has never heard of is one it is not guarding |
| 2026-08-15 | `test_egress.py::test_an_enum_with_a_missing_hook_…` (+1) | the `_missing_` check | **2 failed** | an open vocabulary passed as a closed one |
| 2026-08-15 | `test_egress.py::test_every_publication_payload_model_is_frozen` | `frozen=True` on the publication graph | failed | `Emitted.files[0].digest` reassignable after review |
| 2026-08-15 | `test_egress.py::test_a_declared_id_alias_refuses_free_text` ×9 | each new `AfterValidator` | **9 failed** | a patient identifier as a `node_id`, notes as a `state` |
| 2026-08-15 | `test_pipeline_totality.py::test_every_carried_field_is_where_it_says` | `ModuleRef.digest` deleted | failed | **A68's own reproduction**, which used to be green |
| 2026-08-15 | `test_pipeline_file.py::test_a_pipeline_defect_blames_the_pipeline_file` (+1) | the `_PIPELINE_MODELS` branch in `_blame` | **2 failed** | a `steps:` defect reported as *"this goal is not valid"* |

**Two findings the fixes produced, both from adding a validator to something that never had one.**

`Measurement.describes` was annotated `MeasurementId` and holds a **type id** — `fastq.reads` —
and nothing noticed because neither alias validated anything. A64's validators failed on the
first load. **Two declared aliases that accept the same strings are two labels**, and a label on
the wrong kind of value is exactly what invariant 14's *"a declared ID alias"* was meant to rule
out.

`Displacement`'s keys have now been broken by **two** borrowed aliases. Its docstring already
recorded the first: `list[ContractId]` until root C gave that a validator, at which point it
refused the synthetic keys `test_layered.py` stacks. It became `Subject`, and A64 gave that one a
validator too. Twice is the argument for its own alias, so `AnyKey` says what is true of every
kind's key and nothing more — no whitespace, no control character, not empty.

**A66 is scoped to the door it is about, and the scoping is the finding.** "Every payload model
should be frozen" is right for door 4 and wrong for door 3: `RepairRequest.ir` is handed to a
model *so that the IR can change*, and invariant 5 says repair patches the IR and re-emits.
Freezing the IR broke 109 tests, which is the resolver saying the same thing less politely. The
publication graph is frozen; `BUILDERS` names the five that are not, and a sixth cannot join them
quietly.

**A68's second reproduction is acknowledged rather than closed**, and that is the honest outcome.
Deleting a field from a type `Pipeline` carries *verbatim* is invisible to a totality check by
construction — the field is defined once and read once, so removing it removes the question along
with the answer. What that probe tests is "did somebody mean to delete this", which the tests that
*read* the field are where to ask. The 60% figure it reports is now 0% of what this file claims to
cover, instead of 60% of what it appeared to.

**A62's `model_copy` entry was added and then removed.** It does build an instance without
re-validating, but it is an *instance* method, so `<ClassAlias>.model_copy` — the only shape this
scan matches — is not valid Python. An unreachable entry reads to the next person as a case
somebody covered. Same call as Plan 1.15 Task 9's `_sole_premise` clause, and a test pins the
removal so it cannot be re-added without reading why.

**A69 closed by becoming countable.** Its complaint was that the residue was tracked per *file* —
46 of 47 covered, reading as nearly done — when the condition is per *guard*. `make residue`
counts it per guard, derived from the ledger and the test files rather than asserted in prose,
which is the same move `DeclaredKind` made for the kind count. `CLAUDE.md` states the method and
deliberately does not state the number.

## Issues #38 and #39, closed 2026-08-15

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-15 | `test_premises.py::test_a_transform_computes_a_fact_from_a_measurement` (+3) | the `transform` branch in `_derive` | **4 failed** | the chain never runs |
| 2026-08-15 | `test_premises.py::test_a_transform_rounds_to_its_declared_kind` | the coercion to `kind` | failed | `15.79` where an integer was declared |
| 2026-08-15 | `test_premises.py::test_a_transform_over_a_cohort_reduces_it_first` | the `MD0314` refusal | failed | arithmetic over `[150, 100]` |
| 2026-08-15 | `test_measurement_vocabulary.py` ×3 | the check weakened rather than the data | **nothing failed** | — see below |
| 2026-08-15 | `test_measurement_vocabulary.py::…declares_whether_a_tool_can_produce_it` | `assertion_only` removed from `strandedness.yml` | failed | nothing produces `measurement.strandedness` |
| 2026-08-15 | `Measurement._assertion_only_says_why` | `assertion_only_because` removed from `purpose.yml` | failed | `MD0315`, at load |
| 2026-08-15 | `test_measurement_vocabulary.py::test_every_measurement_cites_something` | `cite` removed from `genome_length.yml` | failed | a claim about the world with no source |

**A revert has to break the subject, not the claim about it — and this is the second time in
one day.** The first attempt weakened `if not measurement.assertion_only and …` to `if False`
and everything stayed green, as it must: weakening an assertion cannot fail unless what it
asserts is already false. The subject of these guards is the **registry data**, so the reverts
that mean anything edit a `.yml`.

**What issue #38 predicted, measured.** Five of the six measurements the registry shipped
cannot be measured by anything in it — including `strandedness`, which becomes featureCounts'
`-s 2` and is this repository's own worked example of the tier-3 mechanism working. That is not
a defect in any of them; it is exactly what the `sealed` protection profile exists to act on,
and it was written down nowhere a reader would find it. Each now says *why*, in terms somebody
can act on: measurable-and-not-vendored is a contract away, and not-measurable-at-all is a
research question.

**The flag alone would not have been enough**, which is why the reason is required. A reader
cannot tell "no tool exists for this" from "the tool exists and nobody has vendored it", and
those are different amounts of work. §4.7's rule applied to a boolean.

**Issue #39's shape is the argument, not the feature.** A `transform` is a chain of *named
unary operations with a literal operand*, left to right. There is no parser, no precedence, and
no way to reference a second fact — which is the one thing a general expression language would
buy and the thing that turns a rule table into a program.
`docs/design/rule-tables-and-port-logic.md` §13.2 asked for arithmetic without reintroducing a
solver, and this satisfies both halves. R02 and R03 in the corpus are what it is for, and they
load now.

**`math` joined `mendel-resolver`'s purity allowlist**, the third such addition and argued the
same way. Every function in it is a pure number-to-number map, which is the strongest form that
argument takes anywhere on the list. The alternative — hand-rolling `log2` from
`int.bit_length()` — was rejected because it is only correct for integers and `genome_length / 2`
is not one; a wrong number reaching STAR's `--genomeSAindexNbases` is the class of defect A118
is about.

## Issue #41 Task 1 — five packages by lifecycle stage

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-16 | `test_construction.py::test_data_profile_is_constructed_in_one_place` | nothing — `measurement.py` moved to `declared/` | **failed unprompted** | the two permitted spellings in `MeasurementRegistry.profile` reported as violations |
| 2026-08-16 | `test_purity_runtime.py` ×2 | nothing — `ir.py` and `layered.py` moved | **failed unprompted** | `…/comeni_core/ir.py` does not exist; `layered.py did not execute under the armed hook` |
| 2026-08-16 | `test_generated_types.py::test_the_committed_stub_matches_the_declarations` | nothing — `profile.pyi` moved | **failed unprompted** | `profile.pyi is stale` |
| 2026-08-16 | `test_architecture.py::test_every_path_architecture_names_exists` | a named path pointed at `comeni_core/nowhere/` | failed | names the path that does not exist |
| 2026-08-16 | `test_architecture.py::test_the_five_packages_are_all_named` | `comeni_core/spell/` renamed in the document | failed | names the package the document stopped mentioning |

**A67's shape, live, in the first task that could produce it.** `test_construction.py` exempts
named spellings *by path*, and `MeasurementRegistry.profile()` — the one validating constructor
— is one of them. Moving `measurement.py` into `declared/` made the exemption match nothing, so
the guard fired on the code it exists to permit. **That direction is the lucky one**: the same
rename in `PIPELINE_READERS` would have made an exemption *cover nothing* and the scan would
have gone quiet, which is the failure A67 describes and the one nobody investigates.

Four guards failed unprompted for one cause, and none of them was found by reading. `make check`
found all four in one run, which is the argument for running the whole gate on a change that
looks confined to import lines.

**A plan defect, corrected on execution.** Task 1 Step 6 says "run everything, expect PASS" and
Task 5 was to repair these paths. A task cannot end green if a later task fixes what it breaks,
so the path repairs moved into Task 1 and Task 5 keeps the guard-of-the-guard and the deliberate
reverts. Recorded rather than silently reordered.

**Ruff reordered a generated file.** `profile.pyi`'s imports came out unsorted after the
rewrite, and fixing the *file* would have been undone by the next `generate_types.py` run —
`make types` and `make lint` would have disagreed forever, each correct. Fixed in the
generator's header instead.

## Issue #41 Task 2 — `pipeline.py` was doing three jobs

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-16 | `test_construction.py::test_pipeline_is_constructed_in_one_place` | nothing — `Pipeline.of`'s body moved to `materialise.of` | **failed unprompted** | `these construct one directly: …/materialise.py:83` |
| 2026-08-16 | the same | `materialise.py` removed from `PIPELINE_ALLOWED` | failed | the same message |
| 2026-08-16 | `test_construction.py::test_the_only_caller_of_materialise_of_is_pipeline_of` | `from comeni_core.artifact import materialise` added to `pipeline_file.py` | failed | names the file that reached past `Pipeline.of` |

**The guard caught the split within the hour, which is the guard working.** Moving `Pipeline.of`'s
body out of the class's own module put the `Pipeline(...)` call outside `PIPELINE_ALLOWED`, and
the scan said so immediately rather than after the artifact had been wrong for a plan.

**The exemption is the file, not a spelling — and that moves the question rather than answering
it.** `materialise.py` *is* the materialisation, so exempting one spelling in it would be
pretending it is a reader that happens to need a constructor. What the file exemption gives up is
the assurance that nothing else reaches `materialise.of` and skips `Pipeline.of` entirely, so a
second guard holds that: the only importer of `materialise` may be `pipeline.py`.

**That second guard's first version was prose-matching and named three innocent files.** It
searched the file text for `materialise` and found `load.py`, `contract.py` and a package
`__init__` that mention materialisation in a *docstring*. A guard whose output is mostly prose is
a guard people stop reading, so it parses imports now. Recorded because the failing-first version
looked plausible — three plausible names is exactly how a bad guard survives review.

**`_no_flags_why` went to `materialise.py` and came back.** It is a *model default* —
`Step.ext_args` calls it in a `default_factory` — so it belongs with the model, and ruff's
`F821` said so before any test ran. The line between "builds a model" and "is part of a model's
declaration" is not where the section headings suggest.

## Issue #41 Task 3 — `rules.py` splits into format, table and validate

No guard failed and none was reverted, which is the honest entry: this is a **package
boundary** change and `rules/__init__.py` re-exports every name the nineteen importers use, so
nothing outside the package could observe it. The evidence is the whole suite passing with zero
callers edited, plus the three digests unmoved.

**Two constants moved between the split modules, and ruff found both before any test ran.**
`_GOAL_FACTS` went to `format.py` because both `table.check_premise_names` and
`validate._check_when` read it and it is part of what a `when` may name; `_ORDERED` went to
`validate.py` because only the validator asks whether a comparison is meaningful over a kind.
Neither placement was in the plan, and `F821` is what made the question concrete.

**`_comparison` and `_computed_over` are re-exported as `X as X` and left out of `__all__`.**
They are private and two test files reach them — `test_rules.py` for the comparison predicate,
`test_audit_regressions.py` for A118's computed-`then` check. The redundant alias tells ruff the
import is deliberate; the absence from `__all__` says it is still not public. Inventing public
names for them to satisfy a linter would have been the linter designing the interface.

## Issue #41 Task 4 — `cli.py` splits by what a verb does to a pipeline

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-16 | `test_conformance_cli.py` ×2, `test_end_to_end.py::test_output_is_identical_across_hash_seeds` | nothing — `cli` became a package | **failed unprompted** | `'mendel_compiler.cli' is a package and cannot be directly executed` |
| 2026-08-16 | `test_publish.py` ×2, `test_pipeline_file.py`, `test_audit_regressions.py` ×2 | nothing — `run_gate`'s callers moved | **failed unprompted** | the gate ran for real; `assert 0 == 1` |

**Two consequences the oracle could not have caught, and both are worth naming.**

**A package is not executable with `-m`.** Four tests run `python -m mendel_compiler.cli` — one
needs a subprocess because it sets `PYTHONHASHSEED`, the others want the real exit code — and
`cli/__main__.py` is what restores that. The console script in `pyproject.toml` points at `main`
directly and never reaches it, so **the entry point everybody actually uses was fine the whole
time**. A refactor can break an interface only the tests use, and that is not a reason to
dismiss it: `-m` is a documented way to run a Python package and something relied on it.

**Splitting a module moves the seam a test patches.** `monkeypatch.setattr(cli, "run_gate", …)`
patched a name nothing reads any more — `run_gate` is looked up in the module that *calls* it.
That is `CLAUDE.md`'s own gotcha arriving from the other side: *"import modules, not symbols,
where tests monkeypatch"* is advice to the code, and this is what it costs the test when the
module the code lives in moves.

**And one test needed two patches where one had done.** `test_a4_a_failed_gate_publishes_nothing`
builds and then publishes, and those verbs are now in different modules — `resolve_verbs` runs
the gate at the end of a build, `artifact_verbs` runs it when certifying a directory that
already exists. One `setattr` covered both while they shared a file, which meant **nothing
recorded that the gate is invoked from two places.** The split made a fact about the code visible
in a test that had been silently averaging over it.

## Issue #41 Task 5 — a guard that names a path must name one that exists

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-16 | `test_construction.py::test_every_exempted_path_names_a_file_that_exists` | an `ALLOWED` key pointed at the pre-move path | **2 failed** | names the path that exempts nothing, *and* the guard it stopped exempting |
| 2026-08-16 | the same | a `PIPELINE_READERS` key misspelled | **2 failed** | the same pair |
| 2026-08-16 | `test_purity.py::test_the_attribute_exemption_names_a_file_that_exists` | `ATTRIBUTE_EXEMPT_PATH` pointed at a path `yaml_strict.py` does not have | **3 failed** | the exemption covers nothing, and `yaml_strict.py` fails the rule it exists to satisfy |
| 2026-08-16 | `test_purity_runtime.py::test_every_required_frame_path_names_a_file_that_exists` | a required frame path pointed at the pre-move path | failed | *"requires files that do not exist, so it can only fail"* |

**Every one of the four failed *two* tests, and that pairing is the point.** The new guard names
the broken key; the old guard fails for a reason that reads like something else entirely. Before
Task 5 only the second half existed, so an operator would have seen
`test_pipeline_is_constructed_in_one_place` fail on code that has been correct for months and
gone looking in the wrong file.

**The runtime one is the exception, and it is the dangerous shape.** A required frame path that
names nothing makes the assertion **unsatisfiable** rather than unmet — it fails for a reason
that has nothing to do with coverage, so the message *"the watched region has narrowed"* is
false, and a reader debugging it is debugging the wrong thing. Its new guard is what says the
real reason.

**A67 is now closed in both directions.** Task 1 hit it live in the safe direction — an exemption
stopped matching and a guard fired on permitted code, which somebody notices. These four cover
the other direction, where an exemption covers nothing, the scan quietly finds less to check, and
the gate goes green faster.

## Issue #41 Task 6 — the working notes leave `docs/`, and links are checked

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-16 | `make links` | a link in `docs/README.md` pointed at `../notes-nowhere/` | failed, exit 2 | `docs/README.md -> ../notes-nowhere/` |
| 2026-08-16 | `test_architecture.py::test_no_document_or_tool_still_says_docs_internal` | `guard_residue.py`'s ledger path put back to `docs/internal` | failed | names the tool |
| 2026-08-16 | `test_architecture.py::test_no_document_or_tool_still_says_docs_internal` | a link in `docs/README.md` put back to `docs/internal/` | failed | names the document |
| 2026-08-16 | `test_architecture.py::test_no_document_or_tool_still_says_docs_internal` | `scanned = ()` — the roots emptied | **passed, then failed** | see below |
| 2026-08-16 | the same | a `docs/` link put back to `docs/internal` | failed | names the document |
| 2026-08-16 | the same | its skip filter put back to `set(path.parts)` | **passed** | — the proof it was inert |

**The new guard was inert when written, and the last row is how that was established.** Its skip
filter read `{".venv", ".git", ".worktrees", …} & set(path.parts)`, and **this repository's plans
are executed in `.worktrees/<name>/`** — so every path contained `.worktrees` and the scan
skipped the entire repository. It reported zero and passed, *including on the file that holds the
string it searches for*.

That is the same defect as `make drift`'s `REGISTRY ?= ../comeni-registry`, which resolved to
`.worktrees/comeni-registry` and printed "skipped": **a check written against the repository root
is a check that does nothing in the one place `CLAUDE.md` requires the work to happen.** Twice
now, in two plans, from two different authors of the same mistake. Skipping is by position under
`root` rather than by `path.parts`.

**And a tool's stale path survived the move with nothing to catch it.**
`tools/guard_residue.py` built its ledger path from segments — `ROOT / "docs" / "internal" /
"audits"` — which a `docs/internal/` text substitution cannot see, and `make residue` is not a
gate. The test above covers both spellings for that reason.

**`make links` was written and run *before* the move**, which is what makes its six-link report
afterwards attributable. A checker introduced after a repair can only confirm the repair somebody
already believed in.

**The guard scans named roots and asserts it reached them, because the first version could be
switched off by emptying one tuple.** It scanned everything under `root` and filtered `notes/`
out by exemption; setting `scanned = ()` — or, before that, any filter that happened to match —
left a scan of zero files reporting zero findings and passing. `assert len(paths) > 100` is what
makes the empty scan loud, and reverting the roots now fails with *"the scan reached only 7
files; it is not scanning"* rather than green.

**`notes/` is not scanned at all**, which is a scope decision rather than an exemption pile: the
record legitimately names things that no longer exist, and the row directly above this paragraph
says `docs/internal` correctly and for ever. Same reasoning as `make links`, which does not
check `notes/` either. Three files were exempted individually before this; two of them were the
record doing its job, and only `test_architecture.py` — which holds the string it searches for —
is a genuine exception.

| 2026-08-16 | `make docs` (`generate_diagnostics_doc.py --check`) | a heading hand-edited in `docs/reference/diagnostics.md` | failed | *"is stale — run: …"* |

**The edit was to the header, which the previous version could not have seen.** Until Task 7 the
generator spliced a table between `BEGIN`/`END` markers inside `docs/reference/cli.md`, and
`rendered()` read the surrounding text back out of the file it was about to compare against — so
everything outside the markers was equal to itself by construction. A hand-edited heading, band
table or explanatory paragraph was preserved and reported fresh. The whole page is generated now,
and the row above is that difference watched.

| 2026-08-16 | `test_a4_publishing_records_the_gate_that_actually_ran` | the `artifact_verbs` patch removed, with `nextflow` shadowed by a stub that exits 127 | failed | `assert 1 == 0` |

**This one was green locally for the wrong reason, and CI is what said so.** The `cli.py` split
moved `publish`'s gate call into `artifact_verbs`, and the test went on patching only
`resolve_verbs` — so `publish` ran the *real* gate. On a developer machine `nextflow` is on PATH
and the real gate passes, so `make check` was green; on CI it is not installed and the gate failed.
The sibling `test_a4_a_failed_gate_publishes_nothing` had already needed both patches, which is
what should have prompted checking this one.

**The revert above was watched under the CI condition rather than the local one**, by shadowing
`nextflow` with a stub that always exits non-zero. Running the whole fast suite that way found no
other test relying on a real Nextflow — the two in `test_gates.py` that fail under the stub are
correctly `skipif`-guarded and skip on CI, so the stub finding them is an artefact of
`shutil.which` seeing a file rather than a defect.

**The general shape, for the third time in this plan:** a check can pass because of something
about the machine it ran on. A67 is the version where a rename disables a guard; this is the
version where an installed tool does. `make check` being green is evidence about one environment.

## Issue #46 — the layer digest, after `registry/` became a submodule

| date | guard | reverted | result | message |
|---|---|---|---|---|
| 2026-08-16 | `test_digest.py::test_a_layer_digests_what_it_declares_and_not_what_git_leaves_beside_it` | `declared_entries` back to `path.rglob("*")` | failed | two digests differ |
| 2026-08-16 | `test_digest.py::test_a_symlinked_directory_is_refused_too` | the `root.is_symlink()` branch disabled | failed | no `ValueError` raised |
| 2026-08-16 | `test_digest.py::test_the_allowlist_did_not_make_the_digest_constant` | `registry.yml` dropped from the allowlist | failed | two layers with different manifests digest alike |

**The defect these were written for was found by comparing artifacts, not by a test.** Adding the
submodule put three entries beside the declared kinds — `LICENSE`, `README.md`, and a `.git`
*file* reading `gitdir: ../../../.git/worktrees/issues-43-46/modules/registry`. That path names
the worktree and the checkout location, so `digest_of_directory` — which walked `rglob("*")` —
made the **layer digest machine-dependent**. Two clones of the same pinned commit would pin
different digests, and `pipeline.yml` would record whichever machine ran the build.

**`make verify` was green the whole time**: 814 fast, 5 slow, 73 guards, no drift. Nothing in the
repository compares a digest across machines, and nothing compared `pipeline.yml` before and
after a change that was supposed to be a pure relocation. What caught it was building the spine
on both `main` and the branch and diffing the two artifacts — the same technique
`tools/refactor_oracle.py` used for issue #41, applied by hand a day after that tool was deleted.

**The closing check is stronger than the guards above**, and is worth repeating for any change
that claims to be a relocation: `pipeline.yml` built from the submodule is now **byte-identical**
to `pipeline.yml` built on `main`, layer digest included.

**The remedy is an allowlist, and the third row is why it needs its own guard.** Naming what a
layer *is* — `DeclaredKind` plus `registry.yml` — rather than listing what to skip means the next
thing a layer repository carries is covered without an edit. The failure mode of an allowlist is
that it covers too little and the digest quietly becomes constant, which is what row three
watches.

**One narrowing, recorded rather than absorbed:** a symlink outside a declared kind is no longer
refused. Nothing loads it and nothing digests it, so it cannot reroute a pipeline or move a
digest; A9's exploit was a symlinked *contract*, which lives under `contracts/` and is still
refused at both sites. A symlinked *kind directory* is still refused, and row two exists because
`is_dir()` follows a link — the allowlist written after A9 would otherwise have reintroduced it.

## Issue #46 — an unchecked-out submodule

| date | guard | reverted | result | message |
|---|---|---|---|---|
| 2026-08-16 | `test_registry_submodule.py::test_an_empty_layer_directory_names_the_submodule` | the refusal in `layers.load()` removed | failed | no `ValueError` raised |
| 2026-08-16 | `test_registry_submodule.py::test_a_layer_with_one_kind_is_not_mistaken_for_an_empty_one` | `any(` → `all(` | failed | a one-kind overlay refused as empty |
| 2026-08-16 | `test_registry_submodule.py::test_the_message_counts_the_kinds_rather_than_asserting_a_number` | the refusal removed | failed | no message to count in |
| 2026-08-16 | `make check`'s `registry-present` | `registry/` moved aside and replaced with an empty directory | **failed, in under a second** | the message below |

```
registry/ holds no registry data — it is a git submodule and was not checked out.

    git submodule update --init

'git clone --recurse-submodules' avoids this. See docs/guides/contributing.md.
```

**The last row is the one that mattered, and it is the hardest kind of state to test: one that
only ever occurs on somebody else's machine.** A contributor cloning without
`--recurse-submodules` gets a `registry/` that exists and is empty, so every path check passes
and the failure surfaces thirty-three times as missing contracts. The state was produced here by
hand — `mv registry /tmp/... && mkdir registry` — because otherwise the message would ship
unread, which is exactly A14's finding in its purest form.

**Two sites, one sentence.** `layers.load()` catches a direct `mendel build`; the Makefile
prerequisite catches `make check`, which is a contributor's first command and would otherwise
spend seventy seconds arriving at the wrong diagnosis.

**`any`, not `all`, and the second row is why that needs a guard.** An overlay carrying three
contracts and nothing else is the normal private-layer case; `all` would refuse every real
overlay while passing every test written against the public base, which has all five kinds.

| 2026-08-16 | `test_architecture.py::test_every_documented_clone_command_gets_the_submodule` | `--recurse-submodules` removed from README's quickstart | failed | names the file and line |

**It failed on its first run, before anything was reverted, and that is the point.** Issue #46's
prose was updated by hand and by grep, and two `git clone` lines survived both —
`docs/guides/contributing.md` and, worse, `docs/guides/getting-started.md`, which is the first
thing a stranger reads. Each would have handed a new user an empty `registry/`.

A guard that finds real offenders the moment it is written is a guard that was needed. Hand-fixing
prose finds the instances you thought of; the sentence a reader actually follows is elsewhere.

## A36 — `_FILE`'s domain separation, made checkable (2026-08-16)

| date | guard | reverted | result | message |
|---|---|---|---|---|
| 2026-08-16 | `test_digest.py::test_the_file_tag_separates_entry_kinds` | `_FILE = b""` | failed | *"the tag is empty, so it separates nothing (A36)"* |

**This is the assertion A36 said did not exist.** Round two set `_FILE` to `b""` and ran the whole
suite: 436 passed. A line that cannot be wrong reads exactly like a line that is untested, and
that is A14's thesis stated about one byte.

**The audit's option 1 — delete the tag — was priced out rather than argued down.** It said
changing `_FILE` is *"free today and expensive after the first lockfile a stranger holds"*.
`comeni-registry` is now published and tagged `v0.2.0`, and a layer digest is what a
`pipeline.yml` pins, so deleting the tag would move every layer digest in every existing artifact.
Option 3 — make the claim checkable — moves nothing, and is the only option that changes the tag's
status from asserted to tested.

**The second entry kind is invented in the test, not in the code.** Adding one to `digest.py` to
justify the separator would be building a feature to test a byte.

## Issue #49 — the loading stage refuses with a code (2026-08-16)

| date | guard | reverted | result |
|---|---|---|---|
| 2026-08-16 | `test_loading_diagnostics.py::test_MD0001_…` | `MD0001:` dropped from the message | failed |
| 2026-08-16 | `…::test_MD0002_…` | `MD0002:` dropped | failed |
| 2026-08-16 | `…::test_MD0003_…` | `MD0003:` dropped | failed |
| 2026-08-16 | `…::test_MD0004_…` | `MD0004:` dropped | failed |
| 2026-08-16 | `…::test_MD0005_…` | `MD0005:` dropped | failed |
| 2026-08-16 | `…::test_MD0006_…` | `MD0006:` dropped | failed |
| 2026-08-16 | `…::test_MD0007_…` | `MD0007:` dropped | failed |
| 2026-08-16 | `…::test_MD0008_…` | `MD0008:` dropped | failed |
| 2026-08-16 | `…::test_MD0009_…` | `MD0009:` dropped | failed |

**Two of these nine were green on their first run, before the codes existed, and the reason is
worth writing down.** `pytest` names `tmp_path` after the test that asked for it, so a refusal
quoting the layer path contains the literal string `MD0004` inside
`/tmp/pytest-of-…/test_MD0004_a_layer_contains_0/registry` — and `assert "MD0004" in message`
passed against a message with no code in it at all.

That is A68's shape exactly: **a guard comparing a name against itself.** `_refusal()` now scrubs
the layer path out of the message before returning it, so the assertion can only be satisfied by
a code the refusal actually carries.

**Every test also asserts the file name**, not only the code. Issue #49's whole complaint is that
a Pydantic error names a model class and a field path rather than a file; a code that named only a
model would be the same defect wearing a number.

**Six of the nine were existing refusals gaining a prefix**, not new logic — `MD0003` is A26's,
`MD0004` is A9's, `MD0009` is invariant 7's with A35's join. Only `MD0001` and `MD0002` are new,
and they wrap `kind.parse(path)` inside `stack()` because that is the one place every kind loads
through (invariant 11) and the only place the path is still in scope. `MD0005` is the refusal
issue #46 added yesterday as a bare `ValueError`.

## A130 — the artifact states that no model was consulted (2026-08-16)

| date | guard | reverted | result |
|---|---|---|---|
| 2026-08-16 | `test_ai_provenance.py::test_MD0225_…` | the `MD0225` block removed | failed |
| 2026-08-16 | `…::test_a_pre_ai_file_claiming_a_model_is_not_refused` | `== []` → `not self.ai.available` | failed |
| 2026-08-16 | `…::test_a_file_from_before_the_question_states_nothing` | `available: list \| None = None` → `list = []` | failed (two tests) |
| 2026-08-16 | `…::test_a_build_states_that_no_model_was_consulted` | `materialise` stops writing `ai=AiProvenance(available=[], used=[])` | failed (two tests) |

**The second and third rows are the finding, not ceremony.** `MD0225` refuses a value claiming a
model when the build says none was available — and the natural spelling, `if not
self.ai.available`, also fires on `None`, which means *"this file predates the question"*. That
would refuse every version-3 artifact for contradicting a statement it never made. `== []` is the
whole difference, and row two is what holds it.

Row three is the same distinction one level up: defaulting `available` to `[]` turns absence into
a statement, so an old file would load as *"somebody looked and nothing was wired"* when nobody
looked. **This is `MD0223`'s lesson (`for_value is None` means "written before 1.14", not
"disagrees") arriving in a second field**, which is why the spec called it out before the code
was written rather than after.

**Four totality guards caught the new model on the way in**, and each is a guard doing its job
rather than an obstacle: `SERIALISED_SHAPE`, the `Pipeline` field list, `_PIPELINE_MODELS` (so a
malformed `ai:` is blamed on the pipeline file rather than the goal), and the two
`set(raw) == {...}` assertions in `test_pipeline_file` and `test_publish`. A new section of the
artifact has to be declared in five places, and all five said so.

## Issue #48 — `MD0223` sees an answered tier-4 setting (2026-08-16)

| date | guard | reverted | result |
|---|---|---|---|
| 2026-08-16 | `test_pipeline_file.py::test_MD0223_sees_a_tier_four_setting_answered_by_hand` | the whole `#48` branch removed | failed |
| 2026-08-16 | `…::test_an_unanswered_tier_four_setting_is_not_flagged` | the `key in answered` condition dropped | failed, **and eleven others with it** |
| 2026-08-16 | `…::test_human_source_with_a_matching_override_is_accepted` | the `Tier.AMBIGUOUS` condition dropped | failed |

**Three conditions, three different tests, and none of them is decoration.** Dropping
`key in answered` turns the check into a nag that fires on every *unanswered* tier-4 setting —
which is correct output saying "please review" — and eleven tests failed, because that is the
state a normal build is in. Dropping the tier condition flags any pre-1.14 field. Dropping the
branch loses the finding.

**Two existing tests refused after the fix, and both were completing a premise rather than
absorbing a regression.** `test_human_source_with_a_matching_override_is_accepted` said *"the
value, the `human` source and the decision's override all agree — a person answered, and the
record proves it"* — while leaving `why.reason` reading *"no rule covered … please review"*. The
record did not prove it, and that is issue #48 stated as a docstring nobody had re-read.
`_with_override` in `test_upgrade.py` had the same shape: it claimed to answer *"the way a
reviewer would"* and answered half.

**The behaviour change is user-visible and is documented rather than left to be discovered.**
Answering a tier-4 question is now a two-part edit — `override_reason` in `decisions:`, and the
setting's own `why.reason` and `why.for_value` — and the one-part edit exits 2.
`docs/guides/driving-mendel.md` §6 was written when the one-part edit worked and now shows the
refusal and the cure.

## Release automation — the action pins (2026-08-16)

| date | guard | reverted | result |
|---|---|---|---|
| 2026-08-16 | `test_workflow_pins.py::test_every_action_is_pinned_by_commit_sha` | `@v7` in place of the SHA | failed, naming file and value |
| 2026-08-16 | `…::test_every_pin_carries_the_version_it_came_from` | the `# v7.0.1` comment dropped | failed, naming file and line |
| 2026-08-16 | `…::test_there_are_workflows_to_check` | — | asserts the scan reached ≥2 workflows and ≥8 `uses:` |

**The third row is not ceremony.** A scan that reaches nothing reports nothing and passes; that
is the defect `test_architecture.py` shipped with earlier the same week, and writing a second
scanning guard without the count assertion would have been repeating it four days later.

**Node 24 was verified by hand, not by this guard, and the docstring says so.** Checking a
runtime means fetching each action's `action.yml` from GitHub, and `make check` is deliberately
offline. At the pinned SHAs: `actions/checkout`, `actions/upload-artifact` and
`astral-sh/setup-uv` all declare `node24`; `nf-core/setup-nextflow` is a **composite** with no
runtime of its own, and both of its internals — its `subaction` and the `actions/setup-java` it
pins — are `node24` too. **That last pair is where the old warning actually came from**, and it
is the pair a check of the top-level workflow would never have looked at.

**One gap in the evidence, recorded rather than glossed:** the CI run showing zero deprecation
warnings was `ci.yml`, which never uses `setup-nextflow` — only `nightly.yml` does. The
composite's clean bill comes from reading its manifest at the pinned SHA, not from a run.

## `emitted_by` names the package that raises (2026-08-16)

| date | guard | reverted | result |
|---|---|---|---|
| 2026-08-16 | `test_diagnostics_ownership.py::test_every_locatable_code_is_owned_by_the_package_that_raises_it` | `MD0225` put back to `compiler` | failed, naming the code and both packages |
| 2026-08-16 | `…::test_the_unlocatable_codes_are_a_known_list` | a code with no raise site added to the registry | failed, naming it under `new:` |
| 2026-08-16 | `…::test_a_mention_is_not_an_emission` | the source list emptied | failed |
| 2026-08-16 | `…::test_the_scan_reached_the_sources` | the source list emptied | failed |

**The guard found twenty-three wrong labels on its first run, and every one said "raised in
comeni-core".** That uniformity is the diagnosis: `EmittedBy` had `compiler | resolver | forge |
api` and **no `core`**, so every code raised inside `comeni-core` — the declared-data loaders,
and `pipeline.py`'s validators — had to claim a package that does not raise it. A vocabulary that
cannot express the truth teaches people to lie to it, and it did: six of the nine codes added
four days earlier were wrong the same way, written by someone who checked the enum and found no
better option.

**The relabelled set was derived from the guard's own output rather than hand-copied.** A
twenty-three item list transcribed by hand is a list with a typo in it.

**Two forms of emission, and the second was nearly missed.** A first pattern matched only a code
leading a string, which put all nine conformance codes into `UNLOCATABLE` — where they would have
sat unexamined, because that list is *meant* to hold the ones nothing can see. They use
`code="MD0100"` on a `Diagnostic` object. Widening the pattern shrank `UNLOCATABLE` from fifteen
entries to one.

**`MD0202` is that one, and it is the only code with `refuses: false`.** It is printed as a
report line — `f"  MD0202  {line}"`, two spaces, no colon — because it tells a reader what was
carried forward rather than refusing anything.

**The colon is what separates a mention from an emission**, and that assumption has its own test
rather than living in a comment: `materialise.py` says *"which is exactly what `MD0223` is for"*
and must not count, while `artifact_verbs.py` writes `"mendel: MD0223: a value was edited"` and
must.

**Nothing published moved.** `docs/reference/diagnostics.md` is byte-identical after twenty-three
labels changed, because the generated page groups by `concern`. That is what made this a safe
repair rather than a churn of the public reference, and it was predicted in the spec before it
was checked.

## Packaging — a released package declares what it needs (2026-08-16)

| date | guard | reverted | result |
|---|---|---|---|
| 2026-08-16 | `test_packaging.py::test_every_workspace_dependency_carries_a_lower_bound` | `comeni-core>=0.1.0` → `comeni-core` | failed, naming package and requirement |
| 2026-08-16 | `…::test_no_workspace_dependency_carries_an_upper_bound` | `,<0.2.0` added | failed |
| 2026-08-16 | `…::test_there_are_packages_to_check` | — | asserts ≥3 manifests were found |

**Three of three were unbounded before this.** `mendel-compiler` declared
`dependencies = ["comeni-core", "mendel-resolver"]` and `mendel-resolver` declared
`["comeni-core"]`. In a `uv` workspace that resolves to the checkout and nothing is wrong; as a
released wheel it accepts *any* version, including one predating a type it imports. The defect
was invisible precisely because the workspace hid it, which is why it needed a test rather than
a reading.

**The cap guard is the less obvious half.** A cap on a package released from this same repository
is a promise to bump in lockstep — `mendel-compiler` pinning `comeni-core<0.3` means every
`comeni-core` minor release breaks the compiler until somebody edits a file. That is lockstep
wearing a different hat, and lockstep is the thing the operator rejected on 2026-08-16.

**`uv sync --locked` was run after the change**, so a lock needing regeneration is a change to
commit rather than a surprise in CI.

**Each package was built and tested alone** — two artifacts each, and 172 / 162 / 28 passing.
That is the claim per-package releases rest on, and it is cheap enough to check that assuming it
would have been the wrong trade.

## The release workflow (2026-08-16)

| date | guard | reverted | result |
|---|---|---|---|
| 2026-08-16 | `test_release_workflow.py::test_the_notes_are_extracted_before_the_build` | the build step moved above the notes step | failed |
| 2026-08-16 | `…::test_the_workflow_only_fires_on_a_package_tag` | `tags: ["*-v*"]` → `["*"]` | failed |
| 2026-08-16 | `test_changelog_section.py::test_a_missing_package_section_is_refused` | the `LookupError` replaced with `return ""` | failed |
| 2026-08-16 | `…::test_the_tool_exists` | — | see below |

**Three of the changelog tests passed before the tool was written**, because they assert a
non-zero exit and a *missing script* produces one. `test_the_tool_exists` is what closes that,
and it is the second time this week a test has been green for a reason unrelated to its subject
— the first was `assert "MD0004" in message` matching pytest's own `tmp_path` name.

**Both are the same mistake**: asserting on a signal that something *other than the code under
test* can produce. Worth naming as a class, because it is not caught by any amount of care about
the assertion itself — only by asking what else could satisfy it.

**The workflow's two tag checks are exercised without cutting a release.** Splitting
`comeni-core-v0.1.0` and comparing against `pyproject.toml` are the two steps that only ever run
on a tag push, and testing them by pushing a tag would mean publishing something to find out. The
shell parameter expansions are reproduced in Python and asserted against the real manifests.

**The `make check` decision is asserted rather than only commented.** The workflow gates on
`make check`, not `make verify`, because `verify` needs Docker and the slow lane and nightly
already covers `main`. The test requires the workflow to still mention `make verify` — so the
reason survives in the file where the decision was made, not only in a plan nobody re-reads.

## One source for a diagnostic code (2026-08-16)

| date | guard | reverted | result |
|---|---|---|---|
| 2026-08-16 | `test_diagnostics_registry.py::test_coded_refuses_an_undeclared_code` | the registry check removed from `coded()` | failed, with the near-miss test |
| 2026-08-16 | `test_diagnostics_ownership.py::test_every_emitted_code_is_declared` | one `coded("MD0001"` changed to `"MD9998"` | failed |
| 2026-08-16 | `…::test_every_declared_code_is_emitted` | a code added to `diagnostics.yml` that nothing emits | failed, naming it |
| 2026-08-16 | `…::test_every_code_is_owned_by_the_package_that_emits_it` | `MD0001`'s `emitted_by` set to `compiler` | failed |
| 2026-08-16 | `…::test_the_scan_reached_the_sources` | the emission pattern made to match nothing | failed |

**`coded()` is the runtime half and the scan is the static half, and neither is sufficient
alone.** `coded()` cannot fire until an error path runs, and a diagnostic's error path is by
definition the one that does not run in a green suite — which is A14's argument, arriving at the
one place in this repository that is *only* error paths. The scan runs always and knows nothing
about whether the code is reachable. Each covers the other's blind spot.

**The conversion itself was where the mistakes were, and there were three.** A regex left
unbalanced parentheses, because the messages are implicit multi-line concatenations and the
closing paren belongs after the *last* literal. `ast` column offsets are UTF-8 **bytes**, and
these files are full of em dashes, so slicing by character silently duplicated the tail of every
long message. And a `Constant` inside a `JoinedStr` matches the same test as the `JoinedStr`
itself, so seventeen messages got one replacement nested inside another.

**All three were caught by reading the diff of one file before converting the other sixteen**,
which is the step the plan insisted on and the only reason they were caught at all — every one of
them produced *syntactically plausible* output that a later `pytest` run would have blamed on
something else.

**`UNLOCATABLE` is deleted rather than emptied.** It held `MD0202`, and it existed only because
three emission shapes had to be matched by pattern. With one shape there is nothing to exempt —
the list was a symptom of the thing this change removes.

**The canary held.** `docs/reference/diagnostics.md` is byte-identical across seventy-eight
converted sites, and so is a built `pipeline.yml`. Nothing about what a code *says* moved, which
is the whole claim.

**A revert-and-watch loop left stale bytecode, and it cost twenty minutes.** Restoring a file
byte-for-byte can produce the same size and mtime it had before, so CPython reuses the cached
`.pyc` and the *reverted* code keeps running. `test_MD0001` failed against a message containing
`MD9998` while the source on disk plainly said `MD0001`.

Worth knowing for every future revert-and-watch, which is the method this whole ledger is built
on: **`find . -name __pycache__ -type d -exec rm -rf {} +` after a loop that restores files.** A
guard reported failing for the right reason and then reported failing for a reason that had been
undone, which is the least useful state a check can be in.

## A layer is files, not folders (2026-08-16)

| date | guard | reverted | result |
|---|---|---|---|
| 2026-08-16 | `test_declared_identity.py::test_a_vocabulary_may_declare_its_own_id` | the declared `id` ignored | failed |
| 2026-08-16 | `…::test_MD0010_a_declared_file_must_say_what_it_is` | the `declares:` check removed | failed |
| 2026-08-16 | `…::test_MD0012_a_vocabulary_must_declare_its_id` | the `id` requirement removed | failed |
| 2026-08-16 | `test_digest.py::test_a_layer_digests_what_it_declares_…` | — | **caught a live regression, see below** |

**One existing guard caught a real regression, and it is the most valuable row here.** Replacing
the digest's kind-directory allowlist with an extension allowlist swallowed `.github/ci.yml` into
the layer digest — a CI workflow is a `.yml`, and issue #46 had already established that hashing
what a *repository* carries beside a layer makes the digest depend on the checkout. Dot-prefixed
paths are excluded now, by the convention every tool shares.

**Three findings the plan did not predict, each a consequence of kind moving into the file:**

- **`kind:` was the wrong key.** `Measurement` already has one, meaning the kind of its *value*
  (`integer`, `enum`). The first implementation stripped it and broke every measurement in the
  registry. It is `declares:`.
- **A layer could swallow a nested layer.** With `stack()` globbing the whole layer, an overlay
  checked out *inside* the public registry would load as though it were the base layer's own
  files. A directory carrying `registry.yml` is now recognised as a layer of its own and skipped
  — `--registry` takes several roots, and nesting one inside another is an ordinary mistake.
- **`MD0005` refused a legitimately empty overlay.** A lab creates a layer before it has anything
  to put in it. Refusing only a *completely* empty directory keeps the unchecked-out-submodule
  case, which is what the code was written for, and lets the empty overlay through.

**`MD0003` is retired**, and this is the trade the spec named. It refused a `.yml` no kind read —
a misspelled `contract/` for `contracts/` — which was prevention *by construction*: the directory
was the file's identity, so a misfiled document was invisible and therefore refused. Now a file
declares itself and loads from anywhere, so there is no position left for it to be invisible in,
and the same mistake is caught as a missing declaration (`MD0010`). **A26 moved from detected to
prevented**, which is a better place for it, at the cost of a code that could not fire.

**The fixture sweep is the part worth warning about.** Roughly thirty test files build layers by
hand, and a first codemod patched them *by basename across every file* — so `a.yml` was labelled
a measurement in one test and a contract in another, and both labels landed on the same write.
The correct mechanism is one helper that derives the kind from the directory **at runtime**, and
it has to walk *ancestors* rather than the immediate parent, because `contracts/nf-core/fastqc.yml`
sits two levels below the directory that names it.

## comeni-registry#2, 2026-08-16 — the tool-grouping rule

**Guard:** `packages/mendel-compiler/tests/test_tool_docs.py`, the four grouping tests.

**Reverted:** `_tool_of`'s `key.split("/")[:2]` to `[:-1]` — "drop the last segment", which is
the rule a reader would guess and the one the ids do not support.

**What happened:** three of four failed. The messages name the defect rather than a helper:

```
assert [c.id for c in tools["nf-core/fastqc"]] == ["nf-core/fastqc@0.12.1"]
E   KeyError: 'nf-core/fastqc'

assert tool_docs._tool_of("sortmerna@4.3.6") == "sortmerna"
E   AssertionError: assert '' == 'sortmerna'
```

**Why it matters.** Contract ids are **not uniformly shaped** — `nf-core/star/align` has three
segments and `nf-core/fastqc` has two — so "drop the last segment" collapses every two-segment
nf-core module onto a single `nf-core` page, and reduces a one-segment key to the empty string.
The empty-string case is the sharper one: it would have produced a page named `.md` rather than
failing, which is the silent direction A67 is about.

`__pycache__` was cleared after restoring, per the bytecode note in the 2026-08-16 journal.

## comeni-registry#2, 2026-08-16 — sorted states in a generated page

**Guard:** `test_a_multi_state_port_renders_in_sorted_order`.

**Reverted:** `_states`' `sorted(states)` to `states`.

**What happened:** fails under every `PYTHONHASHSEED`, with a *different* order each time:

```
E  AssertionError: assert '`name_sorted...deduplicated`' == '`coordinate_...`name_sorted`'
E  AssertionError: assert '`indexed`, `...deduplicated`' == '`coordinate_...`name_sorted`'
```

**The guard had to be rewritten before it could fail, and that is the finding.** Its first
version rendered a real page twice and compared. It passed with the sort removed, because a
frozenset's order is stable *within one process* — and worse, hashing the page in three separate
processes also matched, because **no port in the registry carries more than one state** and a
one-element set has only one order.

So against real data the guard was inert. The second version constructs a four-state port in the
test, which is [A36](2026-08-14-design-audit.md)'s answer to the same problem — invent the case
the data does not yet contain, rather than assert a line cannot be wrong.

**Why it matters more here than for `IREdge.states`.** These pages are *committed*. An unsorted
set makes `comeni-registry`'s CI red on a machine whose seed differs from the one that generated
them, and green on the author's — a failure nobody can reproduce locally.

## comeni-registry#2, 2026-08-16 — `mendel docs --check`

**Guard:** `tests/test_docs_verb.py`, the four `--check` tests.

**Revert 1:** `if check:` to `if False:` in `_docs_verb`, so `--check` writes instead of
reporting. Four failed, including `test_check_writes_nothing` — the one that matters, because a
check which repairs what it measures reports success the second time it runs and can never fail
twice. That is `make drift`'s "skipped" wearing different clothes.

**Revert 2:** dropped the orphan clause alone (`if page.relative_to(out) not in pages` to
`if False`). Exactly one failed —
`test_check_refuses_a_page_for_a_tool_that_no_longer_exists` — which is the isolation worth
having: the orphan case is the direction nothing else catches. A contract is deleted, its page
is not, and the page goes on documenting a tool the registry no longer ships. Stale and missing
pages are both caught by the `wrong` list, so a single blunt revert would not have told the two
apart.

## comeni-registry#2, 2026-08-16 — a layer's files, judged relative to the layer

**Guard:** `packages/comeni-core/tests/test_layer_file_identity.py`.

**Reverted:** `_declared`'s `path.relative_to(root).parts` back to `path.parts` — the absolute
frame of reference it shipped with in `920fa2a`.

**What happened:** four failed, and the messages name the defect rather than a helper:

```
E  AssertionError: assert 0 == 37
E   +  where 0 = len([]) = declared_entries(PosixPath('…/.worktrees/some-plan/registry'))
E   +  and  37 = declared_entries(PosixPath('…/plain/registry'))

E  AssertionError: assert 'sha256:e3b0c...5991b7852b855' == 'sha256:32b33...ac4517844e935'
```

`e3b0c442…b855` is the SHA-256 of **the empty string**.

**Why it was invisible.** Every file in a layer under `.worktrees/` has a dot-prefixed ancestor
*somewhere above it*, so the filter matched all of them and the layer contained nothing. Hashing
nothing succeeds, so the digest was wrong in the silent direction (A67) rather than raising.
`CLAUDE.md` requires plans to execute in `.worktrees/`, so **every pipeline built the sanctioned
way pinned its layer to the empty digest**, and `make verify` was green throughout because
nothing compares a digest across two locations.

**This is the third appearance of one bug.** `test_architecture.py`'s first version filtered on
absolute path parts and skipped the whole repository. `make drift`'s `REGISTRY ?= ../comeni-registry`
resolved into `.worktrees/` and printed "skipped". Both are recorded above. This is the same
mistake in *production* code, and it also re-opened issue #46's machine-dependent layer digest by
a different route.

**Found by Task 6 of comeni-registry#2**, because `comeni-registry` is the first layer to carry
CI of its own — `.github/workflows/ci.yml` was read as a contract and refused with `MD0010`,
which is the *other* half of the same disagreement: `_files` had no dot-exclusion at all while
`declared_entries` had a broken one. One predicate now, so there is one answer to "what are a
layer's files".

**No published digest moves.** A layer at an ordinary path digested `32b33d94…` before this
change and does so after; only dot-directory checkouts were ever wrong.

## The forge, 2026-08-17 — only `land` writes to a registry

`tests/test_forge_write_boundary.py` is the whole-package half of invariant 2: a person approves,
and nothing writes to a registry automatically. Two guards were watched failing while the forge
was built; both are recorded here, with the third — the ownership guard's — recorded because it
fired *by itself*, without anybody arranging it.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-17 | `tests/test_forge_write_boundary.py` | a `Path(...).write_text(...)` added to `mendel_forge/verify.py` | failed | names the file, the line and the method |
| 2026-08-17 | `tests/test_purity.py::test_no_pure_package_imports_an_impure_one` | a commented-out `import mendel_forge` appended to `comeni_core/__init__.py` | failed | names the offending path |
| 2026-08-17 | `tests/test_diagnostics_ownership.py::test_every_emitted_code_is_declared` | `coded("MF0002", …)` renamed to `MF9999` in `scaffold.py` | **passed before the fix, failed after** | names the undeclared code |
| 2026-08-17 | `packages/mendel-forge/tests/test_http.py::test_no_route_contains_a_branch` | an `if` added to the `/check` route returning the same value down both paths | failed | prints the offending route body |
| 2026-08-17 | `tests/test_no_live_model.py::test_no_test_file_names_a_live_transport` | `from mendel_ai.client import LiteLLMTransport` added to `packages/mendel-ai/tests/test_recorded.py` | failed | names the file, the line, the name, and what to use instead |

**The write-boundary message, verbatim:**

```
E  AssertionError: only land.py may write to a registry and only workspace.py may write a draft; these write somewhere:
E        packages/mendel-forge/src/mendel_forge/verify.py:61 .write_text
E  assert ['packages/me... .write_text'] == []
E    Left contains one more item: 'packages/mendel-forge/src/mendel_forge/verify.py:61 .write_text'
```

**The third row is the one worth reading.** `EMISSION` in the ownership guard matched `MD\d{4}`
alone, so every `MF` code was invisible to `test_every_emitted_code_is_declared` — an undeclared
`MF9999` passed. The blindness was **not symmetric**, which is why it did not survive: the other
direction, `test_every_declared_code_is_emitted`, compares the whole registry against the same
`MD`-only scan, so declaring the first `MF` code turned it red *falsely* within the minute. The
pattern is now `[A-Z]{2}\d{4}`, and `test_the_scan_sees_every_declared_prefix` checks it against
the registry's own prefixes rather than a hand-kept list.

**The live-model guard's message, verbatim:**

```
E  AssertionError: a test reaches a live model:
E      packages/mendel-ai/tests/test_recorded.py:74 names LiteLLMTransport
E
E    Use RecordedTransport with a committed fixture, or an injected fake.
```

**This guard is new in forge Phase 2, and `CLAUDE.md` had asked for it since before it could
exist** — *"no test may call a live model"* was written when there was no model to call, so
nothing enforced it. It is a name scan over the two transports that actually reach a provider,
and it carries the same standing as invariant 1's scan: **cost-raising, not a proof.** It cannot
see a transport built dynamically. What it catches is the thing that actually happens — somebody
reaches for the real transport because the fake was inconvenient — and it names the file, the
line and the alternative when it does.

Two of its three tests exist because of A67: one asserts the matcher trips on text that should
trip it, and one asserts the file list is not empty. A guard running over nothing goes green
*faster*, which is the direction nobody investigates.

**A fourth defect was found by reading a generated artifact rather than by any guard**, and it is
recorded here because that is the pattern issue #46 established. The first golden scaffold
written carried an **absolute** evidence locator —
`/home/<user>/…/.worktrees/forge-phase-1/vendor/modules/nf-core/fastqc/main.nf` — making the
golden file machine-dependent and putting the author's checkout path into every draft. Every test
was green. `test_no_locator_is_an_absolute_path` now holds it, but the guard exists *because
somebody looked at the file*, which is the same way `digest_of_directory` was caught.

---

## 2026-08-18 — `tests/test_egress.py`, door 2's new fields (Plan 2.5)

**Watched failing, twice, and one of the two failures was not staged at all.**

Plan 2.5 makes `Ambiguity` a subclass of `comeni_core.review.Question`, which gives it four
fields the forge had always carried on a `Hole`. Door 2's payload is asserted to be *the union
of what the `*Asked` types carry*, so the totality guard went red **on its own** at the re-base
commit (`4eefca3`) — no revert needed, and the plan predicted the message before the code was
written:

```
AssertionError: ParamAsked.what has nowhere to go in AmbiguityRequest, so a
model behind door 2 would never be told it
```

That is the guard forcing a decision into the open rather than letting it be skipped: *does a
tier-4 model call get the quoted source lines?* It was answered yes, and
`test_the_door_carries_what_the_forge_measured_a_model_needs` is the answer written as a test.

**The staged revert** deleted `evidence` from `AmbiguityRequest` and printed both halves:

```
AssertionError: ParamAsked.evidence has nowhere to go in AmbiguityRequest, so a
model behind door 2 would never be told it

AssertionError: evidence does not cross door 2, so a tier-4 model call is the
configuration the forge measured at 69%
```

The second message is the one worth having. A shape guard can only say *a field has no slot*; it
cannot say *and here is what it costs*. The forge's prompt search measured 69% → 88%, and two of
the three fixes behind that jump were "say what the question is about" and "make the evidence
readable" — so the guard cites a measurement rather than an opinion.

**What the allowlist extracted on the way through, unprompted.** Making `Excerpt` reachable from
a payload tripped three further guards in one run, and each demanded a real change rather than an
exemption: `locator` and `text` were bare `str` (now `Text`), and `Excerpt` was unfrozen (now
frozen, so what a reviewer read is what is sent). None of this was in the plan. It is what an
allowlist buys over a blocklist — A19, A20 and A30 were each a shape nobody had thought to
forbid, and this is the same guard catching a shape nobody had thought to *permit*.

### `test_the_candidates_still_bind` — the same day, and it is why `make residue` is a number

Plan 2.5 added one refusal-shaped test in `mendel-resolver` and the residue count went **up by
one**. The plan said it should not, so it was chased rather than accepted — which is the whole
point of A69 making the number derivable instead of asserted.

Reverted by setting `closed=False` on the `ProducerAsked` the router builds:

```
assert asked.closed is True
E   AssertionError: assert False is True
     where False = ProducerAsked(subject='producer:alignment.bam', …).closed
```

**What it protects.** `closed` is inherited from `Question` and a routing tie is genuinely a
closed choice — the answer has to be one of the tied contracts. The forge measured that opening
a closed field was the *worst* prompt configuration tested, six points below closing it, so a
build-path question that silently went open would be repeating a mistake already paid for.

**The message is honest but not ideal**: it says the value is wrong, not what that costs. The
egress guard above does better because its assertion carries the 69% figure in its own message.
Written down as the difference between a guard that reports a fact and a guard that reports a
consequence.

---

## `test_an_input_fed_by_an_entry_channel_is_not_unmet` — 2026-08-23

**Reverted:** `_has_entry_channel(port, layers)` in `mendel_resolver/validate.py::_check_ports`,
replaced with `if True:` so every unwired input reports `MD0506`.

**What it printed:**

```
E       AssertionError: ['MD0506: align.reads has no wire and its type declares no entry channel',
                         'MD0506: align.index has no wire and its type declares no entry channel',
                         'MD0506: align.gtf has no wire and its type declares no entry channel']
E       assert 'gtf' not in {'gtf', 'index', 'reads'}
```

**What it protects.** The half of the unmet check that is not about edges. `star/align.gtf`
arrives from `params.gtf` and has no incoming wire; a check reading only edges marks it unmet and
is wrong about every entry channel in the pipeline. **Plan 3C shipped exactly this defect** —
a hollow *unmet* dot on a satisfied input — and caught it by eye rather than by test, which is
why this guard exists before the canvas can draw one.

**The message reports a consequence, not just a fact**, which is the standard the egress guard
set two entries above: it names the three ports, and the two that are legitimately unmet
(`index`) stay visible beside the one that is not, so the failure shows the *distinction* being
lost rather than only that a set changed.

**What it does not protect.** That the entry channel is the *right* one — `_has_entry_channel`
asks only whether the type declares any. A port whose type has an entry channel it should not be
using is invisible to this, and to `validate` generally.

---

## The frontend typecheck was inert — 2026-08-23

**Not a revert. A guard that never held, found by a Docker build refusing what it had passed.**

`.github/workflows/ci.yml` ran `npx tsc --noEmit` in `frontend/`. `frontend/tsconfig.json` is:

```json
{ "files": [], "references": [{ "path": "./tsconfig.app.json" }, { "path": "./tsconfig.node.json" }] }
```

With `"files": []` and no project flag, `tsc --noEmit` type-checks **nothing** and exits 0.

**Watched failing.** A one-line file was added:

```ts
export const broken: number = "this is definitely not a number";
```

```
$ npx tsc --noEmit     # what CI ran
exit: 0
$ npx tsc -b           # what the Docker build runs
src/build/__inert.ts(1,14): error TS2322: Type 'string' is not assignable to type 'number'.
```

**What it did not protect.** Everything. Three real type errors reached a Docker build during Plan
3E while this lane was green — a model split into `DraftGraph-Input`/`-Output` by FastAPI, a
`Verdict` namespaced because three classes share the name, and an `HTMLCollection` spread that
the build's lib does not allow.

**How it was hidden.** `npm run build` is `tsc -b && vite build`, so the *real* check existed and
ran — in the image build, which neither `make check` nor the CI frontend lane invokes. The lane
looked like a typecheck, was named like one, and cost eight seconds of nothing.

**The generalisable part**, which is why this is in the ledger rather than only in a commit: a
guard invoking a tool with the wrong arguments reports success rather than an error, so it is
**invisible to the very failure it exists to catch**. `test_the_scan_reached_the_sources` in
`test_diagnostics_ownership.py` is the pattern that would have caught it — a guard asserting that
it looked at something before asserting what it found.

---

## Plan 18a — the execution boundary, 2026-08-23

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-23 | `test_emit.py::test_emit_config_cannot_depend_on_a_deployment_target` | added `target: str = "local"` to `emit_config` | failed | `emit_config takes ['pipeline', 'target']. The executor reaches a run through a PROFILE and -c site.config, never through emission — docs/design/execution-boundary.md §6.` |

**Why this guard is on a signature rather than on output.** `docs/design/execution-boundary.md`
§6 forbids the executor entering the artifact, and the tempting guard is one that renders a
config and asserts what is in it. That guard passes right up until somebody adds the parameter
*and* threads it through — by which time `Pipeline.emitted`'s digests already depend on a
deployment choice and the fix is a schema conversation.

A one-parameter signature **cannot express** a per-target emission, so this fails at the moment
somebody reaches for the wrong design rather than after they have built it. That is the same
shape as invariant 11's directory-by-construction argument: prevention beats detection where the
type system will carry it.

---

## The boundary, guarded at the table and at the column — 2026-08-23

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-23 | `test_models.py::test_a_gate_run_carries_no_input_and_no_credential` | added `input_path: Mapped[str \| None]` to `GateRun` | failed | `gate_run's columns moved: [... 'input_path' ...]. A gate runs Mendel's own artifact on data somebody else published and takes no samplesheet, no executor, no workDir and no credential — docs/design/execution-boundary.md §3. A column for any of those makes this run history, which is Wiener's, and moves the boundary without anybody deciding to.` |
| 2026-08-23 | `test_models.py::test_the_registry_is_not_in_the_database` | added a `Run` model with `__tablename__ = "run"` to `mendel_api.models` | failed | `the tables moved: [... 'run' ...]. … a table of RUNS is Wiener's, and building it here because the worker is here is the exact failure docs/design/execution-boundary.md §8 names.` |

**The second row is a guard that already existed and was not claimed.** `test_the_registry_is_
not_in_the_database` was written for issue #43 — declared data is files, so a table of contracts
would be that decision quietly reversed. Asserting the *exact* table set rather than an absence
made it, by accident, the only structural guard on `execution-boundary.md` §8: run state needs
somewhere to live, and a `run` table in `mendel-api` is the first move in the mistake §8 names.

**Reverting it is what showed the guard was half-inert.** It failed — and printed
`unexpected: {…}`, which tells the person who hit it nothing except that a set changed. The
obvious repair from that message is to add `"run"` to the set. A guard whose message argues for
the wrong fix is barely a guard, which is A14's point arriving from a new direction: this one was
never *watched* failing, only asserted to pass. The message now names both rejections, and the
revert was re-run to read it.

**Its coverage is narrow and stated rather than implied.** Run state in Redis, in a JSON blob, or
as extra columns on `gate_run` all pass it. The first two are out of reach of a model-level guard;
the third is the first row above, which is why the pair was added together. The cheap mistake —
one plausible column on a table that already remembers a Nextflow invocation — is now the guarded
one.

---

## Invariant 1 grows by a package — 2026-08-24

**The first time `CLOSED_PACKAGES` has gained a whole package** rather than an import, so both
halves were reverted: the guard that notices an unclassified package, and the guard that
notices what a classified one imports.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-24 | `test_purity.py::test_every_package_is_classified` | created `packages/wiener-core/` before classifying it | failed | `every package must be classified pure, banlist or explicitly impure — a package this file has never heard of is a package it is not guarding:` / `  on disk, unclassified: ['wiener-core']` / `  classified, not on disk: []` |
| 2026-08-24 | `test_purity.py::test_pure_packages_import_nothing_impure` | added `import socket` to `wiener_core/__init__.py` | failed | `Pure packages must not import I/O or model libraries:` / `  packages/wiener-core/src/wiener_core/__init__.py imports socket` / `  packages/wiener-core/src/wiener_core/__init__.py imports socket, which is not on this package's allowlist` |

**The second message says it twice, and that is the union of two rules rather than a repeat.**
The first line is the global banlist — `socket` is refused to every pure package — and the
second is this package's own allowlist. An import that is not banned outright but is absent from
the allowlist prints only the second, which is what the next entry to this list will look like.

**What is not guarded yet, and is the reason this package is on the list at all.** `datetime` is
allowed for the class and must never be `datetime.now`: §6.1 of `docs/design/wiener.md` says the
same events must replay to the same decisions, and the allowlist cannot express *this name but
not that attribute of it*. `test_wiener_core_never_reads_a_clock` is Task 4's, and until it lands
and is reverted here, this section is the weaker half of the claim.

**The plan's Step 5 command selected nothing.** It read `pytest -k unclassified`, and the test is
`test_every_package_is_classified` — "unclassified" appears only in the failure message. A step
that runs no test and reports no failure is the vacuous pass this ledger exists to catch, found
this time in a plan rather than in a guard.

---

## The clock, kept out of the fold — 2026-08-24

`tests/test_no_clock.py`, Task 4. `docs/design/wiener.md` §6.1's claim is that the same events
replay to the same decisions, and it dies the first week a clock is read inside `wiener-core`.
The purity allowlist cannot hold it: `datetime` is on that package's list because `admit()`
parses an ISO-8601 `utcTime`, and an allowlist works on module names rather than on attributes
of them. So this is a separate scan, and it was reverted three ways.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-24 | `test_no_clock.py::test_wiener_core_never_reads_a_clock` | `from datetime import datetime` + `datetime.now()` in `policy.py` | failed | `wiener-core read a clock:` / `  policy.py:83 reads now` / `Time enters as data — a field on the event, or an explicit now_ms parameter…` |
| 2026-08-24 | same | `import datetime` + `datetime.datetime.now()` | failed | `  policy.py:83 reads now` |
| 2026-08-24 | same | `from time import monotonic` + `monotonic()` | failed | `  policy.py:82 imports time.monotonic` |

**The second and third rows are why the guard was widened before it was ever committed.** The
plan's version matched an `ast.Attribute` whose `.value` is a bare `ast.Name`, and that sees
exactly one of the three spellings. Run against the other two it reports nothing:

```
CAUGHT  from datetime import datetime; datetime.now()
MISSED  import datetime; datetime.datetime.now()
MISSED  from time import monotonic; monotonic()
```

`datetime.datetime.now()` is the *ordinary* spelling after a plain `import datetime`, and the
value there is another `Attribute` rather than a `Name`. A bare `monotonic()` has no attribute
access at all, so no attribute rule can ever see it — the import is the only observable moment,
which is why importing one of those names is itself the offence.

**This is A1's shape in a new place.** That audit defeated the purity scan with `pathlib.os`, a
chain the check could not see; this is the same blind spot, found before it shipped rather than
after, because the revert was tried three ways instead of once.

**What it still does not cover**, stated rather than implied: a clock reached through a name
this file does not know — `os.times`, a C extension, a callable passed in as an argument. The
last one is not a defect but the design: `now_ms` is a parameter, and a caller passing a live
clock is `wiener-api` doing its job.

---

## Wiener's four tables, and the query that may not be written elsewhere — 2026-08-24

Task 5. Four reverts, and the third is the one worth reading: **the guard the plan shipped
would have passed it.**

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-24 | `test_wiener_models.py::test_the_tables_are_the_four_that_argued_for_themselves` | added a fifth model, `run_note` | failed | `the tables moved: ['run', 'run_artifact', 'run_event', 'run_note', 'run_task']. run_event is the record and run_task and run are projections of it with a rebuild path — a table that is neither needs an argument in docs/design/wiener.md §7.1 before it exists.` |
| 2026-08-24 | `test_wiener_models.py::test_no_table_stores_a_samplesheet_s_contents` | added `input_path` to `run` | failed | `a table grew a column for a sample: ['run.input_path']. The samplesheet PATH reaches Wiener in the admitted started payload because Nextflow put it there; nothing copies it into a column of its own and nothing indexes it.` |
| 2026-08-24 | `test_tenancy.py::test_no_query_is_built_outside_the_repository` | `session.get(Run, run_id)` in `routes/_probe.py` | failed | `a query on a tenant-scoped table was built outside repository.py:` / `  routes/_probe.py:7 — get()` |
| 2026-08-24 | `test_tenancy.py::test_every_repository_function_takes_a_lab_id` | dropped `lab_id` from `repository.run` | failed | `run(session: Session, run_id: str) -> Run \| None — a repository function takes the session and the laboratory it is scoped to, in that order, so an unscoped query cannot be spelled.` |

**The second message was rewritten before it was accepted.** It printed the whole column set
and an `assert not ({...} & {...})` — true, unreadable, and silent about which column offended.
It now names `run.input_path`. That is the third message in two days improved for the same
reason, and the pattern is worth stating: **an assertion written to be correct and an assertion
written to be read are different assertions**, and only the revert tells them apart.

**Row three is A177's whole argument, demonstrated.** The plan's tenancy guard scanned for
`select(...)` calls with a `Name` argument and a `lab_id` within three lines. `session.get(Run,
run_id)` is a query on a tenant-scoped table, it is the obvious way to write `GET
/api/runs/{id}`, and that guard **cannot see it** — no `select`, no `Name` argument, nothing to
match. The rule is now about *where a query may live*, and the same revert fails loudly.

**What it does not cover**, stated rather than implied: raw `text()` SQL, a query built by
string concatenation, and anything reaching the database through a connection this scan cannot
see. Postgres row-level security is the control that survives all three, and it is not built —
§7.1's mechanism is a repository module and a scan, which is prevention by convention plus
detection, not prevention by construction. Invariant 11's directory-by-construction note
records the same trade going the other way.

---

## The two halves, and the clock that wakes a run — 2026-08-24

Two gaps found by reading the spec against the code after Checkpoint 3, and closed before
phase 3 could build on either.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-24 | `test_purity.py::test_the_two_halves_share_only_comeni_core` | `import mendel_compiler.layout` in `wiener_api/repository.py` | failed | `the two halves of the product may share only comeni_core:` / `  packages/wiener-api/src/wiener_api/repository.py imports mendel_compiler` |
| 2026-08-24 | same | `from wiener_core.state import RunState` in `mendel_api/questions.py` | failed | `  packages/mendel-api/src/mendel_api/questions.py imports wiener_core` |

**`docs/design/wiener.md` §3.3 declared this rule and nothing built it.** Both reverts were run
*before* the guard existed and both passed — green, twice — which is the difference between a
rule written down and a rule held.

**The claim it corrects was half wrong when first reported.** `wiener-core` importing
`mendel_compiler` *does* already fail, because that package's allowlist is closed and
`mendel_compiler` is not on it. What was unguarded is everything impure: `wiener-api` in one
direction and every `mendel-*` package in the other. Saying "the arrow is unguarded" was
therefore too broad, and the difference matters — a closed allowlist protects the pure half by
construction, and only the impure half needed a rule.

**Why it was urgent rather than tidy.** Phase 3 draws the run graph, `layout.py` lives in
`mendel-compiler`, and the obvious way to get it is an import — from `wiener-api`, which is
exactly where nothing was watching.

**It is an AST scan rather than a substring one**, unlike its neighbour
`test_no_pure_package_imports_an_impure_one`, which greps for `"mendel_forge" in text`. For an
arrow between two halves that over-matching is not acceptable in either direction: a sentence
naming the other half would fail the build, and a guard nobody trusts gets deleted.

---

## A fifth pure package, and the arithmetic that moved — 2026-08-24

`dag-core`, phase 3 Task 1. The layout is shared by the builder's canvas and Wiener's run graph,
so it is a package that is neither half (`docs/design/wiener.md` §9.1.1).

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-24 | `test_purity.py::test_every_package_is_classified` | created `packages/dag-core/` before classifying it | failed | `every package must be classified pure, banlist or explicitly impure …` / `  on disk, unclassified: ['dag-core']` |

**Its allowlist is the shortest on the list and does not include `comeni_core`.** The arithmetic
moved unchanged; the one thing that changed is that it no longer reads a `PipelineIR`. A package
that lays out a graph has no business knowing what a pipeline is, and the allowlist is where
that is enforced rather than hoped for.

**`__future__` was on the entry before it was written**, because the plan's own audit (A187)
found `_outside_allowlist` has no exemption for it. That is the cheaper order — a finding in a
plan costs a paragraph, and the same finding at execution costs a failing gate and a guess.

**The move was proven rather than asserted**: `packages/mendel-compiler/tests/test_layout.py`
was 13 passing before and 13 passing after, `make verify` is green, and the frontend's 113
canvas tests are untouched. One line changed in that test file — `_port_x` is imported from
`dag_core.layout` now — and no assertion did.

---

## The exporter, refused where it does not belong — 2026-08-24

Phase 3 Task 6, and **§3.1 predicted this exact moment**: *"the OpenTelemetry SDK is a network
client, so the purity guard makes it structurally impossible to put the exporter on the wrong
side of the line. Nobody has to remember this."*

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-24 | `test_purity.py::test_pure_packages_import_nothing_impure` | `from opentelemetry.sdk.trace import TracerProvider` in `wiener_core/spans.py` | failed | `Pure packages must not import I/O or model libraries:` / `  packages/wiener-core/src/wiener_core/spans.py imports opentelemetry.sdk.trace, which is not on this package's allowlist` |

**A prediction that comes true is worth recording as loudly as one that does not.** The entry in
`CLOSED_PACKAGES` was argued for on 2026-08-24 partly on this basis, and the argument was
speculative at the time: a fold over events has no need of a socket, and the OTel payoff was
named as a bonus nobody had tested. It has now been tested.

**What it cost, which is the honest half**: `spans()` describes spans and cannot send them, so
there is a translation in `wiener-api` — including turning a readable `<run>.<task>.<attempt>`
id into the eight bytes the wire wants. That translation is a real cost of the split, and it is
smaller than the thing it prevents.

---

## Absence is not zero, and two tests said so — 2026-08-24

W2 Task 1 step 6. `overview()` is the front door's projection, and its docstring's sharpest
claim is that *a number nothing reported is `None`, never zero* — a run launched without
`trace.enabled` reports no resources at all, and a zero reads as **this process used no
memory**, which is a lie a reader cannot tell from a true number.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-24 | `test_overview.py::test_absence_is_none_and_never_zero` | `memory_peak_bytes=_worst([...])` → `_worst([...]) or 0` in `wiener_core/overview.py` | failed | `AssertionError: assert 0 is None` / `  where 0 = ProcessRow(process='GREET', …, memory_peak_bytes=0, …).memory_peak_bytes` |

**A second test failed that was not aimed at this**, and that is the part worth recording:
`test_a_declared_process_the_run_never_reached_is_a_row_and_not_a_gap` went red on the same
edit, because a process the run has not reached reports nothing either — so `or 0` claims a
peak for a process that never started. One `or 0` is two different lies, and only one of them
had a test written for it.

**`or 0` rather than `if … else 0` on purpose.** The plausible way this defect arrives is not
somebody deciding zero is right; it is somebody making a type checker happy about `int | None`
in one keystroke. That is the edit the guard has to catch.

---

## An undefined `var()` is silence, not an error — 2026-08-24

W2 Task 4 step 7. **This guard is the only kind of thing that could have caught the defect it
was written for.** `--hover` was referenced five times in `frontend/src/build/` and defined
nowhere from Plan 3C until today: `hover:bg-[var(--hover)]` compiles, ships, and renders as
nothing at all. Five hover states were dead CSS for a fortnight, which is most of why the
builder felt inert, and no test, typecheck or review found it — because there is nothing to
find. An undefined custom property is not an error; the declaration is simply dropped.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-24 | `tokens.test.ts::defines every custom property the app references` | deleted the `--hover:` line from `frontend/src/tokens.css` | failed | `AssertionError: expected [ Array(1) ] to deeply equal []` / `+ "--hover (…/build/Builder.tsx, …/build/Compare.tsx, …/build/Findings.tsx, …/main.css)"` |

**It names the files, not just the token**, which is the difference between a guard that
reports a fact and one that hands over the fix.

**Writing it found two more the plan did not know about.** `--profiled` and `--settled` were
referenced in `Findings.tsx` and `Port.tsx` as names for tier 3 and tiers 1–2, and neither has
ever existed in the palette — the real names are `--measured` and `--pea`. One of them hid
inside a fallback chain, `var(--advisory, var(--profiled))`, where **both** names were
undefined, which is why the guard's regex matches `var(\s*--name` rather than the closing
paren: a fallback to another missing token is the most invisible form of this bug.

**Paired with a vacuity check**, per A67: `finds something, so it cannot pass by reaching
nothing`. A file walk that breaks would otherwise turn the guard green rather than red.

---

## A zero-length bar and a zero are the same picture — 2026-08-24

W2 Task 6 step 5. The overview is the run page's front door, and §4's second rule is that
**absence is `—`, never `0%`**: a run launched without `trace.enabled` reports nothing at all,
and a zero reads as *this process used no memory*.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-24 | `Overview.test.tsx::renders an absent measurement as a dash and never as zero` | `bytes()` returns `"0 B"` instead of `ABSENT` for `null`, in `runs/units.ts` | failed | `expect(element).toHaveTextContent()` / `Expected element to have text content: —` / `Received: 0 B of 34.4 GB` |

**The same edit is caught twice, in two packages, and that is the point.** `wiener-core`'s
`test_absence_is_none_and_never_zero` holds the projection and this holds the drawing — the
number can be lied about at either end, and a `?? 0` in a component is exactly as invisible as
an `or 0` in the fold. One guard per end is not redundancy; it is two different authors.

**The bar is guarded by construction rather than by a test.** `Bar` renders no fill element at
all when the value is `null`, so there is nothing to give a width — a zero-length bar and a
zero-valued bar are the same picture, and only one of them is true.

---

## The tail that got slower the longer you watched — 2026-08-24

W2 Task 10. A199: `setEvents((seen) => [...seen, event])` copies the whole array **per
message**, so a 5,000-task run's console degrades quadratically as it grows. The fix buffers
arrivals and writes state once per animation frame.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-24 | `useRunStream.test.tsx::coalesces a burst into one state write rather than one per event` | restored the per-message `setEvents` in `ws.onmessage`, dropping the frame buffer | failed | `AssertionError: expected "vi.fn()" to be called 1 times, but got 0 times` |

**The first version of this test proved nothing and passed anyway**, which is the part worth
recording. It asserted that the events array had not changed synchronously after fifty
messages — true with the fix and true without it, because React batches renders on its own.
A guard that passes on the code it was written to reject is worse than no guard: it is a green
tick over an open hole.

What discriminates is the **frame count**: one scheduled `requestAnimationFrame` for fifty
messages is only true of the buffered version, and zero is what the unbuffered one gives. The
lesson is the A67 one from a new angle — a guard has to be watched failing *against the
specific defect*, not merely watched failing.

**A second defect was found by the drain test in the same task**, and it was mine rather than
inherited: the paging loop's `setEvents` updater closed over the loop's mutable `page`
variable, and React runs a functional update *later* — so page one's updater read whichever
page had arrived by then. 437 events came back as 237, page two vanished, page three merged
twice. `const arrived = page.events` inside the loop body is the whole fix.

---

## Hidden must not rot into broken — 2026-08-30

Plan 4 phase 0, task 1. The forge left the navigation by the operator's decision and **stayed in
the router**, which is two claims rather than one — and a pair of claims needs a pair of guards,
because each is exactly the failure mode of satisfying the other.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-30 | `router.test.tsx` "keeps %s resolvable after the tabs came out" | deleted `{ path: "/forge/tools", element: <Tools /> }` from `routes` — the smallest edit somebody would make to a route they can no longer see in the nav | failed on `/forge/tools` only; the other three paths held | `TestingLibraryElementError: Unable to find role="navigation"` — the route falls through to the `ErrorBoundary`, which renders outside the `Shell`, so the missing landmark is what names it |
| 2026-08-30 | `router.test.tsx` "offers no way into the forge from the frame" | restored one `<Tab to="/forge/queue">Forge</Tab>` to `Shell.tsx` | failed | `AssertionError: expected [ '/forge/queue' ] to deeply equal []` — names the href that came back |

**Why two.** Deleting the tabs and deleting the routes both produce a green suite under either
guard alone: with only the no-way-in guard, removing the forge entirely passes; with only the
resolvability guard, leaving the tabs in place passes. The decision was *hidden, not removed*,
and it takes both to say so.

**The second guard's message is the better one**, and the first is worth a note. `Unable to find
role="navigation"` does not say *the route is gone* — it says the `Shell` did not render, and the
reason is one inference away (a route with no match renders `ErrorBoundary` as the layout's
`errorElement`, outside the nav). It was left as it is rather than given a `data-testid`, because
the alternative was making a component this phase does not own cooperate with a test; the
assertion on `ErrorBoundary`'s own heading text is in the same test and catches the case where a
route resolves to a *broken* component rather than to none.

## A class that animates nothing — 2026-08-30

Plan 4 phase 0, task 3. `tokens.test.ts` already caught an undefined `var()`; this is the same
silence one layer up. **The plan was wrong about what was missing.** It said the token guard
needed generalising from a `--hover` grep — it does not, it has walked every file and every
`var()` including fallback chains since 2026-08-24. What was missing was this.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-30 | `tokens.test.ts` "defines every motion class the app wears" | renamed `.settle` to `.settled` in `main.css` — the rule stays, the name it is worn under does not | failed | `expected [ Array(1) ] to deeply equal []`, listing `".settle (src/home/Home.tsx)"` — names the class **and** the file wearing it |
| 2026-08-30 | `tokens.test.ts` "watches classes that are actually worn…" | made `wearing()`'s walk `continue` on every file, so it returns an empty map | failed | `AssertionError: expected 0 to be greater than 0` |

**The second row is the load-bearing one and the first is why.** When the walk was broken, the
guard above it **passed** — an empty map has nothing missing, so it reported green having checked
nothing. That is A67 exactly, and it is the shape W2 found in its batching test: a guard that
passes on the code it was written to reject is a green tick over an open hole. A scan-based guard
needs its anti-vacuity partner or it is decoration.

**Why an undefined class is worse than an undefined token.** A missing `var()` renders as
inherited and looks deliberate. A missing animation class renders as *nothing moves*, which looks
exactly like `prefers-reduced-motion` working correctly — so it is invisible to the one reader
most likely to check.

**What this guard cannot do**, recorded so nobody trusts it further than it goes: `MOVEMENTS` is a
closed list, so it catches a **deleted rule** and misses an **invented class**. That is deliberate
— `dashboard.md` §8 makes a sixth movement a design decision, and a guard that silently blessed
any new name would be arguing the opposite.

## The page body never scrolls sideways — 2026-08-30

Plan 4 phase 0, task 4.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-30 | `tokens.test.ts` "keeps sideways scrolling inside the one container allowed to have it" | added `overflow-x: auto` to `body` in `main.css` — the well-meant fix somebody makes when one wide table clips | failed | `AssertionError: expected [ 'body', '.tbl' ] to deeply equal [ '.tbl' ]` — names the offending selector |

**The plan asked for a guard this environment cannot give, and the narrower one shipped instead.**
The step read *"assert `overflow-x` is not `auto` or `scroll` on any ancestor the Shell renders"* —
which sounds like a rendered-DOM assertion and would be one. There is no layout engine in
happy-dom, so a test phrased that way would compute nothing and pass, which is the exact shape
this ledger's 2026-08-24 entry warns about. What it checks instead is the declarations it can
see: `.tbl` is the only rule in the design system that declares `overflow-x`, and `Shell.tsx`
declares none.

**What it deliberately does not police:** a component scrolling its own `<pre>`. Three do — a
drift excerpt, gate output, an artifact excerpt — and that is rule 2 working rather than a breach
of it, because wide content is supposed to scroll in its own container.

## The silent 500, and a revert that proved nothing — 2026-08-30

Plan 4 phase 0, task 5. The defect the whole phase exists for: on 2026-08-29 a hand-drawn
pipeline was walked end to end, *Keep* answered 500, and **the rail did not change** — nothing on
screen, nothing in the console, `docker logs` the only way to learn the page's central action had
failed.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-30 | `Walk.test.tsx` "says so when a step's mutation failed…" + "keeps a coded refusal lookup-able…" | deleted the `{error && …}` block and its `Failed` import from `Walk.tsx` — the surface, restoring the 2026-08-29 state exactly | both failed | `expect(element).toHaveTextContent()` naming the missing string |
| 2026-08-30 | `Walk.tsx`'s required `error` prop (type, not test) | — nothing; making it required was itself the experiment | `tsc` named **all three** forgetful call sites in `Builder.tsx` plus eight fixtures | `TS2741: Property 'error' is missing in type … but required in type …` |
| 2026-08-30 | `reported.test.ts` "hands an error back from every mutation hook" | rewrote `usePropose` to `const m = useMutation(…); return { propose: m.mutate }` — a hook that keeps the error to itself | failed | `expected [ 'api/usePropose.ts' ] to deeply equal []` |
| 2026-08-30 | `reported.test.ts` "references that error in every component that calls one" | renamed every `error` to `refusal` in `forge/Decide.tsx`, leaving zero references | failed | `expected [ 'forge/Decide.tsx' ] to deeply equal []` |

**The second row is the real fix and it is not a test.** A hook that returns an error cannot make
a caller read it; a required prop can. `useKeep` had returned `error` since 3E with a docstring
reading *"Shown, not swallowed"* — and `Builder.tsx` never passed it, into a `keep` prop that had
no slot for it. One call site, one dropped field, and no scan could have seen it.

### The miss, which is worth more than the four rows above

**A revert was run that did not reach the code the guard names, and the guard passed.** That is
question 3 of this file's own three, and it was answered wrongly for a full cycle.

The first version of this guard asserted a *string* — that each hook's source contained `error:`
— and carried an `UNREPORTED` debt list of six forge hooks it claimed were silent. To watch it
fail, `usePropose` was edited by `s.replace('  return {', …)`. **`usePropose` contains no
`return {`**: it returns `useMutation(…)` directly. The edit applied nowhere, the file was
unchanged, the test passed, and it was very nearly recorded as watched-failing.

Two things came out of catching it:

- **The finding it was built on was false.** All six "silent" hooks return the `useMutation`
  result *whole*, which carries `.error` to the caller, and every forge consumer references one.
  There was never a debt list — the six were classified by grepping for a string rather than by
  reading what the function returns. `CLAUDE.md` already records this exact habit costing a bug:
  *in the same audit I verified one fact by reading the generator and took the other from a
  comment, and only one of those habits found a bug.*
- **A debt list built on a bad measurement is worse than no guard**, because it would have shipped
  six files permanently labelled broken and exempted from the check that says so.

The guard was rewritten to test the property that actually holds — a hook hands back an error
either by returning the mutation or by mapping it onto a field — and both reverts above were
verified to land (`grep -c` on the edited file) **before** the run was believed.

## One curve was three, and only the build could say so — 2026-08-30

Plan 4 phase 0, task 2, found during final verification rather than while writing the task.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-30 | `tokens.test.ts` "declares one easing curve, in the source" | replaced `transition-colors` in `Shell.tsx` with an explicit `ease-[cubic-bezier(.4,0,.2,1)]` — verified landed with `grep -c` before believing the run | failed | names the curve **and** the file: `"cubic-bezier(.4,0,.2,1) (src/app/Shell.tsx)"` |

**The phase's own headline constraint was false in the shipped artifact while every test was
green.** `tokens.css` declared one curve. `dist/assets/*.css` carried three: eleven components
reach for Tailwind's `transition-colors` and one for `animate-pulse`, and each emits Tailwind's
own easing rather than ours. Nothing in the repository compiles the stylesheet — not `vitest`,
not `tsc` — so there was no test that could have been wrong about this, which is a different
thing from a test being wrong.

Found by `npm run build` followed by `grep -o 'cubic-bezier([^)]*)' dist/assets/*.css | sort -u`.
That command is now in `dashboard.md` §8, because it is the only place the claim is checkable and
it needs a production build, so it cannot live in the unit suite.

Fixed with two `@theme` overrides — `--default-transition-timing-function` and `--animate-pulse`
— rather than by rewriting twelve call sites, so the next `transition-colors` somebody types is
right without them knowing any of this happened.

**The guard needed comment-stripping on its first run**, and that is worth a line. Both initial
failures were the guard catching the *documentation* of the curves that had just been replaced —
this file's own comments quote the old values, which is the habit the rest of this repository
asks for. A scan that cannot tell a declaration from prose punishes writing down what you
changed.

## Publishing nothing, with every process green — 2026-08-30

Plan 4 phase 1. Six guards across three files, and the entry worth reading is the one at the
bottom about what none of them could have caught.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-30 | `test_emit.py` "the artifact never names an output directory" | `outdir = null` → `outdir = 'results'` — the cheap, tempting default almost every nf-core pipeline ships | failed | `the artifact must declare the hole`, plus the golden diff showing the exact line |
| 2026-08-30 | `test_emit.py` "publishing is off when nobody said where" | restored `enabled: { params.outdir != null }`, the closure form that shipped first | failed | `assert 'enabled: params.outdir != null,' in …` |
| 2026-08-30 | `test_launcher.py` "the launcher says where outputs go" | deleted `--outdir` from `command()`'s argv | failed | `nothing would be published at all` |
| 2026-08-30 | `test_launcher.py` "the destination is a command line param and not the site config" | moved `params.outdir` into `site_config()` — the form that reads correctly and does not work | failed | `in site.config this is read too late to enable publishing, and it fails silently` |
| 2026-08-30 | `test_launcher.py` "wiener never asks a person for an output directory" | dropped `- SUPPLIED_BY_WIENER` from `declared_holes` | failed | `assert {'gtf', 'input', 'outdir'} == {'gtf', 'input'}` |
| 2026-08-30 | `test_results_route.py` "a run that published nothing is not a run that cannot publish" | made `published` always `True`, collapsing three absences into one | failed | `nothing has been launched, so nothing can be said` |
| 2026-08-30 | `test_results_route.py` "results are scoped to a lab" | removed the `repository.run(...)` lookup that enforces `lab_id` | failed | `assert 200 == 404` |

### What no test caught, and what did

**`publishDir` shipped with `enabled: { params.outdir != null }` and published NOTHING.** All five
processes ran green, the stub gate reported PASS, every unit test passed, `nextflow config`
printed the directive correctly, and `.nextflow.log` contained no mention of publishing at all.
Nextflow evaluates `enabled` when it reads the config and never calls a closure handed to it.

**What found it was `ls results/`.** Not a test — there is no test in this repository that could
have had an opinion, because the behaviour lives in Nextflow. This is the W1/W2 pattern for the
third time: defects found by running the thing and looking at the output, none by a test written
to pass.

**Then the fix was wrong too, in a way only a second run could show.** `enabled: params.outdir
!= null` is an expression evaluated while the `process {` scope is read — so it sees a
command-line `--outdir` (injected before parsing) and **not** a `profiles { stub_data { params
.outdir = … } }` (read afterwards). The first correction moved the destination into the two gate
profiles, which is where it reads most naturally and where it silently does nothing. Measured:
profile + expression published nothing with every process green; CLI + expression published 41
files. The destination now lives on the command line in both `gates.py` and Wiener's launcher.

**Three experiments, written down so nobody repeats them:** a closure `enabled` never fires; a
lazy `saveAs` guard publishes correctly *but still creates a directory called `null`*, because
Nextflow resolves the path before calling it; only an expression `enabled` plus a CLI param gets
both branches right. Verified: `--outdir` publishes 41 files, and no destination at all leaves no
`results/` and no `null/`.

**Every revert above was verified to land** — `grep -c` on the edited file before the run was
believed. Two of them did not land on the first attempt, which is the miss this ledger recorded
earlier the same day.

## The front door, and a bar that cried wolf — 2026-08-30

Plan 4 phase 2. The Overview rebuilt, plus a palette migration the plan did not contain.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-30 | `test_drafts_service.py` "a choice a person made is not a choice waiting on one" | deleted the `why.source` branches from `_provenance_of`, so tier 4 is counted raw | failed | `assert 0 >= 4`, printing `Provenance(... open=5, by_person=0)` |
| 2026-08-30 | `test_drafts.py` "the listing never resolves" | held green with `materialise.ir_of` / `goal_of` patched to raise | passed, which IS the assertion | the listing reads the stored artifact |
| 2026-08-30 | `test_runs_routes.py` "an uploaded artifact records which pipeline it is" | removed `pipeline_digest=pipeline_digest(artifact_id)` from the upload | failed | `the column is decoration again` |
| 2026-08-30 | `test_runs_routes.py` "the board hands back the join key" | the same revert | failed | `the board cannot join a run to its pipeline` |
| 2026-08-30 | `test_by_pipeline.py` "a median needs enough runs to be one" | replaced `len(values) >= floor` with `if values` | failed | names the digest and the median it should not have reported |
| 2026-08-30 | `test_attention.py` "the mendel half reports the lab's own pipelines" | pointed a `Call` at `/forge/contracts/nf-core/star/align@1.11.0` | failed | `it leads to the page that can answer it` |
| 2026-08-30 | `Home.test.tsx` "is SHORTER when nothing is happening" | restored a *"Nothing is waiting on you — the instance is idle"* card to the NOW band | failed | `expected <p …(1)></p> to be null` |
| 2026-08-30 | `tokens.test.ts` "names no colour outside the token file" | wrote `bg-white border-[#DCE2DF]` into `Shell.tsx` | failed | names **both** spellings and the file |

### The bar cried wolf, and only the data showed it

**Counting raw tier 4 reported five things needing a person on a pipeline where one did.** A
hand-drawn graph records every step as `tier: 4, source: human` — a person chose it, and
`MD0220` says `source: human` is precisely what CLEARS a review. The artboard's three-band bar
was drawn against pipelines the *resolver* built, where that case does not arise.

Crying wolf is the same failure as hiding. Invariant 6 flags tier 4 so that a flag means
something, and a bar that flags four settled choices teaches people to ignore the one that
matters. The service now reports five numbers — `settled`, `measured`, `open`, `by_person`,
`by_model` — and keeps the last two apart because the 4→5 schema bump exists so an
agent-assembled pipeline does not read as one a person drew by hand.

Found by writing a test against a real kept artifact and reading what came back, not by argument.

### Three defects that only rendering could find

The page was built, served against fixtures and **looked at**. Three defects survived a green
suite:

- **The `flow` marker had `grow`, so it filled the whole remainder** — saying *everything not yet
  done is running right now*. 9 of 24 done means 15 remain and a handful are in flight. The bar
  was claiming to know something it does not.
- **The running row was titled by its run id.** A run id is how the machine addresses it; what a
  reader recognises is the pipeline it is a run of.
- **No elapsed time**, which the artboard makes the second-largest thing on the band.

None is expressible as an assertion anybody would have thought to write in advance.

### A scan read prose as code, for the third time in one day

`reported.test.ts` failed on `home/Work.tsx` because a **comment** there cites `useSubmit.ts` by
name. That is the third occurrence on 2026-08-30 — `tokens.test.ts` tripped on a comment quoting
the curve it had replaced, `test_emit.py` on one quoting the broken `enabled:` form.

**A scan that cannot tell code from prose punishes writing down why**, and this repository asks
for that everywhere. Every scan added since strips comments before matching, and the rule is in
`reported.test.ts`'s own header so the fourth one starts there.

### What made the palette migration cheap, now guarded

Moving the whole product to Observatory touched `tokens.css`, one `@theme` mirror and **nothing
else** — because not one component names a colour. No hex, no `rgba(`, no `bg-slate-700`. That
held by convention alone; a single `#fff` would have been invisible on a light ground and a hole
in a dark one. `tokens.test.ts` now checks all three spellings, because a palette leaks in three
ways and blocking two just moves the leak.

## The builder's shell, and a rename that would have deleted the pipeline — 2026-08-30

Plan 4 phase 3a. The 2026-08-29 walk's conclusion was that *the modelling is sound and the
surface is not*; these guards hold the surface.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-30 | `Shell.test.tsx` "names the pipeline you opened, never another one" | put the literal `RNA-seq spine` back in the header | failed | `expected 'RNA-seq spine' to be 'atac-peaks'` |
| 2026-08-30 | `Shell.test.tsx` "can add a step without a pointer" | removed `role` and `tabIndex` from the palette row | failed | `expected null to be 'button'` |
| 2026-08-30 | `Shell.test.tsx` "says the verdict is being rechecked…" | made the stale branch unreachable in `Status` | failed | `expected 'valid' to match /checking/i` |
| 2026-08-30 | `Shell.test.tsx` "offers exactly one control per action" | — held green; it is the GENERAL form of a defect this screen had twice | passed | two enabled controls sharing a name is the assertion |

### A rename that would have deleted the pipeline

**Caught while writing it, not by a test.** `PUT /drafts/{id}` writes `{graph, name}` as one
document, and the first `rename()` sent `{ nodes: [], edges: [] }` because the hook did not have
the graph to hand. It would have **saved an empty graph** — deleting somebody's pipeline while
appearing to relabel it.

No test would have caught it, because nobody writes a test asserting that renaming does not
delete. The signature now takes the graph, and the reason is on the function.

### Three things that were true in a comment and false in the product

Each had been written down, correctly, and nothing checked it:

- **`useGraph` has taken a `save` callback since 3E and no caller ever passed one**, so the
  5-second autosave had never fired. `useKeep`'s docstring said exactly this. It matters more
  than a missing feature: the argument for collapsing Draw → Keep → Gate → Run into one *Run* is
  *drafts already autosave, so Keep is an implementation detail wearing a button* — a **false
  premise** until this phase made it true.
- **`useBuilder` has returned `settling` since 3E**, documented as *only for a quiet indicator*,
  and no surface ever rendered it. That is the marker the walk found missing when the verdict
  described a deleted node for 2–3s.
- **`/build?draft=<id>` was ignored.** Phase 2 linked to it from every row of the front door's
  *by pipeline* table, and every one of those links opened the canonical spine.

### `freeSpot` was correct and deleted anyway

The walk found two steps landing on identical coordinates. `freeSpot` looked guilty — and its
docstring promised *two additions never land on top of each other*, which was true of what it
was given. It was **guessing**: it walked a grid for a cell nothing had claimed *yet* and wrote
the guess in before `dag-core` had ever seen the new node.

`dag-core` already places the whole graph without overlap, by construction. So `addAt` stopped
guessing rather than being handed better arguments, and `freeSpot` went with its three tests —
`useBuilder`'s own header says layout stays in Python *so the canvas is as deterministic as the
emitted `.nf`*, and a client-side placement guess was the one thing on that screen quietly
contradicting it.

### Four defects that only rendering could find

Built, served against fixtures, and looked at — at 1400px and at 900px:

- **An empty pipeline reported *100% settled without judgement*.** `EMPTY_VIEW` carries
  `settled_share: 1`, which is arithmetically defensible and reads as congratulation above a
  blank canvas. A proportion of nothing is not a proportion.
- **`1 to decide` was rendered twice**, eighteen characters from a status line saying `1 value
  needs you`. One fact, two renderings, and a reader has to work out which is authoritative.
- **The grid was permanent.** `Canvas` defaulted `grid={true}` with an argument for it — *a grid
  is an invitation* — and `impl-geom` answers it: the invitation belongs to the gesture. It now
  appears while a node is moving, and the run graph still gets none.
- **Stacked, both panels kept their desktop widths**, leaving a 232px palette with 660px of dead
  space beside it, and the canvas collapsed to no height at all. `Side` sets its width as an
  inline style because it is drag-resizable, and an inline style beats a class.

### One caught by React's rules rather than by a tool

The empty-pipeline guard was first written as an early `return null` **above** a `useTiers()`
call — a rules-of-hooks violation `tsc` does not catch and `oxlint` did not flag. Moved below
the hook. Worth a line because the failure it produces is a crash on a state nobody tests: the
*second* render after the graph empties.

## The picker's order is the resolver's — 2026-08-30

Plan 4 phase 3b, tasks 1 and 2.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-30 | `test_candidates.py` "the order is the resolver's own" | sorted `producers_of`'s result by contract id | failed | `STAR carries the higher registry priority and must come first`, printing the alphabetical order it got |
| 2026-08-30 | `test_candidates.py` "the closest fit comes first in both directions" | restored `-row.surplus` on the consuming sort | failed | names the rule it broke |
| 2026-08-30 | `Picker.test.tsx` "asks the question the port actually asks, states included" | dropped `states` from the query | failed | the URL no longer carries `states=coordinate_sorted` |
| 2026-08-30 | `norule.test.ts` "never parses a type signature in the browser" | replaced the server's `why` with `row.tool.split("[")[0] + " fits"` | failed | `expected [ 'Picker.tsx: splits a signature' ] to deeply equal []` |

### The guard `useCompatibility` asked for, in prose, for a week

That file's header says: *if a line here ever parses a signature — splits on `[`, compares type
ids, subtracts state sets — the rule that decides whether a BAM can feed featureCounts lives in
two places, and the second one is invisible to the agreement test. That is the drift this
repository has paid for twice.* It ends **"A test asserts the absence."**

No test asserted the absence. `norule.test.ts` does now, over every non-test file in `build/`,
comment-stripped — and it caught the shape immediately when one was introduced deliberately.

This is the same finding as 3a's three comments-that-were-true-about-code-that-did-not-run,
arriving from the other side: **a comment that claims a guard exists is worse than one that does
not**, because it stops the next person looking.

### I sorted it backwards and my own docstring caught it

`consuming()` orders by how specifically an input asks. `surplus` there is how much **looser**
the input is than what you have — an input naming `[trimmed]` scores 0 against trimmed reads, one
taking anything scores 1 — so the closest fit is the smallest number, and `-row.surplus` put the
vaguest first.

Found by printing the real registry's answer and reading it, against a docstring written minutes
earlier that said the opposite. Not by a test; the test came after.

### Two identical-looking rows were both correct

The probe printed `FASTQC` twice for *what accepts fastq.reads*. It reads as a deduplication bug —
`registry.producers_of` carries a comment about exactly that failure on the other side — and it is
not: `comeni/profile/fastqc` and `nf-core/fastqc` are two contracts declaring one process name.

The finding is for the **picker**, not the service: a row cannot be identified by its process, so
it shows the contract id beside the tool. A test holds it, because the next reader will see two
identical lines and reach for a `set()`.

## The builder's surfaces, and a boundary drawn by a guard that fired — 2026-08-30

Plan 4 phase 3b, tasks 3–7.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-30 | `Browse.test.tsx` "shows a tool under EVERY role it declares" | grouped by `m.roles[0]` again | failed | cannot find `qc per sample · 1` — the second role's whole group is gone |
| 2026-08-30 | `Swap.test.tsx` "shows the consequences before anything is applied" (and two more) | made choosing a candidate call `onApply` directly | 3 of 4 failed | *shows, then asks* collapses to *does* |
| 2026-08-30 | `norule.test.ts` "offers no control that takes a filesystem path" | gave the picker's search a `placeholder="a path to the reference file"` — verified landed with `grep -c` | failed | `"Picker.tsx: a control asking for a path"` |

### The guard fired on real code, and that is how the boundary got drawn

The invariant-15 guard's first run caught **`Submit.tsx`** — `placeholder="a path on the machine
that runs this"`. It reads like a violation of *no input accepts a sample identifier, filename or
path*, and it is not: the run sheet is where a laboratory supplies **its own** data, and those
values go to Wiener as a **run's** parameters. They fill the artifact's declared nulls and never
enter the graph or `pipeline.yml`.

Invariant 15 is about what **Mendel** receives — the `Goal` holds a shape — and a run is the far
side of `execution-boundary.md`. So the guard carries an allowlist of exactly one file, named,
with that reason, the same shape as `artifacts.SUPPLIED_BY_WIENER`.

**A guard that fires on correct code is not a false positive if it makes you write the boundary
down.** Before this, that distinction lived in three design documents and nowhere in the code.

### Two more found by looking at the built page

- **335px of dead ground beside the rail.** `.builder` still declared **five** columns — a
  leftover from when a palette and its grip sat on the left — for three children, so the last two
  sat empty and the canvas was sized `auto` instead of taking the space. The CSS edit meant to fix
  this had been written into a patch script that only opened `Builder.tsx`, so it silently did
  nothing. **A `.replace` whose result is never asserted is a `.replace` that may not have run** —
  the same lesson as the reverts, one layer along.
- The provenance bar's *100% settled without judgement* on an empty pipeline, carried from 3a and
  fixed there; noted because the shape recurred.

### A missing array took the whole builder down

Adding `SettingView.premise` crashed `Settings.tsx` on a fixture that predated the field —
`setting.premise.length` on `undefined`, inside a render, which unmounts the tree. The fixture was
wrong **and** the component was fragile: a payload cached before the field existed would do the
same to a real user. It reads `?? []` now. A screen lost to a missing array is a worse failure
than a premise not shown.

### What was NOT looked at

The port picker, the browse overlay, the swap panel and the artifact view are covered by
**component tests and a real-registry probe of the service behind the picker** — and none has been
opened in a browser. Headless Chrome cannot cheaply drive the clicks that reach them.

That is the debt W1 recorded as `[~]`, recorded the same way. Every phase this session found
defects by rendering that a green suite could not, and these four have not had that pass.

## What the pipeline needs from you, drawn — 2026-08-30

Plan 4 phase 3b, task 5's second half. **Added after the operator asked whether it was actually
needed**, against a claim of mine that it was "a layout change of the same class as the arc
field". That claim was wrong and worth recording as wrong.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-30 | `Sources.test.tsx` "draws a socket for an input fed from outside, and only for that" | removed the `wired.has(...)` check, so a wired input also grew a socket | failed | `expected 2 to be 1` |
| 2026-08-30 | `Sources.test.tsx` "carries a TYPE and offers nothing to type into" | — held green; it is invariant 15 drawn | passed | no `input`, `textarea` or `select`, and no `/` anywhere in the socket |

### The claim that was wrong, and how

I said drawing typed input sockets was the same class of work as the three-layer arc field, and
deferred both. Checking rather than asserting:

- **The arc field** is decorative ambience with no data behind it.
- **A socket** carries information a person needs — *what this pipeline requires of me* — and the
  data was **already in the browser**. An input is entry-fed when it is `met` and no wire targets
  it: a question about **edges**, not about types, so deriving it duplicates no rule.
  `useCompatibility.ts`'s warning is about type signatures; this counts arrows.

`Sources.tsx` is ~90 lines, touches neither `dag-core` nor the API, and needed no new endpoint.
**Two things sized as equal because they were both "not built" were not remotely equal**, and the
only reason the difference surfaced is that somebody asked.

### The defect it replaced was worse than drawing nothing

An entry channel drew a **wire stub running off the left edge, with a clipped label and no
terminus**. The canvas said *something feeds this* and never what — so the only way to learn what
a pipeline required was to press Run and read the sheet.

### And then the sockets were invisible

First render put them at **x = −200**: `dag-core` lays out from x≈40, a socket sits to the left of
its consumer, and the view opens at origin. The pipeline looked complete with its inputs simply
off-screen, hinted at by a dashed line vanishing at the edge — which is the *original* defect
wearing a better costume.

Fixed by moving the **camera**, not the layout. An entry channel is not a node, and giving one a
position in `dag-core` would make the canvas and the emitted `.nf` disagree about what a step is.
`reset` returns to the same place, so pressing it does not re-hide them.

**Found by looking at the built page**, for the fourth time this session.

---

## What a run cost, and which of those numbers is honest — Plan 4 phase 4, 2026-08-30

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-30 | `test_series.py` "a running task does not release at the edge" | closed every open interval at `max(to_ms)` | failed | `the running attempt still holds its reservation / assert 0.0 == 6.0` |
| 2026-08-30 | `test_series.py` "there is no memory over time curve" | added a `peak rss` curve summing `peak_rss_bytes` | failed | `assert not True` |
| 2026-08-30 | `test_series_route.py` "never folds the event stream" | swapped `repository.attempts_of` for `projection.state_of` — verified landed by `awk`-slicing the function and counting | **passed, proving nothing** — then failed once the guard was fixed | `AssertionError: the series folded the event stream` |
| 2026-08-30 | `test_signals.py` "never names a cause" | made `signal_of(137)` return `"SIGKILL — killed by the OOM killer"`, verified landed with `grep -c` | failed | `the gloss names a cause: 'oom'` |
| 2026-08-30 | `test_attempt_history.py` "asked beside touched" | dropped `memory_bytes` from `AttemptOut`, verified landed inside `run_tasks` with `awk` + `grep -c` | failed | `and the reservation travels with the peak, which is the pair the panel needs` |

### The inert guard, arriving by the route CLAUDE.md names by hand

`test_the_series_never_folds_the_event_stream` was written to patch `projection.state_of` and
raise. It **passed against a route reverted to fold every event** — because `runs.py` does
`from wiener_api.services.projection import state_of`, and `from x import f` binds past a later
patch of `x.f`. That gotcha is in `CLAUDE.md` under its own bullet, it is in this repository's
conftest as a comment explaining why one fixture patches one module rather than two, and it
still landed.

What is worth carrying is **why the revert was believed**. The revert itself was verified — the
folding line was confirmed present inside `run_series` by slicing the function with `awk` and
counting, which is the discipline this ledger added after a `.replace` silently did nothing.
Landing the revert and watching the guard are two different checks, and only the first had a
habit behind it. **A verified revert with a green guard is a finding, not a formality**; the run
that says *passed* there is the whole point of doing it.

Both spellings are patched now, so neither import style escapes.

### Two members, and the absence of a third is the design

`Kind` is `exact | derived`. A peak does not distribute over a window at all — summing
`peak_rss_bytes` across live attempts describes an instant that never happened — so there is
**nowhere in the type** to record a curve whose shape cannot be trusted. That is a stronger
guarantee than a comment asking nobody to try, and `test_there_is_no_memory_over_time_curve`
asserts the same thing from outside, including that `Kind` has not grown a third member.

It is the tempting one. It is the number everybody asks for, and every dashboard in this space
draws it.

### A scan broad enough to hit its own rationale

`test_it_never_names_a_cause` first forbade the word `because` in `signals.py`. It caught the
sentence *"Absent rather than `"signal 43"`, because a made-up name reads as knowledge"* — the
docstring explaining the design the scan exists to protect.

A scan that fires on its own reasoning is a scan that gets deleted rather than obeyed. The list
is now words that name a **failure cause** — `oom`, `out of memory`, `ran out`, `killed by`,
`caused by`, `exceeded`, `the reason` — and it was watched rejecting the actual sentence
somebody will one day want to add.

### What was NOT looked at

Nothing here is drawn. Phase 5 draws it, and the browser pass is owed at the end of all phases
by the operator's own sequencing. `bin_ms` is a **suggestion the renderer has not yet taken**,
and the sweep it sizes is exact — if a chart ever bins first, the reservation curve stops being
exact at every breakpoint and no test in this phase would notice.

---

## The runs screens, and a scan that had to be told what it may quote — Plan 4 phase 5, 2026-08-30

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-30 | `curve.test.ts` "never draws a derived curve smooth" | replaced the `H`/`V` step with a cubic bezier through each interval's midpoint — verified landed with `grep -c` | failed | `expected 'M0.0 33.3C25.0 33.3,25.0 0.0,50.0 0.0…' not to contain 'C'` |
| 2026-08-30 | `Failure.test.tsx` "authors no cause of its own" | added `exit === 137 && " — killed by the OOM killer, try increasing memory"`, verified landed with `grep -c` | failed | `expected 'star_align (sample_07) exited 137 on …' not to contain 'oom'` |
| 2026-08-30 | `Board.test.tsx` "never puts a delta under a run that has not finished" | let a live row compute its delta against `Date.now()` — verified landed by counting `of ~` down from 2 to 1 | failed | the running row rendered a percentage where `of ~1m 04s` belongs |

### The scan had to be told what it is allowed to quote

`Failure.tsx`'s no-cause guard first scanned the **whole banner** for cause-words. The banner
renders Nextflow's own `errorReport`, and this repository's fixture for it reads *"an oom-kill
event was detected"* — so the scan fired on the record the panel exists to show.

Quoting the record is what the banner is **for**. Authoring that sentence is what it must never
do. A scan that could not tell the two apart would have forced the panel to censor the record to
stay green — the opposite of the rule it enforces — so it excludes the `failure-report` element
and covers only the panel's own words.

**That is the second time in two phases a scan fired on the thing it was protecting.** Phase 4's
`test_it_never_names_a_cause` caught the docstring explaining why an unnamed signal is absent.
Both were caught by running them; neither would have been caught by reading them. The pattern
worth naming: **a scan over prose needs a stated boundary between what the code says and what
the code quotes**, and picking cause-words without one is how it acquires a false positive on
its first honest input.

### A fallthrough mock, and one panel taking the page down

Adding `<Envelope>` to the run page made **six graph tests fail at once**. Three fixtures mock
`fetch` with a URL switch that falls through to a `RunState` for anything unrecognised, so the
new panel read `curves` off a shape that has none and threw during render — taking the header,
the failure banner and every tab with it.

Both halves were wrong and both are fixed. The fixtures now answer the `/series` route. And the
panel answers *nothing to draw* for a shape it does not recognise, because **there is no error
boundary above it**: one panel's throw is the whole run page, and a run that is hard to read is
better than a run that renders nothing.

### Two things that were fetched and drawn nowhere

`BoardSummary.by_pipeline` shipped in phase 2 and no row used it. `TaskOut.history` shipped in
phase 4 and no panel used it. Both are now on screen, and both were found by reading the plan's
own constraints rather than by any test — nothing fails when a correct number is simply not
rendered, which is the same class of silence as `--hover` being referenced five times and
defined nowhere.

### What was NOT looked at

**Still nothing in a browser.** Everything in Plan 4 — the builder's four surfaces, the typed
sockets, the Overview's three states beyond what was rendered in phase 2, and now the envelope,
the escalation and the board's comparison — has component tests and no browser pass. It is the
last item on phase 5 and the operator sequenced it there deliberately.

---

## The builder, rebuilt against its artboards — Plan 4 phase 6, 2026-08-30/31

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-31 | `test_layout.py` "a producer sits LEFT of its consumer" | swapped `x`/`y` back to the downward layout — verified with `grep -c` | failed | `samtools_sort is not left of subread_featurecounts` |
| 2026-08-31 | `test_geometry_agrees.py` "the canvas and the layout agree" | **nothing — it caught live drift on its first run** | failed | `geometry.ts NODE_W = 232, layout.NODE_W = 172` |
| 2026-08-31 | `geometry.test.ts` "computes a port's position nowhere but here" | put `NODE_H / 2` back into `Wires.tsx`, verified with `grep -c` | failed | `"./Wires.tsx derives a port offset of its own"` |
| 2026-08-31 | `Port.test.tsx` "a press that does not travel asks what could go here" | removed the click branch, verified with `grep -c` | failed | the picker was unreachable by single click again |
| 2026-08-31 | `useGraph.test.ts` "re-seeds a node nobody has moved" | restored `if (next[id] === undefined)`, verified with `grep -c` | failed | the re-ranked sibling kept its old position |
| 2026-08-31 | `Canvas.test.tsx` "shows no grid at rest" | pinned `opacity: 1`, verified with `grep -c` | failed | a permanent grid, which `n-bcanvas` calls the loudest hobby-editor signal there is |

### The guard that was named in a comment and never written

`frontend/src/build/geometry.ts` duplicates `dag_core.layout`'s constants — a deliberate cost,
because the server computes the canonical arrangement and the browser owns a node's position
while you drag it. Its header said the cost was paid for:

> …it is bounded — six numbers — and `test_the_canvas_and_the_layout_agree_on_geometry` holds
> them together from the Python side **rather than trusting the comment**.

**There was no such test.** A search of the repository for that name returns nothing. The two
files had been free to disagree for two plans, and they did: `NODE_W` was 232 in the browser and
172 in Python by the time anybody looked. The guard exists now, under the name the comment used,
and it failed on its first run against the live mismatch.

This is the second time in three days — `useCompatibility.ts` ended *"A test asserts the
absence"* and no test asserted the absence. **A comment claiming a guard is worse than no
comment, because it stops the next person looking.**

### A defect that only looking could find

Adding `samtools/index` downstream of `samtools/sort` made it a **sibling** of
`subread/featurecounts`, and featurecounts vanished from the canvas. The saved draft was correct
throughout — six nodes, both edges, checked against the API — so every test in the suite was
green about a picture that had lost a step.

`seed` placed a node **once per node, ever**, so a re-ranked layout could not move a node the
person had never touched. The rule it was protecting is real and still holds: a re-layout must
not move a box under somebody's hand. What it was missing is that **being drawn somewhere is not
being put there.** `moveNode` now records what a person actually dragged.

That is `impl-walkbugs`' *EVERY STEP LANDED ON IDENTICAL COORDINATES — two nodes, one visible*,
arriving through a door nobody had closed.

### An operator decision reversed, deliberately and in writing

The 2026-08-19 request was that input and output ports be **different shapes**, because the
design left direction to be inferred from which edge a port sat on. That reasoning was about a
**downward** graph, where top and bottom carry no meaning anybody arrives with. Left-to-right
does: left is in, right is out. The direction is now also *drawn*, as `◀`/`▶` beside each type
on the node.

`Restored.test.tsx` keeps the requirement — a reader is never asked to infer a direction — and
drops the shape that used to satisfy it. Fourth restatement of that entry, which is what that
file is for.

### What was NOT looked at

Tasks 5 and 6 are open, and so is the **chrome**: the title row, the provenance bar, the
CANVAS/ARTIFACT toggle, the Run button and the right rail are all still Plan 3C's design, and the
wire labels overlap mid-canvas. The plan was written around the canvas and the frame around it
needs the same pass.

## The modules move into the layer — Plan 5A phase A1, 2026-08-31

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-31 | `test_digest.py` "the layer digest covers a tool's own source" | dropped `_in_module` from `_declared` | failed | `one byte of a vendored main.nf moved and the layer digest did not` |
| 2026-08-31 | `test_digest.py` "the module clause is by directory and not by extension" | `_DECLARED_SUFFIXES += (".nf",)` — **the tempting fix, which passes the guard above** | failed, and alone | `a helper script beside main.nf changed and the layer digest did not` |
| 2026-08-31 | `test_digest.py` "a dotfile inside a module is the module's and is covered" | moved `_in_module` **after** the dot rule — the original ordering | failed, and alone | `the pinned conda environment changed and the layer digest did not` |
| 2026-08-31 | `test_module_kind.py` "upstream's own meta.yml is not read as declared data" | dropped `not _in_module(...)` from `_files` | failed | `MD0010: …/module/meta.yml does not say what it is` — on every vendored module at once |
| 2026-08-31 | `test_vendor.py` "check catches a hand edit" | `check` returned `ok` without comparing the digest | failed | `- edited / + ok` |
| 2026-08-31 | `test_registry_submodule.py` "the message counts the kinds" | removed `"module"` from `_KIND_OF` | failed | `a declared kind has no singular spelling, so no file can ever declare it and MD0010 will not offer it` |

### Two of these are about the same trap, and the second row is the one that matters

The layer digest now covers executable code, and **partial coverage is worse than none**: it
reads as a guarantee, so re-vendoring a module at a different commit would leave the pinned
digest untouched while the emitted pipeline changed behaviour, with its provenance apparently
intact.

The obvious fix is `_DECLARED_SUFFIXES += (".nf",)`, and it **passes the first guard**. It is
the blocklist mistake wearing the other hat: nf-core modules already ship `.py`, `.sh` and `.R`
helpers beside `main.nf`, and a laboratory's own process may ship anything. The second guard is
what makes the extension shortcut fail, and it was watched doing exactly that — one failure, not
two.

### A guard that had been passing on a digit in `/tmp`

`test_the_message_counts_the_kinds_rather_than_asserting_a_number` asserted
`str(len(DeclaredKind))` appeared in `MD0005`'s text. comeni-registry#1 had already rewritten
that message to say *"no `.yml` or `.yaml` file in it"* — **it names no count at all**. The test
passed anyway, for two plans, because `tmp_path` is `/tmp/pytest-of-<user>/pytest-<n>/…` and the
digit it was looking for was in the path. Adding a sixth kind turned `5` into `6` and the
accident stopped landing.

Nobody found this by reading it. It surfaced as a failure in `make check` while adding a kind,
which is the only reason it is in this file rather than still green. The property is still worth
holding, so it moved to the message that genuinely derives its list — `MD0010` enumerates
`_KIND_OF` — and it was then watched failing against a kind with no singular spelling.

That is the third instance of this class in a week: a guard that passes on the code it was
written to reject (W2), a comment claiming a guard that was never written (Plan 4 phase 6), and
now a guard passing on an accident of its fixture path. **Watch it fail, and read what it
matched.**


## The layer carries the module — Plan 5A phase A2, 2026-08-31

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-31 | `test_conformance_verb.py` "a contract that disagrees with its module exits 1" | `blocking = []` in `_conformance_verb` | failed | printed the `MD0101` and exited 0 |
| 2026-08-31 | `test_conformance_verb.py` "a contract with no module is reported and does not fail the run" | `unverified = []` | failed | `0 contract(s) checked … 12 unverified` became `12 checked, 0 unverified` |
| 2026-08-31 | `test_compose.py` "the registry and the vendored modules reach the api" | **nothing — it now asserts the absence** | n/a | the mount is gone and the test says so, naming why a second root is the defect |
| 2026-08-31 | `mendel conformance` end to end | changed `nf_process: STAR_ALIGN` to `STAR_ALIGNMENT` in the shipped layer | exit 1 | `MD0101 … process 'STAR_ALIGNMENT' is not what this module declares`, naming `registry/tools/nf-core/star/align/module/main.nf` |

### The check that mattered was a count, and it was measured before anything moved

**12 contracts, 12 verified, 0 unverified — before and after.** That is not a test; it is a
measurement taken on the unmodified tree and repeated afterwards, and it is the one thing that
could have gone silently wrong. A conformance check that finds no module source reports
`MD0100 unverified` — a **diagnostic**, not a crash — so a move that lost every module would
have been a green suite with every contract quietly downgraded, and no existing test would
have said a word.

`git status --ignored` in the registry was the second such measurement: `build/` in a
`.gitignore` swallowed `vendor/modules/nf-core/hisat2/build/` once already, and that directory
moved in this phase. The registry has no `.gitignore` at all, and `hisat2/build/module/main.nf`
was confirmed staged by name rather than by hoping.

### Two guards were rewritten because their premise was gone

`test_every_contract_points_at_vendored_module_code` joined `vendor_root / f"{nf_include}.nf"`
— a path computation over two repositories. It is a lookup now, through the same `module_path`
conformance uses, so the guard and the thing it guards cannot disagree about which modules are
readable.

`_build_with_no_module_source` pointed `--root` at an empty directory, because module source
lived under `<root>/vendor` while contracts came from `--registry`. There is no second root, so
it builds a layer holding the declarations and **not** the code — which is a laboratory wrapping
bare containers, the case `MD0100` is actually for, and closer to real than what it replaced.

**Neither was repointed.** A guard whose premise has been deleted and whose call is patched to
compile again is a guard that has stopped watching anything, and this repository has now found
three of those in a week.


## The layer is arranged the way it says it is — Plan 5A phases A3 and A4, 2026-08-31

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-08-31 | `test_dockerfile.py` "every workspace member reaches the image" | removed the `comeni-vendor` COPY line | failed | named the package and the `Distribution not found at: file:///app/packages/<x>` the build would print |
| 2026-08-31 | `test_registry_layer.py` "the manifest places every kind that exists" | removed `rule:` from `layout:` | failed | `declared and unplaced: ['rule']` |
| 2026-08-31 | `test_registry_lint.py` × 7 | each of the seven checks in `lint()` replaced with `[]`, one at a time | failed | **one test each, no overlap, nothing inert** |
| 2026-08-31 | `test_module_kind.py` "the layer that wins the contract wins the module" | keyed `Module` on id+sha instead of the module key | failed | `KeyError: 'nf-core/star/align'` |

### The Dockerfile had been broken since A1, and `make check` cannot see it

`docker build` died on `Distribution not found at: file:///app/packages/comeni-vendor` — a
package added in A1 and never added to a hand-maintained COPY block. The file's own comment
says *"a missing line here fails the build with `Distribution not found`, which is how this was
found"*; that was `dag-core`, and `mendel-ai` before it. **Third occurrence**, and the reason it
recurs is that the CI lane builds no image, so the only thing that has ever caught it is a person
running the build.

It is a guard now, in both directions, with a guard-of-the-guard for a regex that matches
nothing — the `test_every_package_is_classified` shape applied to a second hand-maintained list.

### A guard that would have been inert, caught before it shipped

`registry_lint` was written with a `Finding` class of its own. `test_diagnostics_ownership.py`
matches exactly two emission shapes and says so — *"there are only two"* — so a positional
`Finding("MD0014", …)` was **invisible to it**, and six codes were declared, documented,
answerable by `mendel explain`, and emitted by nothing the scan could see.

That scan caught it, which is the system working: `test_every_declared_code_is_emitted` failed
naming all six. `Finding` was deleted rather than the scan widened — `Diagnostic` already exists,
already validates its `code` against the registry at construction, and a third shape would have
put the next author back in the same position.

### Seven checks, seven reverts, one test each

`lint()` composes seven independent checks and all eleven tests passed on the first run, which is
exactly when a suite deserves to be doubted. Reverting each check in turn — `found += []` — and
recording which tests noticed produced a clean diagonal: every check has one test, no test
covers two checks, and no check is unwatched. That is a stronger statement than "the tests pass",
and it took one script.

### `test_draft_labels.py` — a label reaches nothing (Plan 5B phase 1.2)

**The revert.** `materialise.ir_of` composes each node's `selection.reason`. Threading the
drawing's labels into it —

```python
reason=f"{who} in the builder rather than resolved from a goal"
+ "".join(f" ({l.label})" for l in graph.labels if l.key.startswith(node.id + ".")),
```

— is the smallest change that makes a label matter, and it is the shape somebody would actually
write while meaning well: a reason that quotes what the person called the thing.

**What printed.** Two of the six failed and four passed, which is the right diagonal:

```
FAILED tests/test_draft_labels.py::test_the_artifact_is_byte_identical_too
FAILED tests/test_draft_labels.py::test_no_label_text_appears_anywhere_in_either_output
E  'the matrix we are after' is contained here:
E    otation) (the matrix we are after)
```

**What did NOT fail, and why that is recorded rather than fixed.**
`test_two_drafts_differing_only_in_labels_emit_the_same_nextflow` passed under this revert,
correctly: a `reason` reaches `pipeline.yml` and never the workflow. The leak that test exists
for — a label reaching a *channel name* — **cannot be built in phase 1**, because `Pipeline` has
no field to carry a label at all, which is what
`test_the_label_is_not_on_the_artifact_s_type_at_all` asserts. It becomes constructible in phase
2, when `Channel.name` arrives.

So it was watched a weaker way, and the weakness is stated rather than glossed: a probe replaced
`emit._channel_name` between the two emissions and the comparison went `True` → `False`. That
proves the assertion is live rather than comparing two constants — it does not prove the guard
catches the defect, and it will not until phase 2 can produce one. **A guard that has only been
shown capable of failing is not a guard that has been watched failing**, and conflating the two
is how `test_the_batching_is_real` shipped green over an open hole in W2.

### `MD0020`, the registry version floor (Plan 5B phase 2.1)

**The revert.** `if self.requires_format > REGISTRY_FORMAT:` → `if False:` in
`LayerManifest._this_mendel_can_read_it`.

**What printed.** Two of eleven failed and nine passed — the diagonal a floor should have:

```
FAILED tests/test_registry_layer.py::test_a_layer_from_the_future_is_refused_by_name
FAILED tests/test_registry_layer.py::test_the_check_is_on_the_MODEL_so_every_reader_gets_it
E   Failed: DID NOT RAISE ValueError
```

The second is the one worth keeping. It writes `requires_format: 2` into a *copy of the shipped
registry* and calls `layers.load` on it — the reader that would otherwise emit the broken `.nf`
— so it fails if the check is ever moved from the model onto one call site. `layer_name`,
`mendel lint`, `Lockfile.of` and the loader all read the manifest through `LayerManifest.of`,
and a check in one of them is a check the other three do not have.

`test_the_shipped_registry_still_loads` and `test_an_equal_format_is_fine` passed under the
revert and are meant to: they hold the floor **down**. A floor set one too high is
indistinguishable from a broken loader at every call site, and neither test can catch that by
failing when the check is absent — only by failing when it is wrong.

### `MD0228`, a type may not name its own param (Plan 5B phase 2.6)

**The revert.** `if hardcoded:` → `if False:` in
`TypeDeclaration._an_entry_channel_names_no_param_of_its_own`.

**What printed.** Two of fourteen, and the other twelve are meant to survive it — they check the
substitution, the shipped registry, and the schema-6 migration, none of which the refusal
governs.

```
FAILED tests/test_channel_names.py::test_a_type_naming_a_param_literally_is_refused
FAILED tests/test_channel_names.py::test_a_template_that_also_names_one_literally_is_refused
E   Failed: DID NOT RAISE ValueError
```

**The second is the case worth having.** A half-migrated expression — `fastq.reads` reads its
param three times and somebody converts two — produces a channel that is *partly* addressable,
which is worse than either end state. A check written only against the fully-literal case would
pass on it.

**And the check was too broad on its first draft, which the existing fixtures caught rather than
a new test.** It refused any `entry_channel` without `{param}`, including `Channel.empty()` —
which hardcodes nothing, so there is nothing for a pipeline to have been deprived of. Ten tests
across four files failed, all of them fixtures using a param-free channel to exercise some other
diagnostic. The spec's words are *"a literal `params.gtf`"*, and the check now looks for a
hardcoded name rather than for a missing placeholder.

That is the second time in this plan that the thing which caught an over-reach was an existing
test using the feature incidentally, rather than a test written to police it.

### The channel order is the shape's, not the clicking's (Plan 5B phase 3)

**The revert.** In `mendel_resolver.materialise.channels_of`, the sort key

    return (*shallowest, types[group], tuple(ports))

became `return (tuple(ports),)` — ordering channels by their port keys, which begin with node
ids. That is precisely the defect spec §11.2 names, written the way somebody would write it
while meaning well: the port keys are right there, they are unique, and they sort.

**What printed.** Two of six, and they are the two the ordering governs:

```
FAILED tests/test_two_channels_of_one_type.py::test_the_same_pipeline_drawn_by_two_routes_emits_the_same_nextflow
FAILED tests/test_two_channels_of_one_type.py::test_a_split_channel_keeps_its_name_across_the_two_routes
```

The other four survive it and should: the default grouping, the split, the goal's sort, and the
routing check are all true under either order. A test that failed on all six would have been one
testing "something changed" rather than "this changed".

**Why the revert is not a straw man.** `useGraph.nextId` mints an id from the ids currently
*taken*, so adding two STAR nodes and deleting the first leaves `star_align_2` where drawing one
fresh gives `star_align_1`. Under the reverted key those two drawings emit different `params.*`,
and the person who redrew their pipeline finds their command line broken with nothing on screen
to explain it. Invariant 10 survives — the goals genuinely differ — which is exactly why this
needed a test rather than the existing determinism one.

**What the key does NOT claim.** It sorts on `(depth of the shallowest consumer, that consumer's
contract, the port name)`, then on type id, then on the sorted port keys. That last element reads
a node id and is the tie-break for two *isomorphic* consumers — two identical STAR nodes at one
depth, both consuming a GTF. Whichever way that falls, the two graphs describe the same
computation, so the tie is arbitrary rather than wrong. Written on the function rather than left
for somebody to find.


## A reference does not cap the run — Plan 5B phase 4.2, 2026-09-01

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-01 | `test_fan_out.py` "a step behind a reference runs on every sample too" | `_as_value` returning the expression unchanged — the emitter as it was | failed | `STAR_ALIGN ran on ['sampleA'] of ['sampleA', 'sampleB']` |
| 2026-09-01 | `test_fan_out.py` "every declared step reached every sample" | the same | failed | `SAMTOOLS_SORT ran on some samples and not others` |
| 2026-09-01 | `test_emit.py` golden | **nothing — the fix moved it, and 4.4 says it should** | n/a | two lines, both `.first()`, `ch_reads` untouched |

### This was live, and the stub gate said PASS

Reverted and run for real, with two sample pairs:

    2 TRIMGALORE (sampleA)
    2 TRIMGALORE (sampleB)
    2 STAR_ALIGN (sampleB)          <- sampleA is simply absent
    gate stub: PASS

`TRIMGALORE` takes one queue input and ran on both. `STAR_ALIGN` takes reads plus two
one-item reference channels, and a Nextflow process with several *queue* inputs runs as many
times as the **shortest** — so it ran once, on whichever sample the scheduler reached, and the
other was dropped with no error, no warning, and a green gate.

### The fixture is the finding

**One sample pair is why this survived.** With N = 1 the shortest channel is every channel, so
the defect is invisible to the only end-to-end test that runs a tool — the counts matrix was
correct, for one sample, and nothing said the other twenty-three were missing.

`materialise_stub_data` writes two pairs now. Two is the smallest fixture that can tell a value
channel from a queue of one, and everything above is vacuous with one — which
`test_the_fixture_really_has_two_samples` exists to keep true.

**A determinism test over the spine passes either way.** That is why this is a *run* rather than
an assertion about emitted text, and it is the third time this repository has met the shape: a
guard green on the code it was written to reject.


## An aggregator gathers, and an override is a decision — Plan 5B phases 4.3 to 4.5, 2026-09-01

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-01 | `test_fan_in.py` "an aggregator is called over the whole channel" | dropped `.collect()` from `_port_expression` | failed | `MULTIQC is called per sample: MULTIQC(FASTQC.out.zip)` |
| 2026-09-01 | `test_fan_in.py` "the contract declares the fan-in" | removed `cardinality` from MULTIQC's contract | failed, with the emitter one | both halves, so a failure says which end is wrong |
| 2026-09-01 | `test_scope_override.py` × 3 | the artifact drops the override's `Why` | failed | three, including the round trip through YAML |
| 2026-09-01 | `test_scope_override.py` × 2 | the artifact ignores the override and takes the default | failed | the `Why` and the emitted Groovy |
| 2026-09-01 | `test_scope_override.py` × 5 | **recorded a decision for a channel nobody overrode** | failed | `test_the_default_is_taken_and_recorded_as_nothing` |

### The egress guard refused the first design, twice, and was right both times

`IRChannel` was given a `Scope` and a bare `Line`. `tests/test_egress.py` said:

    IRChannel.scope: a bare `str` — annotate it with a `Mark`
    Extra items in the left set: ('IRChannel', 'why')

The first is a closed vocabulary quietly reopening on a payload. The second is bigger: a `Line`
there would have been invariant 14's **fifteenth** free-text field — a new author at a new
moment, which is the argument `ParamDecision.override_reason` had to make to become the tenth.

**That argument does not have to be made**, and noticing so is the whole value of the guard. A
scope override *is* a resolved value: something settled, at a tier, by somebody, for a reason,
against an axis. `ResolvedValue` is exactly that shape and its `reason` and `axis_reason` are
already fields 3 and 12. Nothing widens, no new type exists, and the tier is stamped by the
function every settled param already goes through.

### A box was ticked before the work was done

4.1's third bullet — *the override carries a `Why`, exits at a tier and appears in
`pipeline.yml`* — was ticked when 4.2 landed. 4.2 implemented the type's **default**; the
**override** and its `Why` were not written at all.

`CLAUDE.md` is explicit that a tick means *this step was carried out*. That one was a claim, and
it was made by a `head.replace("- [ ]", "- [x]")` over a whole section rather than by reading
what the section said. Ticking by range is how a plan stops being a record.


## The samplesheet — Plan 5B phase 5, 2026-09-01

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-01 | `test_input_form.py` "a samplesheet with one column is refused" | `if wants_table and len(per_sample) < 2` -> `if False` | failed, alone | MD0229 |
| 2026-09-01 | `test_input_form.py` "two channels reading one parameter" | `if twice:` -> `if False:` | failed, alone | MD0229 |
| 2026-09-01 | `test_samplesheet.py` "the refusal actually fires and names the id" | put the `+` back at the START of each continuation line | failed | *the refusal did not name the id — the message truncated* |
| 2026-09-01 | `test_samplesheet.py` end to end | **nothing — it is the checkpoint** | passed | `STAR_ALIGN (test) | 1 of 1 ✔`, and a BAM named for the row's sample |

### `nextflow lint` passed Groovy that meant something else

The duplicate-sample-id refusal is emitted into the pipeline, because that is where the table is
— Mendel never reads one. The first version put the `+` at the **start** of each continuation
line:

    error "samplesheet has duplicate sample ids: "
        + "${twice.join(', ')}. "

Groovy continues a statement when a line **ends** with an operator. A line *beginning* with `+`
is a new statement applying unary plus to a string, so the message truncated to *"samplesheet
has duplicate sample ids: "* — **with no ids at all**.

`nextflow lint` reported no errors, because it is valid Groovy. Only a run could tell, and only
because the run was done: two `nextflow run` invocations against a table with a repeated id and
one without. That is the same lesson `-stub-run` teaches about hollow inputs — **syntax is not
behaviour** — and it is now a test that runs Nextflow twice.

### An arm that would have refused every pipeline ever written here

`MD0229`'s second arm, as §5.2 specifies it, refuses *a non-samplesheet form with more than one
sample-scoped channel*. Every archived schema-5 artifact has three channels, three parameters,
and **no scope at all** — so migration gives them the `SAMPLE` default and that arm fires on all
of them. Twenty tests failed, including `wiener-core`'s, which load a v5 fixture to build spans.

Sharing a *scope* is not claiming a parameter twice. What the sentence was about is two channels
reading one **parameter** — a laboratory supplies one path and both silently read it — and that
cannot arise from a migration. The correction is in the code, on the diagnostic, and in
`test_an_archived_v5_artifact_still_loads`, which uses the v5 fixture precisely because a v6 one
would prove nothing.

### The checkpoint was run, not asserted

`--gate test` on a samplesheet pipeline, with real containers and the pinned public dataset:

    [3e/a44654] STAR_GENOMEGENERATE (genome.fasta) | 1 of 1 ✔
    [1a/5033ec] STAR_ALIGN (test)                  | 1 of 1 ✔
    results/star_align/test.Aligned.out.bam

`STAR_ALIGN` read its FASTQ **and its GTF from the same row**, which is the whole claim of a
samplesheet, and the BAM is named for that row's `sample` — the only place that name could have
come from. `-stub-run` could not have shown any of it: a stub never reads its inputs, so a
column wired to nothing is exactly as green as one wired correctly.

**The first attempt at this test failed for an unrelated and correct reason**, worth recording:
a graph taking a *prebuilt* STAR index gets no `test` profile at all, because
`genome.index.star` declares no `test_data` and the emitter is all-or-nothing about it. That
read as a samplesheet failure and was not one.

## `docs_status.py` — the honesty mechanism, 2026-09-02

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-02 | `tools/docs_status.py` via `make docs-status` | appended a marker naming no plan and saying nothing about what happens today to `docs/start/index.md` | failed, both problems fired | see below |

The defect:

    !!! warning "Not built yet"
        Nothing here yet.

appended to `docs/start/index.md`. `make docs-status` printed:

    2 problem(s) with the documentation's markers:
      start/index.md:11: a `Not built yet` marker names no plan or issue, so nobody can
    schedule or retire it. Add 'Tracked in Plan N' or an issue number.
      start/index.md:11: a `Not built yet` marker must say what happens today instead. A
    marker that only reports an absence strands the reader.

Both problems named the file and line. Reverting (`git checkout docs/start/index.md`) brought
`make docs-status` back to `docs/status.md is current (0 marked)`. This is the guard Plan B's
honesty claim rests on — the `!!! warning "Not built yet"` convention every user-facing page
will carry — and A14 required it be watched failing before being believed rather than merely
read.

## The `comeni-ai` rename — Forge MVP Task 1, 2026-09-04

`mendel-ai` became `comeni-ai` because a second consumer appeared. Five guards were written or
inherited by that move, and A14 says a guard nobody has watched fail may be inert rather than
merely weak. All five were reverted against the **specific** defect they exist for, not merely
against something.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-04 | `packages/mendel-ai/tests/test_shim.py::test_no_in_repo_module_imports_the_shim` | `filler.py`'s `from comeni_ai.client import Client` changed back to `from mendel_ai import Client` | failed | `packages/mendel-forge/src/mendel_forge/filler.py:26` |
| 2026-09-04 | `packages/comeni-ai/tests/test_access.py::test_the_new_name_wins_when_both_are_set` | `_read` reordered to prefer the deprecated `MENDEL_*` name over `COMENI_AI_*` | failed | `assert 'anthropic/old' == 'anthropic/new'` |
| 2026-09-04 | `packages/comeni-ai/tests/test_usage.py::test_usage_is_cleared_before_each_call` | `self.last_usage = None` deleted from the top of `Client.generate` | failed | `assert Usage(model='m', duration_ms=1, ...) is None` — "a timed-out call kept the previous call's usage" |
| 2026-09-04 | `tests/guards/test_purity.py::test_every_package_is_classified` | `"comeni-ai"` deleted from `IMPURE_PACKAGES` | failed | `on disk, unclassified: ['comeni-ai']` |
| 2026-09-04 | `tests/repo/test_dockerfile.py::test_every_workspace_member_reaches_the_image` | the `COPY packages/comeni-ai/...` line deleted | failed | `['comeni-ai']` — the fourth time this list would have been wrong |

**The one worth reading is the third.** `test_usage_is_cleared_before_each_call` is the only
one of the five whose defect is invisible in every other test: with the clearing line removed
the whole suite still passes, because every other assertion reads `last_usage` after a
*successful* call. It fails only on the sequence success-then-failure, which is exactly the
sequence an audit row reads — and a stale `Usage` attributed to the call that timed out is a
token count and a duration for work that never happened.

The precedence one is the second-most useful. Reversing `_read` leaves a half-migrated `.env`
silently reading the old value while the operator believes they have migrated, and every
existing `test_access.py` case still passes, because those cases set one spelling or the other
and never both. The guard has to set both to see anything.

## `check_links.py` learns what a generated page is — 2026-09-04

`docs/tools/index.md -> catalogue.md` had been reported as broken by `make links` for as long
as anybody had run it. The link is **correct**: `catalogue.md` is rendered by `make wiki-tools`
and is ignored, so it exists in a built site and not in a checkout. The checker now asks the
ignore rules whether a target under `docs/` is generated, and exempts one that is.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-04 | `make links` | the fix itself, before it existed | reported a correct link | `docs/tools/index.md -> catalogue.md` |
| 2026-09-04 | `make links` | a link to `a-page-nobody-wrote.md` added to `docs/index.md` | failed, correctly | `docs/index.md -> a-page-nobody-wrote.md` |
| 2026-09-04 | `tests/repo/test_architecture.py::test_the_generated_exemption_covers_only_the_generated_tree` | `/docs/handbook/*.md` appended to `.gitignore`, simulating a second generated directory | failed | `the generated-page exemption covers a directory other than docs/tools/` |

**The first attempt at the missing-page guard passed for the wrong reason, and that is the
entry worth reading.** The probe was `docs/tools/a-page-nobody-wrote.md`. The ignore rule is
`/docs/tools/*.md`, so the probe was itself exempt: the checker stayed green on a deliberate
404 and the exemption looked airtight. It was found by breaking the checker on purpose and
watching it *not* fail — the failure mode A14 names, arriving in the very place a guard was
being written to prevent it.

The real limit is now stated in `check_links.py` rather than discovered: inside `docs/tools/`
nothing is checked, because a checkout cannot answer *is there a page for this tool* — only a
build can, which is the same reason `mkdocs.yml` excludes `tools/*/*.md` from its nav check.
The blind spot is bounded to that one directory by the third guard above, so it cannot spread
to a real documentation directory the way a prefix exclusion silently can.

## The source catalogue — Forge MVP Tasks 2 and 3, 2026-09-04

Two adapters read upstream for the first time: nf-core's module tree and the PEGiS Docker Hub
namespace joined to `pegi3s/dockerfiles`. Everything here is about a *number a person reads and
acts on*, so every guard was reverted against the specific way that number goes wrong.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-04 | `test_source_base.py::test_an_incomplete_catalogue_is_refused` | `if not raw.complete:` neutered | failed | `DID NOT RAISE UpstreamError`, twice |
| 2026-09-04 | `test_source_base.py::test_a_304_reuses_the_previous_snapshot` | the `unchanged` branch neutered | failed | `a 304 emptied the catalogue` — `assert [] == ['a', 'b']` |
| 2026-09-04 | `test_source_base.py::test_a_fact_citing_missing_evidence_is_refused` | the evidence-id check neutered | failed | `DID NOT RAISE UpstreamError` |
| 2026-09-04 | `test_source_base.py::test_observe_says_a_derived_fact_was_not_quoted` | `_cited` made to fall back to the first excerpt | failed | `assert 'not quoted' in 'process FASTQC {'` |
| 2026-09-04 | `test_source_nfcore_catalogue.py::test_an_unrelated_module_changing_leaves_this_one_current` | `content_digest` set to the repository commit | failed | `an unrelated module's change aged fastqc` |
| 2026-09-04 | `test_source_nfcore_catalogue.py::test_editing_a_modules_test_moves_its_digest` | `content_digest` set to `digest_of(ref)` | failed | `a module's own test changed and its digest did not` |
| 2026-09-04 | `test_source_pegi3s.py::test_every_public_repository_is_discovered` | unsupported entries filtered out of the snapshot | failed | the ref sets differ, then `StopIteration` on the orphan |

**The digest pair is the entry worth reading, because neither half is sufficient alone.**
`test_an_unrelated_module_changing_leaves_this_one_current` is the one the plan asks for, and it
passes happily against a digest that is *constant* — `digest_of(ref)` never moves, so nothing is
ever aged and the assertion is trivially satisfied. `test_editing_a_modules_test_moves_its_digest`
is what refuses that, and it in turn passes against a digest taken from the repository HEAD,
which moves for everything. Only the two together pin *moves for this tool and no other*, and
that was established by reverting to each wrong answer in turn rather than by reasoning about
one test.

**A guard that could not fire, found by reverting it.** `pegi3s.ALIASES` excludes `latest`,
`stable`, `dev` and friends from becoming a version — and removing the check entirely left every
test green, because anchored `SEMVER` already rejects any name that does not start with a digit.
It was a check that read as protection while doing nothing, which is the shape CLAUDE.md names
for a *comment* claiming a guard exists. It is kept, because `SEMVER` is the only thing standing
between an alias and a version claim and somebody will eventually loosen it, and
`test_the_alias_list_is_redundant_only_while_semver_is_strict` now fails the moment that happens
— which converts dead code into a line whose new load-bearing status is announced.

**A defect the tests found that reading had not.** `_modules_in` grouped blobs by their
immediate parent directory, so `fastqc/tests/main.nf.test` became a separate group called
`fastqc/tests`, which held neither required file and vanished. The module therefore shipped with
no tests in its bundle while `SourceCapabilities.supplies_tests` claimed it had them, and
editing an upstream test did not move the module's digest. Found by
`test_a_bundle_includes_the_test_directory`, which asserts the capability is true rather than
declared.

**And a test that passed for the wrong reason.** `test_a_module_with_unparseable_metadata_is_kept_not_dropped`
overrode a blob to return duplicate-key YAML — and the fixture handler checked its own `META`
map *before* the override, so the test ran against unmodified metadata and asserted nothing. The
same class as the `docs/tools/` probe earlier the same day: a fixture that quietly declines to
be modified.

## PEGiS reads its own ontology — 2026-09-04

The adapter discovered images and assigned no categories at all: `RawItem.categories` was `()`
for every PEGiS tool. Categories are not stored per tool and must not be inferred from prose —
they are centralised in `pegi3s/dockerfiles/metadata/`, split across three files that do three
different jobs. `dio.obo` is the filter *vocabulary*; `dio.diaf` is the many-to-many *assignment*
table; `metadata.json` describes each image.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-04 | `test_source_pegi3s_dio.py::test_two_terms_with_the_same_name_stay_distinct` | terms indexed by display name instead of DIO id | failed | the two `Alignment` terms collapsed into one |
| 2026-09-04 | `test_source_pegi3s.py::test_an_assigned_child_is_discoverable_under_its_ancestors` | `ancestors=()` on every classification | failed, with two others | `fastqc` no longer reachable under `DIO:0000010` |
| 2026-09-04 | `test_source_pegi3s_dio.py` (55 tests) | an unknown ontology id raised instead of warning | 55 failed | one renamed term upstream took the whole catalogue down |
| 2026-09-04 | `test_source_pegi3s_dio.py::test_an_unknown_tool_warns_and_creates_nothing` | the undiscovered-tool check removed | failed | `'nosuchtool' in {...}` — a fabricated entry |
| 2026-09-04 | `test_source_pegi3s.py::test_the_three_central_files_are_fetched_once_from_one_commit` | `_central` called per tool | failed | `m001metadatajson was fetched 6 times` |

**A guard that could not fire, and it was belt-and-braces that hid it.** `SourceSnapshot.classified()`
matched an item if *any* of its classifications had the target id **or** carried it in
`ancestors`. Because an item materialises an inherited `Classification` per ancestor *and*
resolves `ancestors` onto the direct one, those are two independent routes to the same answer:
deleting the ancestry resolution left filtering working through the inherited entries, and
deleting the inherited entries left it working through the ancestry. Neither defect could fail a
test. It now matches on **direct classifications only**, so the ancestry is load-bearing and the
revert above brings down three tests instead of none.

That is the third redundancy of this shape in two days — after `pegi3s.ALIASES`, which anchored
`SEMVER` had already made unreachable. The pattern to distrust: two mechanisms that each fully
answer one question, presented as defence in depth.

**A field that had a typed home and was therefore left out of the canonical set.**
`description` maps to `CatalogueItem.summary`, so it was not listed in `FACT_FIELDS` — which is
also what the content digest is computed over. An upstream rewrite of a tool's description
changed the summary a reader sees and moved no digest, so nothing was ever marked outdated for
it. Found by the freshness test, not by reading. A field having somewhere to go is not the same
as it being covered.

**And the fixture-precedence bug, for the third time in two days.** The test handler checked its
on-disk map of central files *before* the per-test override, so `_digests(metadata=...)` swapped
nothing and four digest tests asserted against unmodified fixtures — passing for the wrong
reason. Same shape as `docs/tools/`'s probe and the nf-core metadata override. Whenever a
fixture handler has two sources for the same key, the override must be checked first.

## The forge's workflow gets a database — 2026-09-04

Seven tables, one transition service, and a migration written by hand. Every row of the table
below was watched failing against the *specific* defect it exists to catch, not merely watched
failing.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-04 | `test_models.py::test_the_partial_index_names_exactly_the_terminal_states` | `archived` dropped from the index's `WHERE` | failed | `the index excludes ['published'] and workflow.TERMINAL is ['archived', 'published']` |
| 2026-09-04 | `test_migrations.py::test_no_foreign_key_cascades` | one `ondelete="RESTRICT"` made `CASCADE` | failed | `these foreign keys cascade: ['snapshot_id']` |
| 2026-09-04 | `test_migrations.py::test_every_model_column_is_created_by_a_migration` | `failed_stage` deleted from the migration only | failed | `these columns exist in models.py and in no migration: ['forge_adaptation.failed_stage']` |
| 2026-09-04 | `test_forge_state.py::test_a_tab_that_left_review_and_came_back_to_it_still_loses` | `row_version` dropped from the compare-and-swap | failed | one test, after the revert first passed all seventeen — see below |
| 2026-09-04 | `test_forge_state.py::test_the_partial_index_refuses_a_second_active_row_even_without_the_service` | `DROP INDEX ix_forge_adaptation_one_active` against the live database | failed | the second active row inserted cleanly |
| 2026-09-04 | `test_forge_catalogue.py::test_a_second_sync_does_not_reset_when_a_tool_was_first_seen` | `first_seen_at` added back into the upsert's `set_` | failed | every tool looked newly discovered on the second sync |
| 2026-09-04 | `test_forge_catalogue.py::test_a_tool_that_vanished_upstream_keeps_its_row_and_stops_being_present` | the reconcile `UPDATE … present=False` deleted | failed | `assert (2 == 1)` — a removed tool stayed in the catalogue |

**A guard that proved nothing, caught by reverting rather than by reading — and it is the same
shape as `SourceSnapshot.classified` two days ago.** `forge_state.move` compares both the
expected state and the expected `row_version`; deleting the version compare left **all seventeen
tests green**. Every stale case the suite had also carried a *mismatched state*, so `expect`
alone answered all of them and the version looked like belt and braces.

The case it actually covers is a state moved through and back: a reviewer opens a candidate,
somebody else requests changes, the model produces a new revision, and the adaptation returns to
`review`. The first tab is holding the right state and the wrong candidate, and *Approve* there
approves work it has never seen. `test_a_tab_that_left_review_and_came_back_to_it_still_loses`
is that case, written after the revert, and it is now the only test in the file the version
compare is load-bearing for.

**Two mechanisms that each fully answer one question, presented as defence in depth** is the
pattern to distrust, and this is the fourth instance in three days. The way to tell an earning
pair from a hiding pair is to delete each half separately: one active adaptation per catalogue
item survives that test — the service refusal produces a sentence naming what is in flight, the
partial index is the only half that holds when two requests arrive together, and deleting either
one brings down a different test.

**A test that passed over an empty collection, exactly as `tests/README.md` warns.**
`test_migrations.py` compares `Base.metadata` against rendered DDL, and `Base` alone does not
populate that mapping — `mendel_api.models` has to be imported for its side effect. Without it,
every "for each table" assertion iterated nothing and passed. What caught it was the one test
that reads the DDL and compares *the other direction*: it reported eleven tables the models did
not declare. `test_the_scan_reached_the_models` is the standing version.

**`metadata` is a reserved attribute on any SQLAlchemy declarative class**, and the failure is
several frames from anything that names the column: `'MetaData' object has no attribute
'_bulk_update_tuples'`. `insert(ForgeCatalogueItem).values(metadata=…)` resolves the ORM
attribute; `insert(ForgeCatalogueItem.__table__)` resolves the column. The Python attribute is
`metadata_json` and the database column is `metadata`, which is the pair that reads correctly in
both places.

**A fixture collision that read as a service bug.** `_item` built catalogue ids by padding the
ref to 64 characters with zeros, which made `tool1` and `tool10` identical — so a twelve-tool
sync stored eleven rows and the paging test failed on its own fixture. Ids are now
`sha256(source + ref)`, which is what the adapters compute anyway.

## A scaffold gets an address and a marked hole — 2026-09-04

The deterministic bundle: `bundle.py` composes a directory as values, `workspace.py` writes it,
and a hole is addressed by the channel it is about rather than by its position.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-04 | `test_bundle.py::test_a_hole_is_addressed_by_the_channel_and_not_by_its_index` | `port_hole_id` returning `f"{group}[0].{field}"` | failed, with the nf-core golden | `consumes.reads.type_id` was gone from the manifest |
| 2026-09-04 | `test_bundle.py::test_the_settled_contract_is_written_with_sorted_keys` | `sort_keys=False` in the bundle's JSON writer | failed, with both goldens | insertion order reached the file |
| 2026-09-04 | `test_modulegen.py::test_the_output_block_is_marked_as_a_placeholder` | `path("*.out")` restored, marker removed | failed, with two others | the invented filename pattern came back |
| 2026-09-04 | `test_bundle.py::test_a_bundle_built_by_model_validate_still_cannot_write_outside_the_workspace` | the containment check in `Workspace._inside` | failed | `../../escaped.txt` was written outside the workspace |
| 2026-09-04 | `test_scaffold_goldens.py` (both) | — | held every change above | a golden is what catches a change nobody looked for |

**A guard that could not fire, for the fifth time in three days.** `Workspace._inside` did two
checks — a string inspection for `..` and a leading `/`, then a resolved containment comparison —
with a docstring claiming the halves caught different mistakes. Deleting the string half changed
no test, and it cannot: `resolve()` normalises `..` lexically *and* follows a symlink out of the
workspace, so the containment comparison strictly contains it. It was removed rather than kept.

The list is now `SourceSnapshot.classified`, `pegi3s.ALIASES`, `ForgeAdaptation.row_version`, and
this. **The test that separates an earning pair from a hiding one is to delete each half
separately and watch what fails.** `bundle.joined` and `Workspace._inside` pass it — one prevents
a bad path being composed, the other refuses one that arrived through `model_validate` and never
went near a constructor — and one-active-adaptation passes it, where the service refusal produces
a sentence and only the partial index survives two simultaneous requests.

**A comment claiming a guard exists, for the second time in this repository.**
`modulegen.SCRIPT_HOLE` said *"`verify.py` raises the same code as a `Diagnostic` when it finds
this marker"* — and nothing in `verify.py` had ever looked at a generated module. `geometry.ts`
was the first. `Rung.SECTIONS` is that sentence made true; before trusting one like it, grep for
what it names.

**Two defects found by printing a real derivation, not by a test**, which is the running theme
and the reason a golden exists now:

- **`assemble.DERIVED_FIELDS` maps the *fact* `process` onto the *field* `nf_process`**, and the
  new bridge named the fact after the field. `assemble` opens a hole for every fact it cannot
  find, so a module plainly declaring `process FASTQC {` produced a scaffold asking a human what
  the process was called. Nothing failed; there was one extra hole nobody counted.
- **A PEGiS container digest opened a hole instead of settling one.** Pinning by digest is the
  single axis on which PEGiS beats nf-core — nf-core pins a mutable *tag* — and leaving
  `container` open asked a person to retype a 64-character digest that had been fetched from an
  API. Both now have standing tests.

**And a fixture collision that read as a service bug.** `_item` in `test_forge_catalogue.py`
built ids by padding a ref to 64 characters with zeros, which made `tool1` and `tool10`
identical: a twelve-tool sync stored eleven rows and the paging test failed on its own fixture.
Ids are `sha256(source + ref)` now, which is what the adapters compute.

## The dossier — 2026-09-05

What a model is told about one adaptation, composed as values rather than as text, so that
what it was *not* shown is recordable. `mendel_forge/ai/context.py`, Task 6 step 1.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_ai_context.py::test_a_dossier_of_only_protected_sections_refuses_rather_than_truncating` | the `Drop.KEPT` filter in `compose`, so everything became giveable | failed, with the refusal-message test | `DID NOT RAISE ValueError` — a hole was silently dropped instead of `MF0400` |
| 2026-09-05 | `test_ai_context.py::test_a_dropped_excerpt_is_not_a_citable_evidence_id` | `evidence_ids` unioned with an id that had been dropped | failed | a citation of evidence the model never saw would have passed `MF0401` |
| 2026-09-05 | `test_ai_context.py::test_an_exemplar_goes_before_any_prose` | the drop key negated, reversing §5.3's reduction order | failed | prose went first and the exemplar survived |

**Why the first of those is the one that mattered.** Every other reduction defect is visible in
the manifest — a dropped exemplar is named, and a reviewer can see the model was working with
less. Truncating a protected section is the one that is *not* visible: a model shown nine of
eleven legal values does not know it was shown nine, answers confidently from what it has, and
the answer passes every schema check on the way back. There is nothing in the response that
distinguishes a truncated candidate set from a complete one, which is why `MF0400` refuses
rather than trims.

## The response, and what it may be about — 2026-09-05

`mendel_forge/ai/schemas.py`, Task 6 step 2. A response answers scaffold holes by id and
`admit()` is the gate between a validated shape and anything that reads it.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_ai_schemas.py::test_an_answer_outside_an_exhaustive_candidate_set_is_refused` | the membership test in `admit`, leaving `exhaustive` read and ignored | failed | `DID NOT RAISE` — `fastq.invented` was admitted against a closed vocabulary |
| 2026-09-05 | `test_ai_schemas.py::test_a_citation_of_evidence_not_in_the_dossier_is_refused` | `invented = []` in place of the citation set difference | failed, with the message test | `E014` was admitted with nothing in the dossier to support it |
| 2026-09-05 | `test_ai_schemas.py::test_an_answer_to_a_hole_that_was_never_opened_is_refused` | `unknown = []` in place of the hole set difference | failed, with the whole-response test | a response answered `produces.invented.type_id` and was accepted |
| 2026-09-05 | `test_ai_schemas.py::test_no_response_field_can_be_used_as_a_destination_path` | an `output_path: str` field added to `ModuleProposal` | failed | `ModuleProposal gained or lost a field` |

**The last one is the guard that could not have been written as a rule.** There is no way to
recognise a path by its type — every candidate is `str`, and a field called `versions_command`
is as string-shaped as one called `output_path`. So it is an allowlist held literally in the
test, which means widening the response surface requires editing a file that says *these are
all the fields a response has*. That is the egress guard's construction, applied to the other
direction of the same boundary: `test_egress.py` names what may leave, this names what may
come back.

## The prompt files — 2026-09-05

Three task templates and eight instruction fragments, under `mendel_forge/prompts/`. Task 6
step 3, and the last part of the stack that involves no model at all.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_ai_prompts.py::test_every_hint_a_hole_can_name_is_a_committed_file` | `hints/container.version.v1.md` moved out of the package | failed | `MA0008: no prompt 'container.version.v1'` |
| 2026-09-05 | `test_ai_prompts.py::test_every_generation_prompt_carries_the_shared_invariant_block_verbatim` | *Source facts are immutable* paraphrased to *should not be changed* in one of the three | failed, with the position test | `forge.repair.v1 does not open with §5.4's block` |
| 2026-09-05 | `test_ai_prompts.py::test_the_analysis_prompt_forces_every_distinction_the_plan_names` | *Confidence never turns missing evidence into a fact* softened to *do not overstate your certainty* | failed | the analysis prompt no longer says the phrase |

**Why the second is held verbatim rather than by keyword.** A paraphrase is precisely what the
check exists to catch: three copies of §5.4's block that drifted would be three different sets
of rules, and the drift is invisible in review because each file reads correctly on its own.
The reverted version was a reasonable sentence — that is the point. It said something weaker to
a model, and no keyword scan would have noticed.

**The third revert is the same failure one level down.** *Do not overstate your certainty* asks
for calibration; *confidence never turns missing evidence into a fact* forbids a trade. A model
reads the difference even where a reviewer skimming a diff does not.

## Selecting what goes in the dossier — 2026-09-05

`mendel_forge/ai/select.py`, Task 6 step 4: one adaptation becoming §5.3's ten sections, with
every input a value and no registry, network or model anywhere in it.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_ai_select.py::test_machine_readable_evidence_is_protected_and_prose_is_droppable` | every excerpt marked `Drop.PROSE` regardless of the adapter's `kind` | failed | a `meta.yml` entry became as droppable as a README paragraph |
| 2026-09-05 | `test_ai_select.py::test_the_caller_s_first_exemplar_is_the_last_one_dropped` | exemplar `rank` fixed at 0, discarding the caller's ordering | failed | the budget dropped by key order, which is alphabetical by contract id |
| 2026-09-05 | `test_ai_select.py::test_no_docstring_reaches_the_schema_section` | `_structure_only` removed from `response_schema` | failed | `'confidence' is contained here:` — through `Unresolved`'s own docstring |

**The third was not a revert of a guard, it is how the defect was found.** The test asserted
that the word `confidence` never reaches the schema section, on the grounds that §5.5 forbids
the field. It failed on the first run: Pydantic renders a class docstring as `description`, and
`Unresolved`'s docstring explains *why there is no confidence field* — so the section that must
be read most precisely was carrying maintainer prose citing invariant numbers, spec file paths
and design history, on every call to a provider.

`_structure_only` strips `description` and `title` recursively. The shape says what is legal
and the prompt says what it means; keeping them separate also stops a docstring edit from
silently changing a prompt.

## The generation loop — 2026-09-05

`mendel_forge/ai/generate.py`, Task 6 step 5: ask, validate, repair at most twice, record both
directions with digests. The client is a real `Client` over a scripted transport, so the JSON
extraction, the schema validation and the refusal bookkeeping are all the real ones — a fake
client would have made every assertion a claim about the fake.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_ai_generate.py::test_the_loop_stops_after_two_repairs` | the bound raised from `repairs + 1` to `repairs + 3` | failed, with the inspectable-failure test | five prompts were sent where §5.7 allows three |
| 2026-09-05 | `test_ai_generate.py::test_the_repair_prompt_carries_the_prior_proposal_and_the_exact_diagnostics` | the repair prompt given `previous=""` and *it did not validate* in place of the diagnostics | failed | the model was asked to guess which of its answers was wrong |
| 2026-09-05 | `test_ai_generate.py::test_a_response_citing_invented_evidence_raises_rather_than_repairing` | `admit()` removed from the loop | failed | `E404` was validated and repaired instead of refused |

**The third revert is the one that reads as a judgement call and is not.** Letting a response
with an invented citation into the repair loop looks generous — it gets another chance, and the
second answer might cite real evidence. But a response citing evidence that does not exist is
not a weaker proposal, it is a different document: the audit trail is the part of the artifact
nothing else validates, and treating its failure as a formatting problem is how a fabricated
`E014` reaches a reviewer who follows it, finds real text, and reads it as support.

## A proposal becoming files — 2026-09-05

`mendel_forge/ai/render.py`, Task 6 step 6. A model's answer goes in through `Scaffold.fill`,
the same call a curator's does, differing in one argument.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_ai_render.py::test_a_model_fill_is_recorded_as_a_model_fill` | `ValueSource.MODEL` changed to `HUMAN` | failed | a model's fill was indistinguishable from a curator's in the record |
| 2026-09-05 | `test_ai_render.py::test_an_unfilled_section_keeps_its_marker` | the `body.strip()` condition dropped, so an empty section substituted | failed, with the partly-filled test | `MF0005`'s marker was replaced by nothing and the hole stopped being a hole |
| 2026-09-05 | `tests/guards/test_forge_write_boundary.py::test_only_land_and_the_workspace_write_to_disk` | — | **fired on the first write of this module**, before any revert | `str.replace` in `module_text` read as `Path.replace` to the AST scan |

**The third row is the guard working, and it is the third time.** The scan cannot tell
`str.replace` from `Path.replace` without inferring types, and its whole value is that it is
blunt and unfoolable. `body.strip().join(text.split(marker))` costs one line; teaching the
guard to read Python costs the boundary. Recorded here rather than fixed, for the fourth
occurrence.

**The second is the one that would have shipped.** An empty `script:` block is a process that
runs nothing and reports success — invisible to `-stub-run`, because a stub never reads its
inputs or runs its command, and invisible in review because the module looks complete. The
marker surviving is what keeps `MF0005` attached to it.

## The golden prompts — 2026-09-05

The exact text that would be sent to a provider, for one nf-core tool and one PEGiS tool.
`test_prompt_goldens.py`, Task 6 step 7.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_prompt_goldens.py::test_the_nf_core_analysis_prompt_is_unchanged` | — | **failed on its first run, against a real scaffold** | `MA0008: no prompt 'ports.name.v1'` |

**This is the whole argument for a prompt golden, and it paid on the first attempt.**
`ScaffoldHole.hint` returns `prompt_hint_id or HINTS[kind]`, and `bundle._KINDS` sets an override
for a port's *name* — a `TYPE` hole whose default fragment is about semantic types and is the
wrong one. `test_ai_prompts.py` checked every value in `HINTS` and all eight resolved; no unit
test anywhere carried a hole with an override, so the ninth fragment was missing and nothing
said so.

The unit test now covers the override table too, and it asserts that table is non-empty first —
a loop over `_KINDS.values()` filtered to non-empty hints passes silently if the filter removes
everything, which is the failure mode `tests/README.md` names.

**Neither test would have caught it without a real source.** Both are loops over declared data,
and the defect was in the *join* between two declarations that no fixture had ever joined.

## Scoring a proposal — 2026-09-05

`mendel_forge/ai/evaluate.py`, Task 6 step 8. §5.9's metrics, as arithmetic over a proposal and
a contract a human already approved.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_ai_evaluate.py::test_declining_is_neither_right_nor_wrong` | a decline counted into `wrong` | failed | the honest answer scored as the worst one |
| 2026-09-05 | `test_ai_evaluate.py::test_precision_is_none_rather_than_perfect_when_nothing_was_judged` | `precision()` returning `1.0` for an empty denominator | failed | a model that answered nothing reported 100% |
| 2026-09-05 | `test_ai_evaluate.py::test_an_answer_the_key_cannot_judge_is_unknown_rather_than_wrong` | `unknown` folded into `wrong` | failed | a port added upstream since the contract landed scored as a model error |

**An evaluation harness is where a metric goes wrong quietly**, which is why these are guards
rather than assertions in a script. A number that rewards declining, or one that punishes it,
will be believed for as long as nobody checks what it counts — and it will be quoted in a pull
request as the reason a prompt change is fine.

The load-bearing arrangement is that **precision and coverage are printed together and neither
exists alone**. Declining everything gives perfect precision; guessing everything gives perfect
coverage. `Score.summary()` has no single-number form on purpose.

## Door 5 — the review chat — 2026-09-05

The forge's review chat became an egress door. `ForgeReviewRequest` in
`comeni_core/artifact/egress.py`, with `DoorPath` splitting the list into the four that carry
pipeline data and the one that carries forge review.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_egress.py::test_pipeline_data_still_leaves_through_exactly_four` | `forge_review` tagged `DoorPath.PIPELINE` | failed | the forge door was counted as a pipeline door |
| 2026-09-05 | `test_egress.py::test_free_text_lives_only_where_declared` | `ReviewTurn.content` changed from `Text` to a bare `str` | failed, with two others | a curator's message crossed a door carrying no marker at all |
| 2026-09-05 | `test_egress.py::test_the_forge_review_door_carries_codes_rather_than_a_tools_output` | `validation` retyped from `list[DiagnosticCode]` to `list[Text]` | failed, with the free-text allowlist | `/work/ab/cd12 failed: no such file` was accepted as a validation entry |
| 2026-09-05 | `test_ai_schemas.py::test_the_table_covers_every_model_in_the_module` | a `Sneaky(BaseModel)` with an `output_path` field added to `schemas.py` | failed | a response model nobody listed passed the path allowlist |

**Two guards refused this work before it was finished, and both were right.**
`test_every_payload_field_is_a_declared_shape` rejected `tuple[...]` on the new payload — its
container allowlist is `list` and `frozenset` — and `test_pure_packages_import_nothing_impure`
rejected `dataclasses`, which is not on `comeni-core`'s allowlist. Both were fixed by matching
the existing surface (`list`, and a `NamedTuple`) rather than by widening an allowlist to suit
one new record, which is the move those allowlists exist to make somebody argue for.

**The last row is the one that had already gone wrong.** `Citation` carries a `file` field —
a filename, in a response, on the day a test named
`test_no_response_field_can_be_used_as_a_destination_path` was supposed to be watching. It
passed, because it walks the names in its own table rather than the models in the module. That
is precisely the shape of invariant 14's own historical hole: the egress guard took its roots
from `vars(egress)` rather than from `DOORS` and walked three doors out of four while reporting
green. A second test now asserts the table is complete, and it is the one that fires.

**And a second copy of the count, in a file about something else.**
`tests/emit/test_scope_override.py::test_the_egress_surface_did_not_widen` asserted
`len(FREE_TEXT_FIELDS) == 14`. Door 5 added two fields that have nothing to do with a channel's
scope, and a test about the scope override failed.

The number was the defect, not the door. A test in `tests/emit/` pinning a global count fails on
every *unrelated* widening, and it is a second source of truth for a number that
`test_egress.py`'s own comment deliberately refuses to write down — A33, in a file nobody would
think to check for it. It now asserts what it is about: no channel field is on the free-text
list. Watched failing by adding `("IRChannel", "scope_reason")`, and watched *staying green*
under an unrelated widening, which is the half that was broken.

## The transition table becomes two rules — 2026-09-05

`ALLOWED` is computed from `_exits` rather than enumerated. Anything unfinished can fail;
anything a job is not holding can be archived. The DB rows were run against a real Postgres on
port 55432, not skipped.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_workflow.py::test_anything_a_worker_holds_can_record_its_own_failure` | `exits = set()`, dropping the fail rule | failed, with three others | `validating cannot record a failure` |
| 2026-09-05 | `test_workflow.py::test_a_row_a_worker_holds_cannot_be_archived_out_from_under_it` | the `RUNNING` check dropped, archiving legal everywhere | failed, with the literal table | a `publishing` row could be archived mid-registry-write |
| 2026-09-05 | `test_workflow.py::test_no_state_transitions_to_itself` | `exits - {state}` reduced to `exits` | failed, with the literal table | `failed -> failed` came back |
| 2026-09-05 | `test_forge_state.py::test_archiving_a_failed_adaptation_frees_its_catalogue_item` | `_exits` restricted to archiving from `review` only | failed, with the event test | `MF0300: an adaptation in failed cannot become archived` |
| 2026-09-05 | `test_forge_state.py::test_an_archive_records_the_state_it_closed_from` | `from_state=None` in `move`'s event write | failed | the archive event no longer said what it closed |
| 2026-09-05 | `test_migrations.py::test_every_model_column_is_created_by_a_migration` | the `add_column` body emptied | failed | `forge_event.from_state` exists in models.py and in no migration |

**Three defects the computed table produced, none of which the enumerated one could express.**
`failed -> failed` fell straight out of the rule — a compare-and-swap expecting `failed` and
writing `failed` succeeds, bumps the version, records an event and changes nothing, which is a
retry loop reporting progress. `RUNNING` held two of the four states a job actually holds, and
the omission was free while nothing read the set and became a real hole the moment `_exits`
did. And the plan's own diagram had `validating` reaching only `review`, so a worker killed
mid-validation left a row whose only legal move was to promote a half-validated candidate.

**A guard that had been correct by accident for five migrations.**
`test_every_model_column_is_created_by_a_migration` reads `CREATE TABLE` bodies. Every migration
until now created a fresh table, so the first `ALTER TABLE … ADD COLUMN` in this schema read as
*a column no migration creates* — the guard reporting the opposite of the truth, and sending
somebody to write a migration that already existed. It reads both forms now.

## The AI worker and its queue — 2026-09-05

Task 7's plumbing: two queues, job ids derived from the work, a claim before any work, and a
startup sweep for rows whose worker did not come back. Redis is faked — the queue behaviour that
matters is one line of bookkeeping — and Postgres is real, because *does a compare-and-swap
exclude the second worker* is a question only a database answers.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_forge_jobs.py::test_a_duplicate_delivery_does_not_queue_twice` | `job_id=None` on the generation enqueue | failed, with two others | a redeploy would have queued two model calls for one adaptation |
| 2026-09-05 | `test_forge_jobs.py::test_a_duplicate_delivery_that_reaches_the_worker_is_skipped_not_failed` | the `state is not QUEUED` check removed | failed | the second delivery tried to claim a row already claimed |
| 2026-09-05 | `test_forge_jobs.py::test_a_reclaim_says_why_in_a_code_a_page_can_render` | the reclaim detail replaced with a raw provider string | failed | `http://10.0.0.4:11434` and a key prefix reached `forge_event.detail` |
| 2026-09-05 | `test_forge_jobs.py::test_a_provider_failure_reaches_the_page_as_a_code_and_not_as_a_stack` | `sanitised` returning `str(failure)` | failed | the same leak through the other path |
| 2026-09-05 | `test_forge_jobs.py::test_the_held_halves_cover_running` | `ORDINARY_HELD` enumerated as `{publishing}` instead of derived | failed, with the sweep test | `scaffolding` was in no half, so no sweep would ever reclaim it |

**The last one is the reason `ORDINARY_HELD` is `RUNNING - AI_HELD` rather than a literal.** A
worker-held state in neither half is a state rule 7 does not cover, and it fails *quietly* — the
row simply sits there and no sweep is looking for it. Deriving one half from the other means
adding a state to `RUNNING` puts it in exactly one, automatically.

**And `stale()` stopped enumerating its own states.** It held `(generating, validating)` inline,
which was a second answer to a question `workflow.RUNNING` already answered — the two disagreed
silently the moment `RUNNING` gained `scaffolding` and `publishing` earlier the same day. It
takes the set as an argument now, defaulting to the AI worker's half, so the ordinary worker's
sweep is a second *call* rather than a second implementation.

## The AI worker and its queue — 2026-09-05

Task 7's plumbing: two queues, job ids derived from the work, a claim before any work, and a
startup sweep for rows whose worker did not come back. Redis is faked — the queue behaviour that
matters is one line of bookkeeping — and Postgres is real, because *does a compare-and-swap
exclude the second worker* is a question only a database answers.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_forge_jobs.py::test_a_duplicate_delivery_does_not_queue_twice` | `job_id=None` on the generation enqueue | failed, with two others | a redeploy would have queued two model calls for one adaptation |
| 2026-09-05 | `test_forge_jobs.py::test_a_duplicate_delivery_that_reaches_the_worker_is_skipped_not_failed` | the `state is not QUEUED` check removed | failed | the second delivery tried to claim a row already claimed |
| 2026-09-05 | `test_forge_jobs.py::test_a_reclaim_says_why_in_a_code_a_page_can_render` | the reclaim detail replaced with a raw provider string | failed | `http://10.0.0.4:11434` and a key prefix reached `forge_event.detail` |
| 2026-09-05 | `test_forge_jobs.py::test_a_provider_failure_reaches_the_page_as_a_code_and_not_as_a_stack` | `sanitised` returning `str(failure)` | failed | the same leak through the other path |
| 2026-09-05 | `test_forge_jobs.py::test_the_held_halves_cover_running` | `ORDINARY_HELD` enumerated as `{publishing}` instead of derived | failed, with the sweep test | `scaffolding` was in no half, so no sweep would ever reclaim it |

**The last one is the reason `ORDINARY_HELD` is `RUNNING - AI_HELD` rather than a literal.** A
worker-held state in neither half is a state rule 7 does not cover, and it fails *quietly* — the
row simply sits there and no sweep is looking for it. Deriving one half from the other means
adding a state to `RUNNING` puts it in exactly one, automatically.

**And `stale()` stopped enumerating its own states.** It held `(generating, validating)` inline,
which was a second answer to a question `workflow.RUNNING` already answered — the two disagreed
silently the moment `RUNNING` gained `scaffolding` and `publishing` earlier the same day. It
takes the set as an argument now, defaulting to the AI worker's half, so the ordinary worker's
sweep is a second *call* rather than a second implementation.

**And the sync job's failure path, same day.** `sync_forge_sources` walks a source and
`forge_catalogue.record` marks every item it did *not* see as absent — so a walk that fails
halfway, or returns nothing because a token expired, is indistinguishable from a source that
genuinely removed everything. The second reading retires sixteen hundred tools and nobody
notices until a build cannot route.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_forge_jobs.py::test_a_failed_sync_marks_nothing_absent` | the failure swallowed and `return 0` in its place | failed, with two others | a `ConnectError` retired the whole catalogue |
| 2026-09-05 | `test_forge_jobs.py::test_a_failed_sync_does_not_carry_the_upstream_message` | `error=str(failure)` instead of the code | failed | `https://ghcr.io/v2/ token=ghp_secret123` reached a column rendered on a page |

The second is `MI0102`'s rule one subsystem over, and it is worth restating because the two
leaks look different and are the same: a *provider* error names an endpoint and a key, and a
*registry* error names an endpoint and a token. Neither belongs in a string a curator reads.

**And the scaffold job, finishing Task 7's job table.**

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_forge_jobs.py::test_a_scaffold_failure_fails_at_scaffolding_not_at_queued` | `stage=QUEUED` on the failure | failed, with the code test | a retry would have queued a model against a bundle that does not exist |
| 2026-09-05 | `test_forge_jobs.py::test_a_duplicate_scaffold_is_skipped_rather_than_rewriting_the_bundle` | the `state is not SCAFFOLDING` guard removed | failed | the second delivery re-fetched the source and its compare-and-swap refused |

**A fixture that stored less than the thing it stood in for.** `test_forge_jobs.py`'s `item`
built a `ForgeCatalogueItem` with `metadata_json={}`, which was invisible while every test read
only the row's own columns — and failed the moment the scaffold job rehydrated a `CatalogueItem`
from it, which is what `forge_catalogue.record` stores and what the real code reads. It now
stores `domain.model_dump(mode="json")`, the same shape the sync writes.

That is the third fixture defect in this plan after `_item`'s zero-padded ids and the empty
`Base.metadata` scan, and the shape is identical each time: **a fixture is only as good as the
field somebody eventually uses.**

## The generation walk, the chat answer, and publishing — 2026-09-05

Task 7's job table finished: all five bodies exist and both worker lists are complete.
`generate_forge_revision` walks claim → dossier → `generate.run` → apply → revision →
`validating` → `review`.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_forge_jobs.py::test_an_unchecked_candidate_is_never_recorded_green` | `row.green = True` in `_record_verdict` | failed, with the walk test | a candidate nothing validated was approvable |
| 2026-09-05 | `test_forge_jobs.py::test_a_generation_claims_before_it_calls_anything` | the claim moved after the model call | failed, with three others | the duplicate window became the whole 227s call |
| 2026-09-05 | `test_forge_jobs.py::test_a_refused_publish_returns_to_review_rather_than_failing` | a refused publish routed to `failed` | failed | `MF0101` sent a curator through `retry`, re-running a generation nobody asked for |

**`green` is the one that would have been most expensive.** `approval_refusals` reads exactly
that field, so an unchecked candidate recorded as green is a curator approving on the strength
of a check that never ran — the failure the whole review step exists to prevent. Nothing runs
the validation ladder from this worker yet, so `green` stays false and `MI0108` says *not yet
checked* rather than *failed*: a boolean cannot carry that distinction and the page needs it.

**Claiming before calling is not an ordering preference.** A second delivery arriving mid-call
finds the row at `generating` and stops. Claim afterwards and the window is the length of the
model call, which is the one measurement this plan has: 227 seconds.

**Two older tests had encoded a smaller job as a claim.** `test_a_claim_moves_a_queued_adaptation
_to_generating` asserted the job *ended* at `generating`, which was true while the body was a
stub and false once it walked. The sweep tests had the same shape — they reached `generating` by
running the generation job, so they were testing the generation path with the sweep as an
afterthought. They claim directly now, through `_held`.

## The forge's HTTP surface — 2026-09-05

Task 8: twelve paths, fourteen operations, three services. §7's opening sentence — *no request
body accepts a path, provider key, base URL, or model name* — is held as a literal field
allowlist, because every one of those is a `str` and no rule can tell them apart.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_forge_routes.py::test_no_request_body_accepts_a_path_a_key_or_a_model` | a `registry_root: str` added to `Start` | failed, with the behavioural test | a browser could choose what only `settings` may |
| 2026-09-05 | `test_forge_routes.py::test_the_table_covers_every_request_body_on_this_surface` | a `Sneaky(BaseModel)` with `base_url` added to `forge.py` | failed | a request body nobody listed passed the allowlist |
| 2026-09-05 | `test_forge_routes.py::test_a_queued_mutation_answers_202` | the 202 dropped from `POST /adaptations` | failed | a page reading 200 as done would show a finished adaptation that had not started |
| 2026-09-05 | `test_openapi.py::test_every_operation_is_named_by_hand` | — | **fired on the first run of the new router** | fourteen operations existed that the literal table did not name |

**The third of these is the same construction for the third time.** `test_egress.py` lists what
may leave, `test_ai_schemas.py` lists what a model may say back, and this lists what a caller may
send. All three exist because the thing being forbidden — a path, a credential, a destination —
is indistinguishable by type from the thing being allowed.

**A `KeyError` was a 500 on every route that could raise one.** The services raise
`KeyError(identifier)` for an adaptation, revision or catalogue item that does not exist — a
convention older than any of them being reachable over HTTP, and one nothing on the wire
honoured. Found by writing a test that asked for an adaptation that is not there and expecting
404. `missing_handler` answers 404 now, and `REFUSES` declares it so a generated client types it.

**Two of my own tests were wrong before the code was.** `forge_adaptations.begin` returns an
`AdaptationRow` and I passed it where an id belonged — SQLAlchemy reported *cannot adapt type
AdaptationRow* rather than anything about the code under test. And
`test_the_older_endpoints_are_still_served` asserted `/api/sources` and `/api/contracts`, which
are prefixes rather than endpoints: a test that would have passed on a system where nothing
under them existed.

## The Registry section in a browser — 2026-09-05

Task 10: the shell's third tab, and the three screens under it. **These are the first forge
guards that live in `frontend/`**, which matters because the recurring lesson on this project is
that a Python suite is blind to appearance and to the URL — and the URL is where two of these
defects were.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `Registry.test.tsx::writes a chip into the URL so the view can be sent to somebody` | `patch({status, page})` back to `setStatus(...)` then `setPage(...)` | failed | `expected '' to contain 'status=outdated'` |
| 2026-09-05 | `test_forge_catalogue.py::test_counts_read_what_landed_rather_than_reporting_nothing_ever_did` | `landed_of(source)` back to `{}` | failed | `assert 0 == 1` — every source card's `current` was structurally zero |
| 2026-09-05 | `test_forge_catalogue.py::test_a_published_tool_goes_outdated_when_upstream_moves` | the same | failed | `assert (0, 0) == (0, 1)` |
| 2026-09-05 | `test_forge_catalogue.py::test_one_tool_is_found_past_the_first_page` | `session.get` back to a scan of the first 200 rows | failed | a `KeyError` for a tool that exists |
| 2026-09-05 | `tokens.test.ts::names no colour outside the token file` | — | **fired on the first run** | `#1C262B` lifted from the artboard into `Overview.tsx` |
| 2026-09-05 | `test_forge_routes.py::test_the_table_covers_every_request_body_on_this_surface` | — | **fired on the first run** | `CatalogueRow`/`CataloguePage` were models the table did not classify |
| 2026-09-05 | `router.test.tsx::offers no way into the forge from the frame` | — | **fired on the first run**, correctly | the premise changed: `/forge` is a built section now, so the assertion inverts |

**Two `useUrlState` setters in one handler clobber each other**, and that is the defect worth
carrying forward. Both close over the same `params` from the render that made them, so the
second builds its copy from a `URLSearchParams` that never saw the first — setting a filter and
resetting the page number is exactly that shape, and the filter silently does not apply. It was
found only because the test asserted `router.state.location.search` rather than the rendered
table: **the table looks right either way**, because the query it did not send would have
returned the same fixture. `useUrlPatch` is the fix and it is a shared hook rather than a local
helper, so the next screen that needs two keys gets the correct tool.

**The first version of that test asserted `window.location.search` and failed for the wrong
reason.** A memory router never touches `window.location`, so the assertion read `''`
unconditionally — it would have "caught" the defect on code that did not have it. A guard that
fails for a reason other than the defect is not evidence, and this one only became evidence
after it was pointed at the router.

**Three figures on the front door were structurally zero and no test said so.** `overview()`
defaulted `landed` to `{}` and its own docstring said the result was *"wrong but visibly so"* —
it was not visible at all: the bar rendered, the numbers added up, and every source read as
though nothing had ever been adapted. `LandedSource` is now read from `ForgeAdaptation.
source_digest`, which is a narrower claim than the registry would make and the only one anything
can currently answer; the caveat is on `landed_of`.

## The review page — 2026-09-05

Task 11: one route for every state of an adaptation, and the screen where a person decides
whether a candidate is true. **The claim every guard here protects is one sentence** — a model's
proposal must be distinguishable from a fact read off the source — and it is the claim the whole
product rests on, so it is worth naming which guards actually hold it.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_forge_candidate.py::test_a_port_says_whether_it_was_read_or_proposed` | `origin` hard-coded to `derived` | failed | a proposal reported as a source fact |
| 2026-09-05 | `Adaptation.test.tsx::tells a model's proposal from a source fact on the graph` | `LOOK[port.origin]` → `LOOK.derived` | failed | `Unable to find an element with the title: AI proposed` |
| 2026-09-05 | `test_forge_candidate.py::test_a_hole_and_its_field_address_one_thing` | the join keyed on `hole.id` instead of `_key(hole.pointer)` | failed | a settled field lost its hole id, its evidence and its inspector |
| 2026-09-05 | `test_forge_candidate.py::test_a_value_keeps_its_json_spelling` | `json.dumps` → `str` | failed | `['coordinate_sorted']` and `coordinate_sorted` rendered alike |
| 2026-09-05 | `test_forge_state.py::test_approval_reports_every_condition_at_once` | `standing` sliced to `[:1]` | failed | `assert 1 > 1` — six clicks to learn six facts |
| 2026-09-05 | `Adaptation.test.tsx::explains every blocking condition at once` | `<WhyBlocked>` removed from the Overview tab | failed | a disabled Approve with no visible reason |
| 2026-09-05 | `Adaptation.test.tsx::shows a pending turn immediately` | the pending branch made unreachable | failed | *sent* and *lost* looked the same for 227 seconds |
| 2026-09-05 | `tokens.test.ts::names no colour outside the token file` | — | **fired on the first run** | the modal scrim was `rgba(8,11,13,.72)` in a component |
| 2026-09-05 | `test_forge_routes.py::test_the_surface_is_the_paths_the_plan_names` | — | **fired on the first run** | `/candidate` and `/approval` were not in §7's twelve |
| 2026-09-05 | `test_openapi.py::test_every_operation_is_named_by_hand` | — | **fired on the first run** | two operations the literal table did not name |

**One probe was inert and the fix was to the probe, not to the guard.** Setting
`revision_id=None` in `standing` *adds* a refusal, so `len(refusals) > 1` still held — the
revert did not reproduce the defect the test is about. Slicing the result to `[:1]` does, and
that is what the row above records. A revert that leaves a guard green is only evidence when the
revert actually is the defect; otherwise it is a revert that proves nothing, which is exactly the
shape W2's batching test had.

**A fixture bug cost three rounds and is worth writing down.** `Adaptation.test.tsx` routes a
stubbed `fetch` by path, and `/api/forge/adaptations/ad-1` is a *prefix* of
`.../ad-1/candidate` — so a `includes()` router answered the candidate request with the detail
body, and the page rendered *nothing has been scaffolded* against a fixture that had one, or
crashed on a field the wrong body lacks. Matching the **longest** fragment inverted the bug
rather than fixing it, because `/adaptations/ad-1` is the longer string. Matching the path's
**tail** is the rule that actually distinguishes a resource from its sub-resource, and it makes
an endpoint the map does not name a 404 — which several of those tests are about.

**A `str` and a JSON string are the same width on a screen.** `ContractField.value` is JSON
rather than `str(value)` because `['coordinate_sorted']` and `coordinate_sorted` render
identically otherwise, on the one screen whose job is to show exactly what will be written. That
is the same class as `frozenset` having no stable order: a difference the reader cannot see is a
difference the reader cannot check.

## The local model lane — 2026-09-05

Task 12: an `ai-worker` and an opt-in `ollama` in Compose, one spelling for model access, and
`/health/ai`. **Almost everything here lives in YAML or in an environment variable**, which is
the class of thing every other guard in this repository is blind to — the same gap `make dev`'s
own history keeps demonstrating.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_compose.py::test_the_forge_services_agree_on_where_the_workspace_is` | `ai-worker`'s workspace moved to `/app/ai-workspace` | failed | a generation job would refuse `MF0008` for a draft that is right there |
| 2026-09-05 | `test_compose.py::test_prod_keeps_the_forge_paths_the_base_has` | the `.run/drafts` mount removed from prod again | failed | the artifact would live in one container's ephemeral layer |
| 2026-09-05 | `test_compose.py::test_the_telemetry_backend_is_opt_in` | `profiles: [ai]` removed from `ollama` | failed | `make dev` would pull gigabytes |
| 2026-09-05 | `test_compose.py::test_the_ai_lane_is_configured_by_the_shared_names` | a `MENDEL_AI_MODEL` added beside `COMENI_AI_MODEL` | failed | two answers to *which model* |
| 2026-09-05 | `test_ai_health.py::test_the_credential_never_reaches_the_response` | the api key appended to the reported model id | failed | a key in a response read over somebody's shoulder |
| 2026-09-05 | `test_ai_health.py::test_a_hosted_model_is_reported_and_never_probed` | the base-url condition dropped from the probe | failed | a health check that bills somebody to ask whether the wires are connected |
| 2026-09-05 | `test_ai_health.py::test_the_probe_does_not_wait_on_the_fault_it_reports` | `conn_retries` back to 5 | failed | several seconds to answer *the broker is down* |
| 2026-09-05 | `test_compose.py::test_the_stack_is_nine_services` | — | **fired on the first run** | `ai-worker` arrived without a line in the overlay |
| 2026-09-05 | `test_compose.py::test_prod_closes_the_ports_with_reset_rather_than_an_empty_list` | — | **fired on the first run** | its derivation counted only the default stack |
| 2026-09-05 | `test_openapi.py::test_every_operation_is_named_by_hand` | — | **fired on the first run** | `aiHealth` was not in the literal table |

**The literal service list earned itself a second time.** `test_the_stack_is_nine_services` was
written when `wiener-postgres` and `wiener-api` arrived with a published port the overlay had
never heard of, and its docstring says so. `ai-worker` arrived the same way — Task 12's box says
*add the services* and says nothing about the overlay — and the list caught it in the first run.
It is now `test_the_default_stack_is_these_ten_services`.

**A guard fired correctly and its derivation was still too narrow.**
`test_prod_closes_the_ports_with_reset_rather_than_an_empty_list` derives how many `!reset`s the
overlay should carry from the services that publish a host port — but from the *default stack*,
so `ollama` (profiled, publishes a port, correctly reset in prod) read as one reset too many. The
fix was to the derivation, not to the overlay: it now counts the services the overlay actually
names. **The guard was right that something did not add up, and wrong about what.**

**`.run/drafts` was missing from the prod overlay and had been since August.** The base carries
a comment explaining that `keep` (api) writes the artifact and the gate job (worker) runs
Nextflow in it, and that setting the env var with nothing behind it put the file in one
container's ephemeral layer — fixed in the base on 2026-08-23 and never carried across, so
`make prod` still had exactly the bug the comment describes as fixed. Found by writing the
*identical paths* test this task's box asks for, which is the second time a comment about a fix
has outlived the fix in a neighbouring file.

**Two answers to "which model" existed and neither was wrong on its own.**
`mendel_api.settings` declared `MENDEL_AI_MODEL` and `MENDEL_AI_BASE_URL`; `comeni_ai.access`
declared `COMENI_AI_MODEL`, `COMENI_AI_API_KEY` and `COMENI_AI_BASE_URL` and its own docstring
called itself the shared surface. An operator's `.env` had to know which consumer read which,
and only one of the two could hold a credential — so a hosted lane needed a `MENDEL_AI_API_KEY`
that would have been a *third* home for a key, on a settings object that prints in a traceback.
`model_access()` reads the one surface.

## The publication boundary — 2026-09-05

Task 13: staged, locked, checked, recoverable — and a walk that closes the loop. **Publication
is the door with no undo**, so every guard here is about what happens before anything is written
or what the checkout looks like when something goes wrong.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_land_boundary.py::test_a_registry_that_moved_since_validation_is_refused` | the `expect_base` comparison disabled | failed | a contract published into a registry it was never checked against |
| 2026-09-05 | `test_land_boundary.py::test_a_failure_mid_write_leaves_no_branch_and_no_files` | `_rewind` removed from the `except` | failed | a half-written branch the next publication refuses as a dirty tree |
| 2026-09-05 | `test_land_boundary.py::test_two_publications_into_one_checkout_take_turns` | `flock` removed from the lock | failed | two publications racing on one HEAD |
| 2026-09-05 | `test_full_cycle.py::test_the_loop_closes` | `approved_by` back to `_worker(ctx)` | failed | `approved_by: worker:walk` in a registry file that outlives the deployment |
| 2026-09-05 | `router.test.tsx::sends /forge/queue to /forge/work` | the redirect deleted | failed | a link in four journal entries 404ing |
| 2026-09-05 | `test_land_boundary.py::test_staging_cannot_write_into_a_registry` | a `registry:` parameter added to `stage` | failed | somewhere to write is all a composing step needs to stop composing |
| 2026-09-05 | `test_diagnostics_registry.py::test_the_generated_table_is_current` | — | **fired on the first run** | `MF0108` declared and the page not regenerated |

**One probe was inert and the guard was strengthened rather than the probe fixed.**
`test_staging_writes_nothing` scanned the registry directory for new files — and reverting
`stage` to write one left it green, because the injected write went to the working directory
while the scan looked at a checkout. It is now `test_staging_cannot_write_into_a_registry` and
asserts the **structural** fact: `stage` is not *given* a registry, so there is no root for it
to write under, and adding one is a signature change somebody looks at. The directory scan stays
beside it as the behavioural half.

That is the second inert probe in three tasks (`forge_state.standing` was the first), and the
two failed differently in a way worth keeping: that one's *revert* did not reproduce the defect,
this one's revert did and the *guard* could not see it. A revert that leaves a guard green is
only evidence once you know which of the two it was.

**The walk caught the attribution defect this task fixed**, which is the case for having one at
all. Every unit test passed with `approved_by=_worker(ctx)`: nothing else in the suite reads a
landed contract's provenance, because nothing else in the suite lands one and then opens it.
`assert "approved_by: rafael" in contract` is one line and it is the only line in the repository
that would have noticed.

**A fixture registry with no `roles/` refused the walk on its first run**, with `MD0302` — the
loader enforcing invariant 7 against a role no layer declares. That is the shape of finding a
walk exists for: not a bug in the code, a gap between what one half writes and what the other
half will accept.

## The walk, driven for real — 2026-09-05

Task 13's last three boxes were left for an operator and then done here instead: the stack was
brought up, a real local model (`ollama/gemma3:12b`) drafted a contract, a person corrected one
value and approved it, the registry took it, a pipeline resolved through it, and every Registry
page was screenshotted beside its artboard.

**Six defects, and not one of them was findable by a test that was already written.** Every
suite was green before this and green after; what changed is that something ran.

| what broke | how it showed | where it was |
|---|---|---|
| both workers died when Redis restarted and stayed dead | `docker ps` showed a green stack with no worker in it | no `restart:` on any worker in the base compose file — only `web` had one |
| **every generation failed before reaching the model** | `TypeError: sequence item 0: expected str instance, tuple found` | `sorted(stack.roles)` iterates a Pydantic model and yields `(field, value)` pairs; it wanted `.names` |
| a 60s timeout with 600 configured | `litellm.Timeout: Connection timed out after 60.0 seconds` | the `api` service got three of the six `COMENI_AI_*` names and the worker got all six |
| a model that answered was reported as unreachable | the page said *the model could not be reached*; it had replied and been refused | `sanitised()` said that sentence for every failure on the model path |
| **a contract landed and the whole registry stopped loading** | `MD0302: declares role 'gene_prediction', which no layer declares` | `stage()` validated types and not roles — `ModuleContract.load` checks states, and roles are checked one level up by `layers.load` |
| ~900px of empty ground on every Registry page | one screenshot | the four pages returned a fragment of *two* elements into `grid-rows-[auto_1fr]`, so the **subnav** took the `1fr` row |

**The role hole is the one worth reading twice**, because it is a hole in what this very task
built. `stage()`'s whole argument is *everything that can refuse, refuses before git is touched*,
and it refused on types while a role sailed past — so a candidate landed, and the registry it
landed in would not load. The automated walk missed it for the most ordinary reason there is:
its fixture registry declared the role its fixture used.

**The layout defect is the third time the same lesson has arrived.** 421 frontend tests passed
over it through four tasks. jsdom computes no layout, so a page can be structurally perfect and
visually broken and nothing in the suite has an opinion. `.design/_shots.py` exists now for the
same reason `_prev.py` does.

**Two findings recorded rather than fixed.**

`stage()` refusing a role is right, and it leaves a real gap one level up: **`forge land` writes
new *types* with the contract that wanted them and has no equivalent for a *role*.** A tool whose
job the registry has no word for cannot be published at all without a separate hand-written
commit — which is what this walk did. Whether a role should ride along the way a type does is a
judgement about how much one approval may carry, and §4.2's *one review, not two* argues both
ways: a type with no consumer cannot be judged, and a role is scientific policy in a way a type
is not.

And a candidate for a source that ships no Nextflow lands `MD0100 unverified` — correct, and it
means the published contract is not runnable until something vendors or generates a module. The
build says so; the review page's Files tab shows no files. Both are honest and neither is a
finished loop.

## The validation ladder, wired — 2026-09-05

**`green` was a constant, so nothing had ever been approvable through the front door.**
`_record_verdict` hardcoded `False` beside `MI0108` — *the ladder is not wired to this worker
yet* — and `approval_refusals` reads exactly that field. Every walk that got past approval did
so by moving the row by hand, including both of mine.

`verify.verify` had been fully built the whole time: six rungs, its own test file. The worker
simply did not call it, and `ai_generate.run`'s `validate` was `lambda _: ()` — so the repair
prompt showed *"(none recorded)"* under *what validation said* and had nothing to repair
against. A model asked to correct a proposal without being told what was wrong is a model asked
to try again.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-05 | `test_full_cycle.py::test_a_candidate_can_become_approvable_through_the_front_door` | `row.green` back to the constant `False` | failed | the verdict stopped following the rungs |
| 2026-09-05 | `test_land_boundary.py::test_the_ladder_can_reach_green_against_the_real_registry` | — | **new, and it asserts the half nothing did** | every existing rung test drives a *refusal*; none showed a candidate could pass |
| 2026-09-05 | `test_forge_jobs.py` (four `_generate` fakes) | — | **fired on the first run** | the 2-tuple return became a 3-tuple and every fake said so |

**A check that can only refuse is a check somebody disables.** `verify.py` had eleven tests and
every one drove a rung to a refusal — which is the interesting half and not the whole claim.
Running it against the *shipped* registry on a complete candidate passes all six rungs, and
that is now a test, so `green` is reachable and provably so.

**`MI0114` is new and it is a diagnostic rather than a crash.** A model may only answer a hole
that exists, with a value from its candidate set; when `render.apply` refuses (`MF0402`,
`MF0003`) that is the strongest validation result there is, and it now goes back into the repair
prompt where a model can act on it. Killing the job instead turned the tightest guarantee in the
system into a worker traceback nobody reads.

## The scaffolder, run for the first time — 2026-09-06

`_derive_and_write` is monkeypatched in every test that touches it, and both walks hand-built
their scaffolds. **Nothing had ever read a real tool and produced its holes** — the
differentiator, with no evidence behind it.

Run against nf-core `fastqc` at a real commit, it works, and the output is the claim: seven holes
addressed **semantically** (`consumes.reads.type_id`, not `consumes[0].type_id`), each carrying
what it asks, why it is open, whether it is required, whether the legal list is exhaustive, the
legal values, and a ranked suggestion where the arithmetic was confident —
`consumes.reads.type_id → fastq.reads`, correct, with no model involved. `priority_because` comes
back `exhaustive: False` with no suggestion, which is right: it is prose, not a closed choice.

**And every hole cited nothing.**

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-06 | `test_bundle.py::test_every_hole_cites_the_evidence_it_rests_on` | `holes_of(derived, observation)` — the `source` argument dropped | failed | `assert set()` — no hole cites any evidence |
| 2026-09-06 | `test_prompt_goldens.py` (three) and `test_scaffold_goldens.py` | — | **fired on the first run**, correctly | the prompt a model is shown changed, which is what a golden is for |

**Two evidence systems existed and nothing bridged them.** `assemble` gives every hole the
`Excerpt`s that bear on it — the tool's description plus that port's own documentation. The
bundle numbers the source's excerpts `E001…` so a model can cite one and `admit()` can check the
citation. `ScaffoldHole.evidence_ids` is the join, and `holes_of` never populated it, so every
hole ever built reached the model reading *related evidence: (none)*.

The excerpts were all present in the dossier's evidence section — the model could see them and
could not be told **which one bears on the question in front of it**. Grounding a hole in the
text that settles it is two of the three fixes behind the forge's measured 69% → 88%, and the
third was that the question never said what it was about. After the bridge, `fastqc`'s holes cite
`E001` plus their own port's excerpt, and they differ per hole — which is the point.

**The golden files are where this became visible and reviewable.** `test_prompt_goldens.py`
exists so a change to what a model is shown is a diff somebody reads, and it produced exactly
that: `+related evidence: E001`, seven times, and a moved prompt digest.

**One small dishonesty found and left.** `bundle()` on an item with an empty `source_revision`
answers `MF0201: … the revision may have moved`, when the truth is that there is no revision. The
real path always has one from the sync, so it is only reachable by driving the adapter by hand —
recorded here rather than fixed.


## 2026-09-06 — the upstream credential, and the parameter nothing ever filled

**The authenticated path was dead code that read as working.** Both catalogue adapters declared
`token: str | None = None`, both built a correct `Authorization` header from it, and every
construction site in the API spelled `adapter_for(client)` — so no token had ever been passed. A
full nf-core sync costs roughly two thousand requests (a commit, a tree, and a `meta.yml` per
module) against a sixty-per-hour anonymous ceiling, which is why no source had ever synced and
every catalogue row so far was seeded by hand.

The symptom is the part worth carrying: **it is not an error.** A missing credential here does
not refuse, it rate-limits — so the failure presents as a slow or flaky upstream, which is the
one diagnosis nobody acts on.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-06 | `test_source_auth.py::test_a_configured_token_reaches_github` | `open_adapter` back to `kinds[name](client)` — the spelling both call sites used | failed, both adapters | `assert None == 'Bearer probe-token…'` on `api.github.com/repos/pegi3s/dockerfiles/commits/master` |
| 2026-09-06 | `test_compose.py::test_the_token_reaches_every_service_that_reads_an_upstream` | `COMENI_FORGE_GITHUB_TOKEN` deleted from `worker` | failed | `assert 'COMENI_FORGE_GITHUB_TOKEN' in {'MENDEL_DATABASE_URL': …}` |
| 2026-09-06 | `test_compose.py::test_no_credential_is_written_into_the_compose_file` | the token set to a literal `github_pat_…` | failed | `where 'github_pat_a_literal_secret' = str(…)` |
| 2026-09-06 | `test_compose.py::test_the_pulled_models_survive_a_restart` | — | **fired on its own service changing**, correctly | `assert any("ollama-models:" in v …)` — the mount had become `${OLLAMA_MODELS:-ollama-models}` |

**The credential moved to the base class, which is the difference between a convention and a
mechanism.** It was a subclass concern twice over and both copies were unreachable; a third
adapter now inherits both the token and `_auth()` or does not construct.
`test_the_credential_lives_on_the_base_so_a_new_adapter_inherits_it` holds that.

**The compose guard was scoped to one service and one prefix.** It looped over `ai-worker`'s
`COMENI_AI_` names, and the new token landed on three services — outside the loop on both axes.
Widened to every service and every `COMENI_` name: a guard that only watches where the last
credential went is a guard that misses the next one.

**A guard firing on the change that broke it is the system working.** `test_the_pulled_models_
survive_a_restart` asserted the literal string `ollama-models:`, and making the mount an operator
setting broke that substring while keeping the property. The property it was protecting — an
operator who configures nothing lands on a named volume rather than an anonymous one — is what it
asserts now, and it is stronger for having been about the default rather than about a literal.

## 2026-09-06 — the catalogue walk, and 2,400 requests for a 5.8 MB file

**Measured, after guessing wrong twice in one afternoon.** The nf-core sync cost about 2,400
GitHub API requests and never once completed: the recursive tree endpoint is capped and
nf-core is past the cap, so it fetched a subtree per module directory (~700) and then each
module's `meta.yml` as an individual git blob (~1,700). Against a 5,000-per-hour authenticated
budget that is one sync per hour at best, and two overlapping syncs exhausted the window
outright. Adapting a *single* tool repeated the same walk — ~700 requests to locate a directory
whose path it already had.

The whole repository is one 5.8 MB archive.

| | before | after |
|---|---|---|
| requests per sync | ~2,400 | **2** |
| wall clock | never finished inside one budget | **10.4 s** |
| modules read | — | **2,062** |
| requests per tool adaptation | ~700 | **2** |

**The estimate was wrong before the fix and the measurement was cheap.** "~1,500–2,100" was
asserted twice in one conversation and the real figure was ~2,400 per sync, which only became
visible when two concurrent syncs spent 5,000 and GitHub said so in a header. A count was one
request away the whole time.

**`GET /rate_limit` lies for a fine-grained token.** It reported `used: 0, remaining: 5000`
while a real request in the same second returned `x-ratelimit-used: 5000` and a 403. That
mis-diagnosis is what sent this session looking for a wiring bug that did not exist. The
authoritative budget is the `x-ratelimit-*` headers on a real response; `/rate_limit` is not a
second opinion, it is a wrong one.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-06 | `test_source_nfcore_catalogue.py::test_an_archive_with_no_modules_is_refused_rather_than_published` | — | replaced `test_a_truncated_tree_does_not_publish_a_short_total`, whose mechanism no longer exists | an archive cannot truncate; what can still happen is an archive holding nothing under `modules/nf-core/` |
| 2026-09-06 | `test_editing_a_modules_test_moves_its_digest` | — | rewritten: it edited a *declared* sha, and shas are now derived from bytes | a test that edits an id and not the file would assert nothing |

**Two mechanisms went away rather than being fixed.** The truncation detection, the subtree
fallback, and the `complete=False` refusal existed to stop a short total being published. An
archive is the repository by construction, so there is no cap to detect and no partial listing
to refuse — the guard that replaced them checks the one failure that survives.

**`content_digest` had to keep its value, and that is why `_blob_sha` computes git's own id.**
The digest of a module is built from its sorted `(path, blob sha)` pairs, and those shas used
to come from the tree API. Recomputing them as `sha1("blob <len>\0" + bytes)` keeps every
existing digest byte-identical, so no adapted tool reads as outdated because of a change to how
the files were fetched. A different hash would have aged the whole registry at once — which is
precisely the noise the per-module digest exists to prevent.

## 2026-09-06 — driving the loop, and the four defects nothing could see

**The deterministic half had never been run against a real catalogue row**, and every stage of
the automated chain was broken in a way no test could reach. Each was found by fixing the one
before it and running again, which is the pattern worth carrying: a loop nobody has driven has
as many defects as it has stages.

| what | where it surfaced |
|---|---|
| `write_bundle` handed no `source=` | every generation would fail reading *no stored source*, one layer from the omission |
| nothing wrote the derived `Scaffold` at all | `candidate()` answered 404 for **every** real adaptation |
| the scaffold job enqueued nothing after moving the row to `queued` | an adaptation sat in `queued` forever; `retry` reads `failed_stage` and refuses a row that has not failed |
| `workspace.load(adaptation_id)` in four places | the CLI draft layout, which cannot address an adaptation |

**Why no test saw any of it.** `_derive_and_write` is monkeypatched in every test that touches
it, so nothing had watched it lay out a directory — and the review-page fixture called
`workspace.save(Draft(...))` immediately before `write_bundle`, under a docstring saying it lays
things out *the way the jobs do*. **The fixture was supplying the file the job never wrote.**
Ten tests passed over a page that answered 404 in production.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-06 | `test_forge_candidate.py::test_the_scaffold_job_writes_everything_the_review_page_reads` | both keyword arguments dropped from `write_bundle` | failed | `E 'draft'` — the call names neither half the readers need |
| 2026-09-06 | `test_adaptations_use_the_adaptation_layout.py::test_no_adaptation_is_read_through_the_cli_draft_loader` | one call put back to `workspace.load(adaptation_id)` | failed | `assert not [('load', 'adaptation_id')]` |
| 2026-09-06 | `test_forge_jobs.py::test_scaffolding_queues_the_generation_that_follows_it` | — | new; holds `queued` meaning something is queued | |

**Two layouts in one workspace is the root cause, and the scan is the fix.** `save`/`load`
address a draft by the name a person gave it; `read_draft`/`write_draft` address an adaptation
by its id. They take the same type and return the same type, so the compiler cannot tell them
apart and a reader will not either. Four call sites got it wrong, each failing a layer away, and
each found only by driving the loop one stage further. The scan finds all of them at once.

**A fixture that sets up more than its subject does is a fixture that hides what the subject
forgot.** That is the sentence to carry out of this one.

## 2026-09-06 — the question nobody could answer, and 135 seconds spent re-reading one sentence

Driving `nf-core:seqkit/fq2fa` with a local `gemma3:12b` produced a clean, interpretable split:
**every hole carrying a candidate set was answered, and two were skipped.** One of those was our
fault and it is the interesting one.

**`roles` had no expressible answer.** It is `list[RoleName]` on the contract and every landed
one reads `roles: [qc_per_sample]`, but `Answer.value` was a single `str`. A model asked for
*these two roles* had no shape to say it in, so declining was the least-wrong thing available.
Three attempts, three skips. The vocabulary argument on that field — *every hole's vocabulary is
strings, and typing it per kind would put the vocabulary in two places* — was and remains right;
it simply never covered **how many**.

**And the arity is derived, not listed.** `list[X]` on the contract field is the fact, and a
second table of which fields are multi-valued goes stale the first time a field changes arity.
That is A33 in the shape it always takes.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-06 | `test_ai_schemas.py::test_the_roles_hole_a_scaffold_actually_builds_says_it_takes_several` | `multiple=_takes_several(...)` deleted from the hole construction | failed | `where False = ScaffoldHole(id='roles', …, multiple=False).multiple` |
| 2026-09-06 | the same test, **first version** | the same deletion | **passed** | it called `_takes_several` directly, proving the helper worked and nothing about the hole a model is handed |
| 2026-09-06 | `test_scaffold_goldens.py` (both) | the same deletion | failed | the golden is the artifact, so it caught what the named test could not |
| 2026-09-06 | `test_ai_generate.py::test_a_repair_that_changes_nothing_stops_the_loop` | — | new | |
| 2026-09-06 | `test_ai_generate.py::test_a_proposal_that_never_went_green_is_still_returned` | — | new | |

**A guard that tests the helper instead of the wiring is the failure this file exists for**, and
it happened here in the same hour as a fixture that supplied a file the job never wrote. Both
pass on broken code, both read as coverage, and the only thing that separates them from a real
guard is watching them fail against the specific defect.

**Two stopping conditions in one test measured neither.** `test_the_loop_stops_after_two_repairs`
scripted five *identical* answers, so after the short-circuit landed it was triggering both the
repair ceiling and the no-change break — and a test that fires on either cannot say which one
held. The ceiling test now scripts answers that differ, and the short-circuit has its own.

**205 seconds of correct answers were being discarded.** The loop returned `proposal=None` after
exhausting its repairs, so a run that answered four of six questions gave a curator an empty
candidate and an `unresolved` count of `0` — because there was no proposal to count against.
`succeeded()` is `proposal is not None` and never meant *green*.

**135 of those 205 seconds were two repairs producing byte-identical proposals.** Three attempts,
three identical `response_digest`s. At temperature 0 that is the expected case rather than a
surprise, and it is one comparison to detect.

## 2026-09-13 — the living pipeline's first-run screen, and a colour that meant nothing

Found by rendering the first-run screen beside `LivingOpen`, not by any test. The living-pipeline
plan's Tasks 1–13 recorded their reverts in the plan's execution records; these are the guards
added or corrected today.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-13 | `frontend/src/tokens.test.ts::maps every palette token worn as a colour utility into the theme` | deleted `--color-ink-4: var(--ink-4);` from `main.css`'s `@theme` | failed | `text-ink-4 (build/Rail.tsx, build/RunSheet.tsx, build/Settings.tsx, build/living/DecisionLog.tsx, build/living/LivingNode.tsx, build/living/blocks/Block.tsx, forge/registry/Adaptation.tsx, home/First.tsx, runs/Run.tsx, runs/Timeline.tsx)` — **and on first run, with the fix present, it named `bg-node (forge/registry/ReviewGraph.tsx)`**, a second instance nobody knew about |
| 2026-09-13 | `frontend/src/tokens.test.ts::reaches the utilities it checks` | — | new | asserts `text-ink-4` and `text-ink-3` are found, so a broken walk cannot pass by reaching nothing |
| 2026-09-13 | `frontend/src/reported.test.ts::references that error in every component that calls one` | — | **fired on a correct file** | reported `home/useBegin.ts` deaf: a hook's own file names the hook and was counted as its caller. Corrected to exclude hook files; then deleting `begin.error` from `home/First.tsx` failed naming `home/First.tsx` |
| 2026-09-13 | `frontend/src/build/living/Keep.test.tsx::asks once after a burst of commits` | preview debounce set to `0` | **passed — inert** | one 1.2s `act` flushed six revisions into one render. Rewritten as forty short acts; the same revert then failed `expected 5 to be 1` |
| 2026-09-13 | `frontend/src/home/First.test.tsx` (5 tests) | `live` forced true · mode ignored · blank sentence allowed · no session id in the URL | failed, each only its own | always-live failed the three no-model tests; the rest failed one or two readiness tests each |
| 2026-09-13 | `frontend/src/home/First.test.tsx::where /build goes` (2 tests) | `BuildRoute` always living · never living | failed, each only its own | the draft test first passed against always-living, because `LivingBuilder` with no session renders its hint rather than `living-loading`; it now also asserts that hint is absent |

## 2026-09-29 — the living pipeline's gathering (14.7.2–14.7.3)

Watched failing while building the protocol object, the derived state machine and gathering; the
plan's execution record (`docs/superpowers/plans/2026-09-28-the-consultant-gathering.md`) has the
rest.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-09-28 | `packages/mendel-api/tests/test_authoring_protocol.py` (load-time checks) | `card` set planned; a second built `read_goal→done` on the same event | failed, each its own | `built edge read_goal→card touches a planned node`; `understanding on goal_returned leads to both goal_review and complete` |
| 2026-09-28 | `tests/repo/test_protocol_doc.py::test_the_protocol_diagram_is_fresh` | one node label changed in `protocol.py` | failed | `authoring-protocol-diagram.md is stale — run: uv run python tools/generate_protocol_doc.py` |
| 2026-09-29 | `tests/guards/test_construction.py::test_data_profile_is_constructed_in_one_place` | a scratch `DataProfile(measurements=[])` in `mendel_api/_scratch_guard.py` | **passed — inert for the API** (issue 165); after scanning `mendel-api` too, failed | `… construct one directly: packages/mendel-api/src/mendel_api/_scratch_guard.py:5` |
| 2026-09-29 | `packages/mendel-resolver/tests/test_families_through_the_loader.py` (issue 194) | the `families.check(vocabulary.types)` call removed from `layers.load` | 4 of 5 failed; restored, 5 passed | `DID NOT RAISE <class 'comeni_core.declared.families.UnknownFamilyError'>` |

## 2026-10-01 — settings (14.7.5)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-01 | `tests/guards/test_settings_secrets.py::test_no_settings_response_and_no_stored_row_holds_the_plaintext` | `Installation.shown` returned the plaintext as `value` for a secret | failed on the first PUT; restored, passed | `PUT leaked the secret` |
| 2026-10-01 | `tests/guards/test_settings_secrets.py::test_no_reported_token_reaches_the_menu` | the GitHub token reporter returned `os.environ["COMENI_FORGE_GITHUB_TOKEN"]` instead of `token_state(...)` | failed; restored, passed | `the menu served ['COMENI_FORGE_GITHUB_TOKEN']` |

## 2026-10-01 — the registry, one folder per tool (14.7.6.1)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-01 | `tests/registry/test_registry_lint.py::test_a_module_whose_folder_is_not_its_id_is_refused` | `found += _path_is_the_id(root)` removed from `lint()` | failed; restored, passed | `assert 'MD0021' in [...]` |
| 2026-10-01 | `tests/registry/test_registry_lint.py::test_a_tool_folder_without_tool_yml_is_refused` | `found += _every_tool_says_what_it_is(root)` removed | failed; restored, passed | `assert 'MD0022' in [...]` |
| 2026-10-01 | `tests/registry/test_registry_lint.py::test_a_tools_own_type_outside_its_types_folder_is_refused` | `found += _tool_types_in_types(root)` removed | failed; restored, passed | `assert 'MD0023' in [...]` |
| 2026-10-01 | `tests/registry/test_registry_lint.py::test_a_tool_yml_whose_id_is_not_its_folder_is_refused` | — (written before the fix, from the final review) | failed before `tool` joined `_path_is_the_id`; passed after | `assert 'MD0021' in []` |
| 2026-10-01 | `…::test_a_tool_yml_that_declares_something_else_is_refused` | — (written before the fix) | failed before MD0022 read the file's kind; passed after | `assert 'MD0022' in ['MD0014', 'MD0023']` |
| 2026-10-01 | `…::test_a_type_loose_under_tools_is_refused` | — (written before the fix) | failed before MD0023 covered loose types; passed after | `assert 'MD0023' in []` |
| 2026-10-01 | `…::test_a_tools_own_type_used_by_another_tool_is_refused` | — (written before MD0024 existed) | failed; passed after | `assert 'MD0024' in []` |

## 2026-10-02 — inspector pieces (14.7.6.2)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-02 | `tests/guards/test_inspector_pieces.py::test_a_piece_imports_only_the_allowlist` | `import socket` added to `fastq.py` | failed; restored, passed | `fastq.py reaches past the allowlist: ['socket']` |
| 2026-10-02 | same | `x = open("/etc/passwd")` added to `fastq.py` | failed; restored, passed | `fastq.py reaches past the allowlist: ['<open()>']` |
| 2026-10-02 | `…::test_a_piece_has_its_declaration_code_and_tests` | `test_fastq.py` renamed `check_fastq.py` | failed (and the allowlist test, which now read it as piece code); restored, passed | `assert []` |
| 2026-10-02 | `tests/registry/test_inspection_conformance.py::test_a_case_matches_its_golden_report` | — (written before the goldens) | 15 failed with no `expected.json`; passed once each golden was generated and read against spec §5 | `FileNotFoundError: …/expected.json` |
| 2026-10-02 | `tests/guards/test_inspector_pieces.py::test_a_piece_imports_only_the_allowlist` (tightened after review) | added to `fastq.py`, one at a time: `from comeni_inspect import harness`, `io.open(...)`, `getattr(__builtins__, "open")`, `().__class__.__subclasses__()`, `from . import x`; and `import socket` in `piece/sub/x.py` | **passed — inert** for the first four and the subfolder, before; each failed after the allowlist became module-exact, `open` was banned as a method, the dunder names were banned and `piece/**` was scanned | `fastq.py reaches past the allowlist: [...]` |
| 2026-10-02 | `packages/comeni-core/tests/test_inspection_kinds.py::test_bytecode_beside_piece_code_is_not_in_the_layer_digest` | — (written before the fix) | failed: `piece/__pycache__/*.pyc` was in `declared_entries`; passed after `_declared` refused bytecode | `assert pyc not in entries` |
| 2026-10-02 | `packages/comeni-inspect/tests/test_run.py::test_a_measure_answering_badly_is_unreadable_not_a_crash` (5 cases) | — (written before the fix) | each raised out of `inspect()` (AttributeError, ValidationError, TypeError, `NaN` in JSON, SystemExit); passed after `_fact` ran inside the guard | — |

## 2026-10-02 — measured facts name their pieces (14.7.6.3)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-02 | `packages/comeni-core/tests/test_measured_pieces.py::test_an_empty_measured_serialises_exactly_as_before` | `exclude_if` removed from `Measured.pieces` and `.evidence` | failed; restored, passed | the dump gained `pieces: []` and `evidence: null` |
| 2026-10-02 | `…::test_a_contract_and_pieces_together_are_refused`, `…::test_a_piece_ref_that_is_not_one_is_refused` | — (written before `_one_measurer` and `_piece_ref`) | failed on import of `Evidence`; passed after | — |
| 2026-10-02 | `tests/registry/test_measurement_vocabulary.py::test_every_measurement_declares_whether_a_tool_can_produce_it` (now counting pieces) | `assertion_only: true` put back on `paired.yml` | failed; restored, passed | `paired: declares assertion_only and a contract or an inspector piece produces it` |
| 2026-10-02 | `…test_measured_pieces.py::test_evidence_writes_only_the_counts_it_has`, `…::test_evidence_that_says_nothing_is_refused`, `…::test_pieces_or_evidence_on_a_value_nobody_measured_are_refused` | — (written from the final review, before the fix) | failed; passed after | — |

## 2026-10-02 — inspection in the API (14.7.6.4)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-02 | `packages/mendel-api/tests/test_inspect.py::test_a_hang_is_unreadable_and_the_process_is_gone` | `subprocess.run` replaced by a `Popen` + `communicate(timeout=…)` that does not kill | failed; restored, passed | `the runner was left behind` |
| 2026-10-02 | `packages/mendel-api/tests/test_authoring_upload_route.py::test_only_the_head_is_kept_and_nothing_is_spooled_to_disk` | the streaming reader replaced by `await request.form()` | **passed — inert** while it patched only `tempfile`; after it also patched `starlette.formparsers.SpooledTemporaryFile`, failed; restored, passed | `an upload was written to disk` |
| 2026-10-02 | `…test_inspect.py::test_the_child_gets_no_secrets_and_no_preexec`, `…test_authoring_upload_route.py::test_many_form_fields_are_refused_not_held`, `…::test_a_body_cut_before_its_end_is_refused`, `…test_authoring_samples.py::test_a_model_reading_cannot_prefill_upload`, `…::test_a_sample_measures_what_the_person_could_not_share` | — (written from the final review, before each fix) | each failed; passed after | the cut-body test first passed for the wrong reason (the cut fell in a header); moved into the file's data, it failed |
| 2026-10-02 | `packages/mendel-api/tests/test_authoring_samples.py::test_upload_is_offered_only_when_the_person_has_an_input_an_inspector_reads` (issue 227) | the condition put back to `gap.subject in measured` | failed; restored, passed | `'upload' not in …` |

## 2026-10-02 — the diagrams folder (14.7.6.5)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-02 | `packages/mendel-api/tests/test_authoring_protocol.py::test_the_machine_did_not_change` | `read_engine → next_gap` given `event=GOAL_ACCEPTED` | failed; restored, passed | a new `(gathering, goal_accepted)` transition. **The first version compared `st.TRANSITIONS` with `PROTOCOL.transitions()`, the same value, and could not fail**; now a literal snapshot |
| 2026-10-02 | `…::test_a_stage_and_a_node_cannot_share_an_id` | — (written before the check, after Mermaid refused `admit` as its own parent) | failed; passed after | `both a stage and a node` |
| 2026-10-02 | `…::test_a_built_detail_under_a_planned_node_is_refused`, `…::test_a_detail_edge_cannot_move_the_session`, `…::test_a_detail_step_is_in_its_parents_phase`, `…::test_a_detail_cannot_take_the_general_diagrams_name_or_another_details` | — (written before each check) | failed; passed after | — |
| 2026-10-02 | `tests/repo/test_protocol_doc.py::test_check_fails_on_an_orphan`, `…::test_a_hand_written_page_is_never_deleted` | — (written before the folder generator; the second from the final review) | failed; passed after | — |

## 2026-10-02 — uploading a sample, on the gap card (14.7.6.6)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-02 | `frontend/src/build/living/useAuthoringSession.test.tsx` "sends only the first 4 MB of each file" | — (written from the final review, before the slice) | failed: the whole 6 MB was sent; passed after | the card's *the rest never leaves your computer* was false until then |
| 2026-10-02 | `frontend/src/build/living/LivingSurface.test.tsx` "keeps what it measured above the next question, and drops it once that is answered", "holds the question's other answers while a sample is out" | — (written before each fix) | failed: the block lingered past the next question; *I can't share it* stayed live while measuring; passed after | — |
| 2026-10-02 | `frontend/src/build/living/SampleUpload.test.tsx` "takes files dropped on it…", "stops the browser opening a file dragged over it", "keeps a fact whose undetermined reason is empty" | — (written before each fix) | failed; passed after | — |
| 2026-10-02 | `packages/mendel-api/tests/test_authoring_samples.py::test_the_log_says_what_a_sample_measured_not_the_options_label`, `LivingSurface.test.tsx` "says a question a sample answered was measured…" | — (found by screenshot) | failed; passed after | `"Not sure: up...ll measure it" == '150'` |
| 2026-10-03 | `packages/mendel-api/tests/test_authoring_samples.py::test_an_input_answered_by_upload_logs_i_have_it` (issue 232) | — (written from the walk, before the fix) | failed (`None`); passed after | — |

## 2026-10-03 — docs and the walk (14.7.6.7)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-03 | `tests/repo/test_where_it_runs.py` (both tests) | *this server* → *the host*, *head reaches* → *head goes to*, in the section; then the Inspector row deleted | both failed; then, from the final review, **the first passed with the Inspector row gone**, because it matched *this server* in the prose; now it reads each row's *Runs on* cell and fails | `no row says what runs on this server` |
| 2026-10-03 | `packages/comeni-core/tests/test_measured_pieces.py::test_a_premise_an_inspector_measured_names_its_pieces`, `…::test_a_premise_a_profiler_measured_names_its_contract`, `packages/mendel-resolver/tests/test_resolve.py::test_a_tier_3_reason_names_what_measured_its_premise` (issue 233) | `prose()` returns the reason without *by …* | all three failed; restored, passed | — |
| 2026-10-03 | `frontend/src/home/Home.test.tsx` "offers a conversation above the work once the lab has pipelines" (issue 229) | `<Describe />` removed from home | failed; restored, passed | — |
| 2026-10-03 | `registry/inspectors/test_support_pieces.py` (both) | — (written from the final review, before `format=`) | failed; passed after | — |
| 2026-10-04 | `tests/guards/test_egress.py::test_the_characterisation_door_carries_the_excerpt_and_nothing_of_the_file`, `…::test_free_text_lives_only_where_declared` (issue 135) | `note: Text` added to `CharacteriseRequest` | both failed, naming `note`; reverted, passed | — |
| 2026-10-04 | `tests/guards/test_egress.py::test_sample_data_lives_only_where_declared`, `…::test_only_the_characterisation_door_can_reach_a_sample` (issue 135) | `sample: SampleText` added to `AuthoringRequest` (door 1) | both failed, naming `AuthoringRequest` / `goal_extraction`; reverted, passed | — |

## 2026-10-04 — the consultant build, 1a: the core (14.7.8.1)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-04 | `tests/guards/test_purity.py::test_pure_packages_import_nothing_impure` (issue 136, `mendel-authoring` on the closed list) | `import fastapi` added to `mendel_authoring/__init__.py` | failed, naming `fastapi`; reverted, passed | `imports fastapi, which is not on this package's allowlist` |

## 2026-10-04 — the consultant build, 1b: the diagram moves the session (14.7.8.1)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-04 | `packages/mendel-api/tests/test_authoring_binding.py::test_every_acting_node_has_a_handler_and_every_handler_a_node` (issue 136) | `@handles("offer")` removed; then a stub `@handles("say")` added | failed both times, the sets differing by `offer`, then by `say`; restored, passed | — |
| 2026-10-04 | `…::test_nothing_in_the_shell_calls_advance` (issue 136) | `st.advance(Phase.BUILDING, st.Event.NOTHING_LEFT)` added to `pending_step_tier` | failed, naming `services/authoring.py`; restored, passed | — |
| 2026-10-04 | `…::test_only_the_dispatcher_writes_the_phase` (issue 136) | `phase="building"` passed to `settle_step`'s `_swap` | failed, three writers in `services/authoring.py`; restored, passed | — |
| 2026-10-04 | `packages/mendel-api/tests/test_authoring_dispatch.py::test_a_resolver_that_crashes_lands_on_failed_and_raises`, `…::test_retry_returns_to_the_phase_that_failed`, the three *moves nothing* tests (issue 136) | `ctx.raised = failure` removed from `resolve`; the dispatcher's `if ran.at != start` made always true | all five failed; restored, passed | — |

## 2026-10-05 — the consultant build, 1c: stage modules, one transaction per action (14.7.8.1)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-05 | `packages/mendel-api/tests/test_db_transaction.py::test_inside_a_transaction_nothing_is_seen_until_it_commits`, `…::test_an_exception_out_of_the_transaction_rolls_back_every_scope` (issue 136) | `session_scope`'s `if joined is not None:` made `if False:` (scopes stop joining) | both failed; restored, passed | — |
| 2026-10-05 | `…::test_an_exception_caught_inside_rolls_back_only_its_own_scope` (issue 136) | `with joined.begin_nested():` made `if True:` (a plain join, no savepoint) | failed; restored, passed | — |
| 2026-10-05 | `packages/mendel-authoring/tests/test_commands.py::test_every_arrow_a_built_edge_names_is_taken_by_some_command` (issue 136) | `Command.REPLY_IN_WORDS` dropped from `Say.takes` | failed, naming `reply_in_words`; restored, passed | — |
| 2026-10-05 | `packages/mendel-api/tests/test_authoring_binding.py::test_only_the_dispatcher_writes_the_phase` (issue 136), its file set updated for stage ① | run before the update, with `open_session` moved to `stages/describe.py` | failed, naming `stages/describe.py:67`; updated, passed | — |
| 2026-10-05 | `packages/mendel-api/tests/test_authoring_commands.py::test_a_racing_second_answer_leaves_nothing_behind` (issue 136, Review Focus 3 of plan 1c) | the dispatcher's `elif stored is not None:` (the held-node check when a session rests where it started) made `elif False:` | failed, DID NOT RAISE MI0201; restored, passed | — |
| 2026-10-05 | `packages/mendel-api/tests/test_authoring_commands.py::test_spawn_lives_in_one_file_and_no_stage_reaches_it` (issue 136) | `# spawn` appended to `stages/building.py` | failed, naming `building.py`; removed, passed | — |
| 2026-10-05 | `packages/mendel-api/tests/test_authoring_binding.py::test_routes_and_jobs_change_a_session_only_through_the_facade` (issue 136) | written before the move (every `authoring.` call listed); then, after it, `authoring.read(session_id)` added to the `read` route | failed both times, the second naming `routes/authoring.py:352 authoring.read`; removed, passed | — |
| 2026-10-05 | `packages/mendel-api/tests/test_authoring_binding.py::test_every_command_has_one_recorder_and_every_recorder_a_command` (issue 136) | `@records(c.RecordEdit)` commented out in `stages/building.py` | failed, naming `RecordEdit`; restored, passed | — |
| 2026-10-05 | `…::test_every_acting_node_has_a_handler_and_every_handler_a_node` (issue 136), after 1c's new acting nodes | `acts=True` dropped from `ask` in `protocol.py` | failed, naming `ask`; restored, passed | — |
| 2026-10-05 | `…::test_the_old_service_is_gone`, `…::test_nothing_under_src_moves_a_session_by_event` (issue 136) | written before `services/authoring.py` was deleted | failed (the file existed; `move` called at `services/authoring.py:204`); deleted, passed | — |
| 2026-10-05 | `packages/mendel-api/tests/test_authoring_commands.py::test_a_sample_whose_session_moved_on_queues_no_phrasing` (issue 251) | written before the fix: `_moves` queued phrasing after a refused arrow | failed, two phrase jobs queued; fixed, passed | — |
| 2026-10-05 | `packages/mendel-api/tests/test_authoring_facade.py::test_a_failing_ending_never_hides_the_jobs_own_error` (issue 251) | written before the fix: `queued_after` let the ending's error replace the job's | failed, `LookupError` raised in place of the job's `RuntimeError`; fixed, passed | — |
| 2026-10-05 | `…test_authoring_commands.py::test_a_racing_second_answer_leaves_nothing_behind`, re-seamed on `interpret.run` (issue 251) | the dispatcher's `elif stored is not None:` made `elif False:` | failed; restored, passed | — |
| 2026-10-06 | `packages/mendel-api/tests/test_build_plan.py::test_with_no_read_length_the_aligner_asks_for_it` (issue 136) | `router.py`: the unapplied rule's `unknown=unknown` made `unknown=()` | failed, the aligner's need a choice, not a fact; restored, passed | `assert <NeedKind.CHOICE> is <NeedKind.FACT>` |
| 2026-10-07 | `packages/mendel-api/tests/test_stage_four_shell.py::test_stop_where_needed_offers_its_first_card_against_the_quiet_steps` (issue 263) | written before the fix: `walk.step` offered the card before projecting the quiet steps; the wires assertion was then disabled to reach the Continue half | failed both times: no wires, then Continue refused as stale (`star_align` not placed); fixed, passed | `assert (set())`; `Continue was refused: the card was stale` |
| 2026-10-07 | `packages/mendel-api/tests/test_drafts.py::test_a_rename_survives_a_fresh_read` (issue 271) | written before the fix: `save_draft` stored only the graph and echoed the name | failed, the fresh read's name empty; fixed, passed. Its pair `test_a_save_that_names_nothing_keeps_the_name` passed before and after: it guards the fix from erasing a name | `assert '' == 'liver RNA-seq'` |
| 2026-10-07 | `packages/mendel-api/tests/test_drafts.py::test_kept_is_recorded_on_the_draft_not_read_off_a_file` (issue 277) | written before the fix: `list_drafts` decided `kept` by the file's existence | failed, a copied `pipeline.yml` made an unkept draft kept; fixed, passed. Its siblings `…edited_after_it_was_kept_says_so` and `…rename_after_keep_is_not_a_change` failed first on the missing field | `assert (True is False)` |
| 2026-10-07 | `frontend/src/home/Home.test.tsx` › *says a kept pipeline changed since it was kept, beside its name* (issue 277) | written before `Work.tsx` drew it | failed, no such text; drawn, passed | `Unable to find an element with the text: changed since kept` |
| 2026-10-07 | `packages/mendel-api/tests/test_gate_runs.py` (six tests: a broken, a cancelled, a second, a raced, a finished and a lost gate; issue 278) | written before the fix: `execute` caught only `ValueError`, `request` checked nothing, no index, no sweep | five failed on the defect (`OSError` escaped; the cancelled row stayed `running`; the second gate and the raced insert were accepted; `sweep` did not exist), the sixth on the escaping `OSError`; fixed, passed | `assert ('running' == 'failed'`; `DID NOT RAISE ValueError` |
| 2026-10-07 | `packages/mendel-api/tests/test_worker_schedule.py::test_a_gate_job_outlasts_the_longest_gate_and_runs_once`, `…::test_lost_gates_are_swept_every_quarter_hour_and_at_startup`; `test_gate_routes.py::test_a_second_live_gate_is_a_409_naming_the_code` (issue 278) | written before the fix: the gate job was a bare function under arq's 300s default; no sweep; the route let a `ValueError` through | failed; fixed, passed | — |
| 2026-10-07 | `packages/mendel-api/tests/test_migrations.py::test_the_one_live_gate_index_survives_into_the_ddl` (issue 278) | the migration moved out of `versions/` | failed; restored, passed | `the one-live index is not partial, or is not unique, in the DDL` |
| 2026-10-07 | `packages/mendel-api/tests/test_forge_jobs.py::test_a_generated_candidate_is_kept_under_its_revision` (issue 280) | the job's `if outcome.succeeded():` keep made `if False:` | failed, no candidate under the revision; restored, passed | `FileNotFoundError: … revisions/<id>/draft.json` |
| 2026-10-07 | `packages/mendel-forge/tests/test_workspace.py::test_each_revisions_candidate_survives_the_next`, `…::test_a_kept_revision_is_never_overwritten`, `…::test_a_revision_id_cannot_escape_the_workspace` (issue 280) | written before `keep_revision` existed; the escape test then caught `_inside` alone letting `../../escape` through (it stays in the workspace) | failed; the plain-name check added, passed | `DID NOT RAISE ValueError` |
| 2026-10-07 | `packages/mendel-api/tests/test_models_per_purpose.py::test_the_privacy_page_says_where_each_purposes_calls_go` (issue 283, five setups) | `where_purposes` made to keep a purpose's stored choice without trying the default — the divergence the audit described, which the code did not have | failed on the gone-purpose setup; restored, passed. The issue did not reproduce: `Installation.resolved()` already reads a gone connection as unset | `Talking with you: the page and the builder/chat call disagree` |
| 2026-10-07 | `packages/mendel-api/tests/test_identity.py::test_the_name_in_settings_comes_before_git`, `…::test_the_env_names_the_author_when_settings_cannot`; `packages/comeni-core/tests/test_settings_catalogue.py::test_the_author_is_a_text_setting_under_system_pinned_by_its_env` (issue 268) | written before the setting existed: `default_author()` read git only | failed (git's name, then `unknown`; no such setting); fixed, passed. `…a_blank_name_in_settings_still_asks_git` passed throughout: it guards the fallback | — |
| 2026-10-07 | `packages/mendel-api/tests/test_ai_health.py::test_whether_a_model_is_configured_is_answered_from_settings_alone`, `…::test_no_model_configured_is_said_so` (issue 268) | written before `GET /settings/ai` existed | failed, 405 (only `PUT /settings/{key}` matched); added, passed | `assert 405 == 200` |
| 2026-10-07 | `frontend/src/home/Home.test.tsx` › *lays the describe box out with the page, never after it*, and the describe and first-run tests with `/health/ai` never answering (issue 268) | written before the fix: `Describe` and `First` waited on `/health/ai` | seven failed, the box never drawn; fixed, passed | — |
| 2026-10-07 | `packages/wiener-api/tests/test_launcher.py::test_a_run_already_claimed_is_not_launched_again` (issue 273, four phases) | written before the claim: `launch` never read the phase | failed, Nextflow spawned for every phase (first run failed earlier on a missing artifact, a reason it was not about; given one, it reached the spawn); claimed, passed | `AttributeError: 'NoneType' object has no attribute 'pid'` (the stub spawn) |
| 2026-10-07 | `packages/wiener-core/tests/test_fold.py::test_a_state_restored_from_its_stored_facts_is_the_state` (issue 282) | written before `restore` existed | failed (`ImportError`); added, passed over every prefix of both recorded runs | — |
| 2026-10-07 | `packages/wiener-api/tests/test_ingest.py::test_ingest_never_replays_the_run`, `…::test_the_projection_restores_the_folded_state_at_every_event`, `…::test_seq_is_allocated_from_the_run_in_the_order_received`, `…::test_the_ingest_route_does_not_block_the_event_loop` (issue 282) | written before the fix: `append` replayed via `state_of`; no `restored`; no `run.last_seq`; the route was `async def` | all four failed; fixed, passed | `AssertionError: ingest replayed the run's record` |
| 2026-10-07 | `packages/wiener-api/tests/test_seq_race.py::test_two_writers_take_two_seqs` (issue 282; Postgres, opt-in by `WIENER_TEST_DATABASE_URL`) | `repository.run(lock=True)` made to ignore the lock | failed, the second writer hit the primary key; restored, passed | `UniqueViolation … Key (run_id, seq)=(…, 0)` |
| 2026-10-07 | `packages/wiener-api/tests/test_stream.py::test_a_finished_runs_tail_expires_and_a_live_ones_does_not`, `…::test_a_lost_runs_tail_expires_and_comes_back_if_it_speaks` (issue 274, streams) | written before the fix (after the setting existed, so they failed on the defect); then each half reverted alone: `append`'s `ended=` dropped, the heartbeat's `retire` made `pass` | failed each time (`ttl == -1`: never expires); restored, passed. The first draft assumed the capture ends on its last body; it ends one before (`completed` twice), corrected | `assert 0 < -1` |
| 2026-10-07 | `tests/repo/test_compose.py::test_a_service_that_restarts_itself_has_what_it_depends_on_restart_too` (issue 268) | written before the fix: Postgres, Redis, Wiener's Postgres and the API had no restart policy | failed, naming eight stranded pairs (the workers on Postgres and Redis, web on the API); fixed, passed | `these restart by themselves and depend on a service that does not: [('ai-worker', 'postgres'), …]` |
| 2026-10-08 | `packages/mendel-api/tests/test_postgres_required.py::test_an_unreachable_database_fails_where_it_is_required` (issue 279) | written before `mendel_postgres` existed (`ModuleNotFoundError`); then the `COMENI_REQUIRE_DB` branch of `reachable` made `if False:` | failed (`DID NOT RAISE RuntimeError`); restored, passed | `Failed: DID NOT RAISE RuntimeError` |
| 2026-10-08 | `packages/mendel-api/tests/test_migrations.py::test_the_models_match_the_migrated_database`, `packages/wiener-api/tests/test_wiener_migrations.py::test_the_models_match_the_migrated_database` (issue 279) | written before the fix, against the drift as it stood | both failed, naming exactly the three differences (`removed index 'ix_forge_event_revision_id'`, `'ix_forge_message_revision_id'`; `NOT NULL on column 'run_task.labels'`); fixed, passed. A test database set behind head failed with "not at head … `make test-db`" rather than a phantom drift | `the models and the migrations disagree: … Detected removed index 'ix_forge_event_revision_id'` |
| 2026-10-08 | `packages/mendel-api/tests/test_migrations.py::test_each_check_names_exactly_its_enum` (issue 274) | written before the models had any CHECK (failed: none declared); then, at head, `GateState` given a `SIDEWAYS` member with no migration | failed both times; the second named `ck_gate_run_state` with the extra value; restored, passed | `{'ck_gate_run_state': {…, 'sideways'}} != {'ck_gate_run_state': {…}}` |
| 2026-10-08 | `packages/mendel-api/tests/test_gate_runs.py::test_the_database_refuses_a_state_outside_gate_state` (issue 274) | written before the migration; then `ck_gate_run_state` dropped by hand from the test database | failed both times (`DID NOT RAISE IntegrityError`); the test database rebuilt, passed. Its first failing run left a `sideways` row behind, which the migration then refused: a truncation cleared it | `Failed: DID NOT RAISE IntegrityError` |
| 2026-10-08 | `packages/wiener-api/tests/test_constraints.py::test_the_database_refuses_a_phase_outside_run_phase`, `packages/wiener-api/tests/test_wiener_migrations.py::test_each_check_names_exactly_its_enum` (issue 274) | written before the models had any CHECK; then `create_constraint=False` in Wiener's `_one_of` | failed both times (`DID NOT RAISE IntegrityError` on SQLite; `models declare no check constraint`), and `alembic check` reported the database's checks as unexplained; restored, passed | `Failed: DID NOT RAISE IntegrityError` |
| 2026-10-08 | `packages/wiener-api/tests/test_constraints.py::test_an_event_for_a_run_that_does_not_exist_is_refused`, `…::test_an_event_in_another_lab_than_its_run_is_refused` (issue 274; SQLite with `PRAGMA foreign_keys=ON`) | written before the keys (both failed, `DID NOT RAISE`); then `fk_run_event_run` narrowed to `run_id` alone; then the `PRAGMA` listener removed | the narrowed key failed the other-lab guard only, as it should; without the `PRAGMA` both failed; restored, passed. `…::test_an_intent_with_no_resulting_run_is_accepted` holds `MATCH SIMPLE` | `Failed: DID NOT RAISE IntegrityError` |
| 2026-10-08 | `packages/mendel-api/tests/test_gate_runs.py::test_a_gate_for_a_draft_that_does_not_exist_is_refused` (issue 274) | written before the key (failed, `DID NOT RAISE`); then the `ForeignKey` removed from `GateRun.draft_id` and `gate_run_draft_id_fkey` dropped from the test database | failed; restored and the test database rebuilt, passed. The throwaway had gate rows whose drafts earlier fixtures had truncated, which the migration refused until cleared: the defect the key closes | `Failed: DID NOT RAISE IntegrityError` |
| 2026-10-08 | `packages/wiener-api/tests/test_runs_routes.py::test_an_unknown_phase_or_status_is_a_422_naming_the_vocabulary` (issue 274, final review) | written against the branch as it stood: the board's `phase` and the tasks' `status` were `str`, and the `Enum` columns refuse an unknown value in a WHERE | failed (`KeyError: 'done'` → a 500); the filters typed `RunPhase` / `TaskStatus`, passed | `KeyError: 'done'` |
| 2026-10-08 | `packages/mendel-api/tests/test_migrations.py::test_each_check_names_exactly_its_enum` (issue 274, final review: the set made `ck_ai_invocation_agent_purpose` one union) | `Purpose` given `REPAIR = "repair"` (the forge already has it) with no migration | with sets: passed — the blind spot; with ordered lists: failed, naming `ck_ai_invocation_agent_purpose`; removed, passed | `{'ck_ai_invocation_agent_purpose': [...]} != {...}` |
| 2026-10-08 | `tests/repo/test_unambiguous_registry_globs.py::test_no_test_takes_the_first_of_several_registry_files` (issue 296) | written before the fix, against the suite as it stood | failed, naming the four `next(…rglob("align/contract.yml"))` sites (STAR's and HISAT2's both match; CI's runner listed HISAT2 first, so three tests replaced nothing and failed); each site now names the tool's path, and the one that wants any contract says `# any one will do`; passed | `… rglob('align/contract.yml') matches 2 registry files` |
| 2026-10-08 | `packages/*/tests/test_*migrations.py` `at_head` fixture, now ahead of `test_each_check_names_exactly_its_enum` (issue 297) | the throwaway Wiener database downgraded two revisions | before: a raw dict diff; after: "not at head … `make test-db`" from both tests; restored, passed | `the test database is not at head, so a difference would be a phantom: \`make test-db\`` |
| 2026-10-08 | `packages/wiener-api/tests/test_constraints.py::test_a_child_in_another_lab_than_its_parent_is_refused` over all five keys (issue 297) | the `PRAGMA foreign_keys=ON` listener removed | all five cases failed (`DID NOT RAISE`), so each is refused by its key and nothing else; restored, passed | `Failed: DID NOT RAISE IntegrityError` |
| 2026-10-08 | manual: `b9e5d1a7c320` and `f8b4d2c6a913` refuse orphans with a sentence (issue 297) | each throwaway database downgraded one revision, an orphan row inserted, upgraded | each stopped with the count and the query (`1 runs point at an artifact their lab does not have …`, `1 gates point at a draft that does not exist …`); orphan deleted, upgraded, at head | `RuntimeError: 1 gates point at a draft that does not exist, so the key cannot be added …` |

## 2026-10-11 — Part F decision authority, corrections and evidence

Recorded RED-to-GREEN executions from the task ledger. Missing-module failures prove
new boundary availability; semantic refusal and assertion failures prove their named defect.
Task suites and the final repository check verify the completed implementations.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-11 | `packages/mendel-authoring/tests/test_decisions.py::test_selected_decisions_round_trip_named_inputs_and_all_constraints` | Part F baseline before implementation / fixing checkpoint `44d399ad`; `uv run pytest packages/mendel-authoring/tests/test_decisions.py -q` | RED observed in `part-f-decisions-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_authoring.decisions' |
| 2026-10-11 | `packages/mendel-authoring/tests/test_decisions.py::test_unknown_and_withdrawn_values_are_not_in_the_goal` | Part F baseline before implementation / fixing checkpoint `44d399ad`; `uv run pytest packages/mendel-authoring/tests/test_decisions.py -q` | RED observed in `part-f-decisions-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_authoring.decisions' |
| 2026-10-11 | `packages/mendel-authoring/tests/test_decisions.py::test_a_selection_preserves_the_evidence_origin` | Part F baseline before implementation / fixing checkpoint `44d399ad`; `uv run pytest packages/mendel-authoring/tests/test_decisions.py -q` | RED observed in `part-f-decisions-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_authoring.decisions' |
| 2026-10-11 | `packages/mendel-authoring/tests/test_decisions.py::test_selecting_an_inspection_keeps_its_pieces_and_counts` | Part F baseline before implementation / fixing checkpoint `44d399ad`; `uv run pytest packages/mendel-authoring/tests/test_decisions.py -q` | RED observed in `part-f-decisions-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_authoring.decisions' |
| 2026-10-11 | `packages/mendel-authoring/tests/test_decisions.py::test_unknown_cannot_hide_a_value_and_live_attribution_cannot_be_legacy_unknown` | Part F baseline before implementation / fixing checkpoint `44d399ad`; `uv run pytest packages/mendel-authoring/tests/test_decisions.py -q` | RED observed in `part-f-decisions-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_authoring.decisions' |
| 2026-10-11 | `packages/mendel-authoring/tests/test_decisions.py::test_composition_refuses_a_measurement_outside_its_declaration` | Part F baseline before implementation / fixing checkpoint `44d399ad`; `uv run pytest packages/mendel-authoring/tests/test_decisions.py -q` | RED observed in `part-f-decisions-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_authoring.decisions' |
| 2026-10-11 | `packages/mendel-api/tests/test_decision_constraints.py::test_current_decisions_have_separate_typed_relations` | Part F baseline before implementation / fixing checkpoint `fb36ab2e`; `uv run pytest packages/mendel-api/tests/test_decision_constraints.py -q` | RED observed in `part-f-storage-red.log`, then task suite GREEN | AssertionError: assert 'pipeline_input' in {'ai_invocation', 'alembic_version', 'forge_adaptation', 'forge_catalogue_item', 'forge_event', ' |
| 2026-10-11 | `packages/mendel-api/tests/test_decision_constraints.py::test_initial_pointer_can_be_inserted_before_its_revision` | Part F baseline before implementation / fixing checkpoint `fb36ab2e`; `uv run pytest packages/mendel-api/tests/test_decision_constraints.py -q` | RED observed in `part-f-storage-red.log`, then task suite GREEN | AssertionError: assert 'pipeline_input' in {'ai_invocation', 'alembic_version', 'forge_adaptation', 'forge_catalogue_item', 'forge_event', ' |
| 2026-10-11 | `packages/mendel-api/tests/test_decision_constraints.py::test_a_dangling_current_pointer_is_refused_at_commit` | Part F baseline before implementation / fixing checkpoint `fb36ab2e`; `uv run pytest packages/mendel-api/tests/test_decision_constraints.py -q` | RED observed in `part-f-storage-red.log`, then task suite GREEN | AssertionError: assert 'pipeline_input' in {'ai_invocation', 'alembic_version', 'forge_adaptation', 'forge_catalogue_item', 'forge_event', ' |
| 2026-10-11 | `packages/mendel-api/tests/test_decision_constraints.py::test_a_current_pointer_cannot_name_another_drafts_revision` | Part F baseline before implementation / fixing checkpoint `fb36ab2e`; `uv run pytest packages/mendel-api/tests/test_decision_constraints.py -q` | RED observed in `part-f-storage-red.log`, then task suite GREEN | AssertionError: assert 'pipeline_input' in {'ai_invocation', 'alembic_version', 'forge_adaptation', 'forge_catalogue_item', 'forge_event', ' |
| 2026-10-11 | `packages/mendel-api/tests/test_decision_constraints.py::test_duplicate_subjects_are_refused_even_with_distinct_revision_ids` | Part F baseline before implementation / fixing checkpoint `fb36ab2e`; `uv run pytest packages/mendel-api/tests/test_decision_constraints.py -q` | RED observed in `part-f-storage-red.log`, then task suite GREEN | AssertionError: assert 'pipeline_input' in {'ai_invocation', 'alembic_version', 'forge_adaptation', 'forge_catalogue_item', 'forge_event', ' |
| 2026-10-11 | `packages/mendel-api/tests/test_decision_constraints.py::test_selecting_ungranted_evidence_is_refused` | Part F baseline before implementation / fixing checkpoint `fb36ab2e`; `uv run pytest packages/mendel-api/tests/test_decision_constraints.py -q` | RED observed in `part-f-storage-red.log`, then task suite GREEN | AssertionError: assert 'pipeline_input' in {'ai_invocation', 'alembic_version', 'forge_adaptation', 'forge_catalogue_item', 'forge_event', ' |
| 2026-10-11 | `packages/mendel-api/tests/test_models.py::test_the_registry_is_not_in_the_database` | Part F baseline before implementation / fixing checkpoint `5c57a1b7`; `uv run pytest packages/mendel-api/tests/test_models.py -q` | RED observed in `part-f-fixtures-red.log`, then task suite GREEN | psycopg.errors.FeatureNotSupported: cannot truncate a table referenced in a foreign key constraint |
| 2026-10-11 | `packages/mendel-api/tests/test_decisions_service.py::test_corrected_fact_is_the_current_goal_and_has_both_values_in_history` | Part F baseline before implementation / fixing checkpoint `ec3cbfbc`; `uv run pytest packages/mendel-api/tests/test_decisions_service.py -q` | RED observed in `part-f-service-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.services.decisions' |
| 2026-10-11 | `packages/mendel-api/tests/test_decisions_service.py::test_unused_measurement_is_visible_without_replacing_a_told_fact` | Part F baseline before implementation / fixing checkpoint `ec3cbfbc`; `uv run pytest packages/mendel-api/tests/test_decisions_service.py -q` | RED observed in `part-f-service-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.services.decisions' |
| 2026-10-11 | `packages/mendel-api/tests/test_decisions_service.py::test_retraction_removes_current_value_without_erasing_history` | Part F baseline before implementation / fixing checkpoint `ec3cbfbc`; `uv run pytest packages/mendel-api/tests/test_decisions_service.py -q` | RED observed in `part-f-service-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.services.decisions' |
| 2026-10-11 | `packages/mendel-api/tests/test_decisions_service.py::test_bad_correction_and_transaction_failure_leave_goal_and_history_unchanged` | Part F baseline before implementation / fixing checkpoint `ec3cbfbc`; `uv run pytest packages/mendel-api/tests/test_decisions_service.py -q` | RED observed in `part-f-service-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.services.decisions' |
| 2026-10-11 | `packages/mendel-api/tests/test_decisions_service.py::test_one_action_changes_the_decision_revision_once_and_stale_answer_is_refused` | Part F baseline before implementation / fixing checkpoint `ec3cbfbc`; `uv run pytest packages/mendel-api/tests/test_decisions_service.py -q` | RED observed in `part-f-service-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.services.decisions' |
| 2026-10-11 | `packages/mendel-api/tests/test_decisions_service.py::test_a_draft_cannot_select_another_drafts_ungranted_evidence` | Part F baseline before implementation / fixing checkpoint `ec3cbfbc`; `uv run pytest packages/mendel-api/tests/test_decisions_service.py -q` | RED observed in `part-f-service-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.services.decisions' |
| 2026-10-11 | `packages/mendel-api/tests/test_decisions_service.py::test_unknown_can_be_explicitly_replaced_by_sample_evidence` | Part F baseline before implementation / fixing checkpoint `ec3cbfbc`; `uv run pytest packages/mendel-api/tests/test_decisions_service.py -q` | RED observed in `part-f-service-guards-red.log`, then task suite GREEN | AttributeError: module 'mendel_api.services.decisions' has no attribute 'assess_observation'. Did you mean: 'select_observation'? |
| 2026-10-11 | `packages/mendel-api/tests/test_decisions_service.py::test_releasing_choices_and_withdrawing_input_changes_composed_goal` | Part F baseline before implementation / fixing checkpoint `ec3cbfbc`; `uv run pytest packages/mendel-api/tests/test_decisions_service.py -q` | RED observed in `part-f-service-guards-red.log`, then task suite GREEN | AttributeError: module 'mendel_api.services.decisions' has no attribute 'assess_observation'. Did you mean: 'select_observation'? |
| 2026-10-11 | `packages/mendel-api/tests/test_decisions_service.py::test_releasing_choices_and_withdrawing_input_changes_composed_goal` | Part F baseline before implementation / fixing checkpoint `ec3cbfbc`; `uv run pytest packages/mendel-api/tests/test_decisions_service.py -q` | RED observed in `part-f-release-red.log`, then task suite GREEN | AttributeError: module 'mendel_api.services.decisions' has no attribute 'withdraw_input' |
| 2026-10-11 | `packages/mendel-api/tests/test_decisions_service.py::test_reordering_selected_inputs_updates_goal_and_decision_revision` | Part F baseline before implementation / fixing checkpoint `ec3cbfbc`; `uv run pytest packages/mendel-api/tests/test_decisions_service.py -q` | RED observed in `part-f-order-red.log`, then task suite GREEN | assert Goal(have=[Go...surements=[])) == Goal(have=[Go...surements=[])) |
| 2026-10-11 | `packages/mendel-api/tests/test_draft_mutations.py::test_an_ordinary_save_bumps_once_and_cannot_replace_a_newer_graph` | Part F baseline before implementation / fixing checkpoint `46554fa3`; `uv run pytest packages/mendel-api/tests/test_draft_mutations.py -q` | RED observed in `part-f-mutations-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.services.draft_mutations' |
| 2026-10-11 | `packages/mendel-api/tests/test_draft_mutations.py::test_two_internal_writes_in_an_action_stamp_the_revision_once` | Part F baseline before implementation / fixing checkpoint `46554fa3`; `uv run pytest packages/mendel-api/tests/test_draft_mutations.py -q` | RED observed in `part-f-mutations-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.services.draft_mutations' |
| 2026-10-11 | `packages/mendel-api/tests/test_draft_mutations.py::test_unchanged_graph_is_a_noop_and_rename_does_not_replace_it` | Part F baseline before implementation / fixing checkpoint `46554fa3`; `uv run pytest packages/mendel-api/tests/test_draft_mutations.py -q` | RED observed in `part-f-mutations-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.services.draft_mutations' |
| 2026-10-11 | `packages/mendel-api/tests/test_draft_mutations.py::test_unfinished_authored_work_refuses_external_graph_replacement` | Part F baseline before implementation / fixing checkpoint `46554fa3`; `uv run pytest packages/mendel-api/tests/test_draft_mutations.py -q` | RED observed in `part-f-mutations-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.services.draft_mutations' |
| 2026-10-11 | `packages/mendel-api/tests/test_draft_mutations.py::test_only_semantic_edits_after_completion_make_the_draft_manual` | Part F baseline before implementation / fixing checkpoint `46554fa3`; `uv run pytest packages/mendel-api/tests/test_draft_mutations.py -q` | RED observed in `part-f-mutations-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.services.draft_mutations' |
| 2026-10-11 | `packages/mendel-api/tests/test_draft_mutations.py::test_unfinished_authored_work_refuses_external_graph_replacement` | Part F baseline before implementation / fixing checkpoint `46554fa3`; `uv run pytest packages/mendel-api/tests/test_draft_mutations.py -q` | RED observed in `part-f-save-red.log`, then task suite GREEN | psycopg.errors.NotNullViolation: null value in column "who" of relation "pipeline_authoring_session" violates not-null constraint |
| 2026-10-11 | `packages/mendel-api/tests/test_draft_mutations.py::test_http_save_requires_a_revision_and_returns_conflict_for_a_stale_tab` | Part F baseline before implementation / fixing checkpoint `46554fa3`; `uv run pytest packages/mendel-api/tests/test_draft_mutations.py -q` | RED observed in `part-f-save-red.log`, then task suite GREEN | psycopg.errors.NotNullViolation: null value in column "who" of relation "pipeline_authoring_session" violates not-null constraint |
| 2026-10-11 | `packages/mendel-api/tests/test_proposal_envelopes.py::test_arrow_data_is_closed_and_checked_against_the_arrow` | Part F baseline before implementation / fixing checkpoint `f8c6d3b6`; `uv run pytest packages/mendel-api/tests/test_proposal_envelopes.py -q` | RED observed in `part-f-envelopes-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_authoring.payloads' |
| 2026-10-11 | `packages/mendel-api/tests/test_proposal_envelopes.py::test_an_entire_envelope_rejects_extra_keys_and_a_wrong_variant` | Part F baseline before implementation / fixing checkpoint `f8c6d3b6`; `uv run pytest packages/mendel-api/tests/test_proposal_envelopes.py -q` | RED observed in `part-f-envelopes-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_authoring.payloads' |
| 2026-10-11 | `packages/mendel-api/tests/test_proposal_envelopes.py::test_envelope_options_and_question_subject_cannot_disagree` | Part F baseline before implementation / fixing checkpoint `f8c6d3b6`; `uv run pytest packages/mendel-api/tests/test_proposal_envelopes.py -q` | RED observed in `part-f-envelopes-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_authoring.payloads' |
| 2026-10-11 | `packages/mendel-api/tests/test_decisions_service.py::test_gathering_records_selected_inputs_and_uses_a_corrected_row_value` | Part F baseline before implementation / fixing checkpoint `4854205f`; `uv run pytest packages/mendel-api/tests/test_decisions_service.py -q` | RED observed in `part-f-cutover-red.log`, then task suite GREEN | assert False |
| 2026-10-11 | `packages/mendel-api/tests/test_decisions_service.py::test_model_extraction_stays_separate_from_accepted_goal_and_fact_rows` | Part F baseline before implementation / fixing checkpoint `4854205f`; `uv run pytest packages/mendel-api/tests/test_decisions_service.py -q` | RED observed in `part-f-cutover-red.log`, then task suite GREEN | assert False |
| 2026-10-11 | `packages/mendel-authoring/tests/test_reviews.py::test_same_id_does_not_reuse_a_review_of_changed_meaning` | Part F baseline before implementation / fixing checkpoint `52095328`; `uv run pytest packages/mendel-authoring/tests/test_reviews.py -q` | RED observed in `part-f-reviews-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_authoring.reviews' |
| 2026-10-11 | `packages/mendel-authoring/tests/test_reviews.py::test_removing_an_old_producer_invalidates_a_surviving_consumer` | Part F baseline before implementation / fixing checkpoint `52095328`; `uv run pytest packages/mendel-authoring/tests/test_reviews.py -q` | RED observed in `part-f-reviews-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_authoring.reviews' |
| 2026-10-11 | `packages/mendel-authoring/tests/test_reviews.py::test_layout_and_irrelevant_goal_facts_preserve_reviews` | Part F baseline before implementation / fixing checkpoint `52095328`; `uv run pytest packages/mendel-authoring/tests/test_reviews.py -q` | RED observed in `part-f-reviews-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_authoring.reviews' |
| 2026-10-11 | `packages/mendel-authoring/tests/test_reviews.py::test_disconnected_review_is_preserved_when_another_branch_changes` | Part F baseline before implementation / fixing checkpoint `52095328`; `uv run pytest packages/mendel-authoring/tests/test_reviews.py -q` | RED observed in `part-f-reviews-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_authoring.reviews' |
| 2026-10-11 | `packages/mendel-authoring/tests/test_reviews.py::test_receipt_describes_changed_evidence_when_the_tool_list_is_unchanged` | Part F baseline before implementation / fixing checkpoint `52095328`; `uv run pytest packages/mendel-authoring/tests/test_reviews.py -q` | RED observed in `part-f-review-diff-red.log`, then task suite GREEN | assert not True |
| 2026-10-11 | `packages/mendel-authoring/tests/test_stage_four.py::test_corrections_from_each_resting_phase_resolve_and_cascade_before_the_walk` | Part F baseline before implementation / fixing checkpoint `3ec7444d`; `uv run pytest packages/mendel-authoring/tests/test_stage_four.py -q` | RED observed in `part-f-correction-protocol-red.log`, then task suite GREEN | mendel_authoring.interpret.Refused: MI0216: from 'reply', nothing leads on by 'correct_fact' |
| 2026-10-11 | `packages/mendel-authoring/tests/test_stage_four.py::test_an_unbuildable_correction_can_stop_and_then_be_corrected_again` | Part F baseline before implementation / fixing checkpoint `3ec7444d`; `uv run pytest packages/mendel-authoring/tests/test_stage_four.py -q` | RED observed in `part-f-correction-protocol-red.log`, then task suite GREEN | mendel_authoring.interpret.Refused: MI0216: from 'reply', nothing leads on by 'correct_fact' |
| 2026-10-11 | `packages/mendel-authoring/tests/test_stage_four.py::test_each_disagreement_returns_through_a_declared_correction_path` | Part F baseline before implementation / fixing checkpoint `3ec7444d`; `uv run pytest packages/mendel-authoring/tests/test_stage_four.py -q` | RED observed in `part-f-correction-protocol-red.log`, then task suite GREEN | mendel_authoring.interpret.Refused: MI0216: from 'reply', nothing leads on by 'correct_fact' |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_corrections.py::test_correction_changes_current_value_and_reoffers_affected_reviews` | Part F baseline before implementation / fixing checkpoint `05de5891`; `uv run pytest packages/mendel-api/tests/test_fact_corrections.py -q` | RED observed in `part-f-correction-red.log`, then task suite GREEN | KeyError: <class 'mendel_authoring.commands.CorrectFact'> |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_corrections.py::test_withdrawing_essential_input_keeps_truth_and_stales_projection_until_restored` | Part F baseline before implementation / fixing checkpoint `05de5891`; `uv run pytest packages/mendel-api/tests/test_fact_corrections.py -q` | RED observed in `part-f-correction-red.log`, then task suite GREEN | KeyError: <class 'mendel_authoring.commands.CorrectFact'> |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_corrections.py::test_unknown_retracts_active_measurement_and_requires_review` | Part F baseline before implementation / fixing checkpoint `05de5891`; `uv run pytest packages/mendel-api/tests/test_fact_corrections.py -q` | RED observed in `part-f-correction-red.log`, then task suite GREEN | KeyError: <class 'mendel_authoring.commands.CorrectFact'> |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_corrections.py::test_unexpected_resolver_failure_rolls_back_selection_and_workflow` | Part F baseline before implementation / fixing checkpoint `05de5891`; `uv run pytest packages/mendel-api/tests/test_fact_corrections.py -q` | RED observed in `part-f-correction-red.log`, then task suite GREEN | KeyError: <class 'mendel_authoring.commands.CorrectFact'> |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_corrections.py::test_a_stale_correction_does_not_append_history` | Part F baseline before implementation / fixing checkpoint `05de5891`; `uv run pytest packages/mendel-api/tests/test_fact_corrections.py -q` | RED observed in `part-f-correction-red.log`, then task suite GREEN | KeyError: <class 'mendel_authoring.commands.CorrectFact'> |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_corrections.py::test_before_confirmation_a_correction_updates_the_goal_card` | Part F baseline before implementation / fixing checkpoint `05de5891`; `uv run pytest packages/mendel-api/tests/test_fact_corrections.py -q` | RED observed in `part-f-correction-red.log`, then task suite GREEN | KeyError: <class 'mendel_authoring.commands.CorrectFact'> |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_corrections.py::test_http_correction_requires_versions_and_returns_current_authority` | Part F baseline before implementation / fixing checkpoint `05de5891`; `uv run pytest packages/mendel-api/tests/test_fact_corrections.py -q` | RED observed in `part-f-correction-route-red.log`, then task suite GREEN | AssertionError: assert 404 == 422 |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_disagreements.py::test_the_chat_asks_and_reload_keeps_the_unselected_measurement` | Part F baseline before implementation / fixing checkpoint `d20b42bd`; `uv run pytest packages/mendel-api/tests/test_fact_disagreements.py -q` | RED observed in `part-f-disagreements-red.log`, then task suite GREEN | AssertionError: assert <ProposalKind.GAP: 'gap'> == 'disagreement' |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_disagreements.py::test_an_explicit_choice_preserves_origin_and_history` | Part F baseline before implementation / fixing checkpoint `d20b42bd`; `uv run pytest packages/mendel-api/tests/test_fact_disagreements.py -q` | RED observed in `part-f-disagreements-red.log`, then task suite GREEN | AssertionError: assert <ProposalKind.GAP: 'gap'> == 'disagreement' |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_disagreements.py::test_invalid_correction_keeps_the_question_and_never_records_an_answer` | Part F baseline before implementation / fixing checkpoint `d20b42bd`; `uv run pytest packages/mendel-api/tests/test_fact_disagreements.py -q` | RED observed in `part-f-disagreements-red.log`, then task suite GREEN | AssertionError: assert <ProposalKind.GAP: 'gap'> == 'disagreement' |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_disagreements.py::test_late_inspection_is_retained_once_and_never_auto_selects_new_unknown_values` | Part F baseline before implementation / fixing checkpoint `d20b42bd`; `uv run pytest packages/mendel-api/tests/test_fact_disagreements.py -q` | RED observed in `part-f-evidence-late-red.log`, then task suite GREEN | AssertionError: assert {'usage': {'i...hering'>, ...} == {'usage': {'i...hering'>, ...} |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_disagreements.py::test_a_late_model_answer_retains_evidence_once_without_selecting_unknown_facts` | Part F baseline before implementation / fixing checkpoint `d20b42bd`; `uv run pytest packages/mendel-api/tests/test_fact_disagreements.py -q` | RED observed in `part-f-evidence-late-red.log`, then task suite GREEN | AssertionError: assert {'usage': {'i...hering'>, ...} == {'usage': {'i...hering'>, ...} |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_disagreements.py::test_a_correction_while_an_async_sample_is_pending_says_to_retry` | Part F baseline before implementation / fixing checkpoint `d20b42bd`; `uv run pytest packages/mendel-api/tests/test_fact_disagreements.py -q` | RED observed in `part-f-evidence-busy-red.log`, then task suite GREEN | Failed: DID NOT RAISE ValueError |
| 2026-10-11 | `packages/mendel-api/tests/test_correction_forks.py::test_correcting_manual_work_returns_a_linked_new_authored_walk_and_preserves_original` | Part F baseline before implementation / fixing checkpoint `f9c66852`; `uv run pytest packages/mendel-api/tests/test_correction_forks.py -q` | RED observed in `part-f-forks-red.log`, then task suite GREEN | ValueError: MI0217: correct this manually edited pipeline in a new draft |
| 2026-10-11 | `packages/mendel-api/tests/test_correction_forks.py::test_a_double_fork_delivery_returns_the_same_child_without_more_rows` | Part F baseline before implementation / fixing checkpoint `f9c66852`; `uv run pytest packages/mendel-api/tests/test_correction_forks.py -q` | RED observed in `part-f-forks-red.log`, then task suite GREEN | ValueError: MI0217: correct this manually edited pipeline in a new draft |
| 2026-10-11 | `packages/mendel-api/tests/test_correction_forks.py::test_fork_inherits_evidence_access_and_original_attribution_without_copying_observations` | Part F baseline before implementation / fixing checkpoint `f9c66852`; `uv run pytest packages/mendel-api/tests/test_correction_forks.py -q` | RED observed in `part-f-forks-red.log`, then task suite GREEN | ValueError: MI0217: correct this manually edited pipeline in a new draft |
| 2026-10-11 | `packages/mendel-api/tests/test_correction_forks.py::test_unexpected_failure_creates_neither_draft_nor_evidence` | Part F baseline before implementation / fixing checkpoint `f9c66852`; `uv run pytest packages/mendel-api/tests/test_correction_forks.py -q` | RED observed in `part-f-forks-red.log`, then task suite GREEN | ValueError: MI0217: correct this manually edited pipeline in a new draft |
| 2026-10-11 | `packages/mendel-api/tests/test_correction_forks.py::test_an_honest_unbuildable_fork_keeps_truth_and_leaves_original_unchanged` | Part F baseline before implementation / fixing checkpoint `f9c66852`; `uv run pytest packages/mendel-api/tests/test_correction_forks.py -q` | RED observed in `part-f-forks-red.log`, then task suite GREEN | ValueError: MI0217: correct this manually edited pipeline in a new draft |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_views.py::test_authoring_get_restores_disagreement_and_current_context` | Part F baseline before implementation / fixing checkpoint `3d571d44`; `uv run pytest packages/mendel-api/tests/test_fact_views.py -q` | RED observed in `part-f-views-red.log`, then task suite GREEN | assert 404 == 200 |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_views.py::test_history_scopes_to_session_and_distinguishes_unselected_observations` | Part F baseline before implementation / fixing checkpoint `3d571d44`; `uv run pytest packages/mendel-api/tests/test_fact_views.py -q` | RED observed in `part-f-views-red.log`, then task suite GREEN | assert 404 == 200 |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_views.py::test_a_person_named_resolver_keeps_person_attribution` | Part F baseline before implementation / fixing checkpoint `3d571d44`; `uv run pytest packages/mendel-api/tests/test_fact_views.py -q` | RED observed in `part-f-views-red.log`, then task suite GREEN | assert 404 == 200 |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_views.py::test_vocabulary_exposes_declarations_for_correction_editors` | Part F baseline before implementation / fixing checkpoint `3d571d44`; `uv run pytest packages/mendel-api/tests/test_fact_views.py -q` | RED observed in `part-f-views-red.log`, then task suite GREEN | assert 404 == 200 |
| 2026-10-11 | `packages/mendel-authoring/tests/test_projection.py::test_a_person_named_engine_is_still_credited_for_reviewing_a_pin` | Part F baseline before implementation / fixing checkpoint `3d571d44`; `uv run pytest packages/mendel-authoring/tests/test_projection.py -q` | RED observed in `part-f-role-red.log`, then task suite GREEN | AssertionError: assert '' == 'engine' |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_views.py::test_authoring_get_restores_disagreement_and_current_context` | Part F baseline before implementation / fixing checkpoint `3d571d44`; `uv run pytest packages/mendel-api/tests/test_fact_views.py -q` | RED observed in `part-f-views-true-red.log`, then task suite GREEN | assert 422 == 200 |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_views.py::test_history_scopes_to_session_and_distinguishes_unselected_observations` | Part F baseline before implementation / fixing checkpoint `3d571d44`; `uv run pytest packages/mendel-api/tests/test_fact_views.py -q` | RED observed in `part-f-views-true-red.log`, then task suite GREEN | assert 422 == 200 |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_views.py::test_a_person_named_resolver_keeps_person_attribution` | Part F baseline before implementation / fixing checkpoint `3d571d44`; `uv run pytest packages/mendel-api/tests/test_fact_views.py -q` | RED observed in `part-f-views-true-red.log`, then task suite GREEN | assert 422 == 200 |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_views.py::test_vocabulary_exposes_declarations_for_correction_editors` | Part F baseline before implementation / fixing checkpoint `3d571d44`; `uv run pytest packages/mendel-api/tests/test_fact_views.py -q` | RED observed in `part-f-views-true-red.log`, then task suite GREEN | assert 422 == 200 |
| 2026-10-11 | `packages/mendel-api/tests/test_decision_migration.py::test_confirmed_goal_is_active_and_conflicting_old_facts_are_only_observations` | Part F baseline before implementation / fixing checkpoint `5a149f70`; `uv run pytest packages/mendel-api/tests/test_decision_migration.py -q` | RED observed in `part-f-migration-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.migration_data' |
| 2026-10-11 | `packages/mendel-api/tests/test_decision_migration.py::test_ambiguous_goal_preserves_manual_work_and_retires_only_the_session` | Part F baseline before implementation / fixing checkpoint `5a149f70`; `uv run pytest packages/mendel-api/tests/test_decision_migration.py -q` | RED observed in `part-f-migration-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.migration_data' |
| 2026-10-11 | `packages/mendel-api/tests/test_decision_migration.py::test_gathering_facts_are_selected_but_model_suggestions_are_not` | Part F baseline before implementation / fixing checkpoint `5a149f70`; `uv run pytest packages/mendel-api/tests/test_decision_migration.py -q` | RED observed in `part-f-migration-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.migration_data' |
| 2026-10-11 | `packages/mendel-api/tests/test_decision_migration.py::test_an_obsolete_continuation_is_archived_instead_of_inventing_a_new_node` | Part F baseline before implementation / fixing checkpoint `5a149f70`; `uv run pytest packages/mendel-api/tests/test_decision_migration.py -q` | RED observed in `part-f-migration-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.migration_data' |
| 2026-10-11 | `packages/mendel-api/tests/test_decision_migration.py::test_named_channels_and_measured_evidence_keep_their_original_meaning` | Part F baseline before implementation / fixing checkpoint `5a149f70`; `uv run pytest packages/mendel-api/tests/test_decision_migration.py -q` | RED observed in `part-f-migration-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.migration_data' |
| 2026-10-11 | `packages/mendel-api/tests/test_decision_migration.py::test_current_row_sessions_are_not_reinterpreted_as_legacy` | Part F baseline before implementation / fixing checkpoint `5a149f70`; `uv run pytest packages/mendel-api/tests/test_decision_migration.py -q` | RED observed in `part-f-migration-red.log`, then task suite GREEN | ModuleNotFoundError: No module named 'mendel_api.migration_data' |
| 2026-10-11 | `packages/mendel-api/tests/test_decision_migration.py::test_a_manual_completed_graph_remains_manual_even_when_its_goal_is_recoverable` | Part F baseline before implementation / fixing checkpoint `5a149f70`; `uv run pytest packages/mendel-api/tests/test_decision_migration.py -q` | RED observed in `part-f-manual-migrate-red.log`, then task suite GREEN | AssertionError: assert ('confirmed' == 'manual_confirmed' |
| 2026-10-11 | `packages/mendel-authoring/tests/test_decisions.py::test_import_never_collapses_two_unnamed_inputs_of_the_same_type` | Part F baseline before implementation / fixing checkpoint `5a149f70`; `uv run pytest packages/mendel-authoring/tests/test_decisions.py -q` | RED observed in `part-f-lossless-red.log`, then task suite GREEN | AssertionError: assert 1 == 2 |
| 2026-10-11 | `packages/mendel-authoring/tests/test_decisions.py::test_unrepresentable_required_state_records_are_refused_instead_of_silently_dropped` | Part F baseline before implementation / fixing checkpoint `5a149f70`; `uv run pytest packages/mendel-authoring/tests/test_decisions.py -q` | RED observed in `part-f-lossless-red.log`, then task suite GREEN | AssertionError: assert 1 == 2 |
| 2026-10-11 | `packages/mendel-api/tests/test_decision_migration.py::test_retired_sessions_are_readable_but_all_commands_refuse_mutation` | Part F baseline before implementation / fixing checkpoint `5a149f70`; `uv run pytest packages/mendel-api/tests/test_decision_migration.py -q` | RED observed in `part-f-retired-red.log`, then task suite GREEN | Failed: DID NOT RAISE ValueError |
| 2026-10-11 | `packages/mendel-api/tests/test_fact_views.py::test_a_historical_typed_answer_does_not_change_when_the_current_fact_changes` | Part F baseline before implementation / fixing checkpoint `5a149f70`; `uv run pytest packages/mendel-api/tests/test_fact_views.py -q` | RED observed in `part-f-historical-red.log`, then task suite GREEN | AssertionError: assert '50' == '150' |
| 2026-10-11 | `packages/mendel-api/tests/test_decision_migration.py::test_the_cutover_removes_duplicate_live_goal_columns` | Part F baseline before implementation / fixing checkpoint `54e2acd0`; `uv run pytest packages/mendel-api/tests/test_decision_migration.py -q` | RED observed in `part-f-drop-red.log`, then task suite GREEN | AssertionError: assert 'goal' not in {'decision_revision', 'decision_sequence', 'fork_at', 'fork_key', 'fork_sequence', 'forked_from', ...} |
| 2026-10-11 | `packages/mendel-resolver/tests/test_resolve.py::test_parameter_resolution_returns_its_unresolved_question_without_mutating_context` | Part F baseline before implementation / fixing checkpoint `87dfdde8`; `uv run pytest packages/mendel-resolver/tests/test_resolve.py -q` | RED observed in `part-f-plumbing-red.log`, then task suite GREEN | ImportError: cannot import name 'ParamContext' from 'mendel_resolver.resolve' (/home/rafael/Documents/GitHub/Comeni-Labs/packages/mendel-res |
| 2026-10-11 | `packages/wiener-api/tests/test_tasks_page.py::test_one_typed_query_keeps_count_and_page_filters_identical` | Part F baseline before implementation / fixing checkpoint `87dfdde8`; `uv run pytest packages/wiener-api/tests/test_tasks_page.py -q` | RED observed in `part-f-plumbing-red.log`, then task suite GREEN | ImportError: cannot import name 'ParamContext' from 'mendel_resolver.resolve' (/home/rafael/Documents/GitHub/Comeni-Labs/packages/mendel-res |
| 2026-10-11 | `packages/mendel-api/tests/test_checked_authoring_edit.py::test_a_public_edit_requires_the_revision_it_was_based_on` | Part F baseline before implementation / fixing checkpoint `6c4c1758`; `uv run pytest packages/mendel-api/tests/test_checked_authoring_edit.py -q` | RED observed in `part-f-edit-red.log`, then task suite GREEN | assert 200 == 422 |
| 2026-10-11 | `packages/mendel-api/tests/test_checked_authoring_edit.py::test_the_second_tab_cannot_overwrite_a_newer_authoring_edit` | Part F baseline before implementation / fixing checkpoint `6c4c1758`; `uv run pytest packages/mendel-api/tests/test_checked_authoring_edit.py -q` | RED observed in `part-f-edit-red.log`, then task suite GREEN | assert 200 == 422 |

| 2026-10-11 | `LivingSurface.test.tsx::offers correction as the way to recover an honest stop` | stopped UI still claimed the analysis had ended; `npx vitest run src/build/living/LivingSurface.test.tsx` | 1 failed / 34 passed → 677 frontend tests passed | missing Correct current answers button; fixed in `6c4c1758` |

| 2026-10-11 | `test_purity.py::test_pure_packages_import_nothing_impure` | canonical review fingerprint imports omitted from the pure stdlib allowlist; `uv run pytest tests/guards/test_purity.py -q` | RED in full suite → 19 passed | hashlib/json rejected; in-memory imports explicitly argued for in `6c4c1758` |
| 2026-10-11 | `test_decisions.py::test_composition_preserves_required_state_order_independently_of_wanted_output_order` | `uv run pytest packages/mendel-authoring/tests/test_decisions.py -q` before order retention | 1 failed / 10 passed → task suite GREEN | independent required-state list reversed; order retained on want revisions in `ed342a93` |
| 2026-10-11 | `test_decision_migration.py::test_frozen_conversion_retains_the_independent_required_state_order` | `uv run pytest packages/mendel-api/tests/test_decision_migration.py -k independent_required -q` before order retention | 1 failed → task suite GREEN | converter dropped independent constraint order; fixed in `ed342a93` |
| 2026-10-11 | `test_decisions_service.py::test_persisted_goal_keeps_required_state_order_independent_of_wants` | omit states_order from the retained-row reader; `uv run pytest packages/mendel-api/tests/test_decisions_service.py -k persisted_goal_keeps -q` | 1 failed → GREEN with reader restored | SQL-backed goal reverses required-state constraints; fixed in `ed342a93` |

| 2026-10-12 | `FactHistory.test.tsx::refreshes an expanded history when a correction changes the revision` | pre-fix `ed342a93`; `npx vitest run src/build/living/FactHistory.test.tsx` | RED: new current answer absent → 4 passed | final review #304, fixed in `6adf90dd`; open history now follows the revision |
| 2026-10-12 | `FactHistory.test.tsx::discards a slower response for the previous revision` | same component command before fix | RED: new current answer absent → GREEN | older response cannot replace newer selected truth; fixed in `6adf90dd` |
| 2026-10-12 | `FactHistory.test.tsx::loads the new subject when an expanded history changes identity at the same revision` | same component command before fix | RED: new subject answer absent → GREEN | identity changes invalidate history independently of revision; fixed in `6adf90dd` |
| 2026-10-12 | `test_decision_migration.py::test_empty_legacy_gathering_can_answer_its_recovered_goal_card[accepted/rejected]` | `uv run pytest packages/mendel-api/tests/test_decision_migration.py -k empty_legacy -q` before fix | 2 failed MI0201 → migration suite 14 passed | final review #304, fixed in `6adf90dd`; stamp actual migrated decision revision |

## Part G — saved alternatives (2026-10-12)

- `test_alternative_retains_the_same_resolved_blueprint`: RED missing retained blueprint; GREEN same candidate result used once.
- `test_offer_saves_the_complete_alternative`: RED discarded candidate; GREEN real HISAT2 index/align ports and wires.
- `test_routine_offer_read_cannot_lazy_load_snapshots`: RED no deferred column; GREEN routine read omits it and accidental access raises.
- `test_snapshot_must_match_its_fixed_offer` (option, contract, context, proposal): all four RED accepted mismatches; GREEN refuses them.

- Part G preview endpoint: `test_saved_preview_get_is_one_read_and_changes_nothing`, `test_preview_refuses_a_changed_context` (four fields), `test_preview_refuses_unoffered_options`, `test_settled_offer_cannot_be_previewed`, `test_older_offer_without_saved_view_stays_acceptible`, `test_registry_movement_refuses_preview_without_rewriting_offer`: all RED on absent route, GREEN in the 50-test preview/routes run. Cross-session lookup also verified 404.

- Part G frame and walk (2026-10-12): `test_authoring_canvas.py` 7 frame guards RED at `1c6a7f8` (no `canvas`) → GREEN; `test_progress.py` 10 RED (no module) → GREEN; progress API guards RED `KeyError: 'progress'` → GREEN; wrap-up gap guards and the real-registry HISAT2 `seq_platform` guard RED (listed as unset) → GREEN; `LivingBuilder.test.tsx` duplicate-node guard RED with the dedupe reverted; `AlternativePreview.test.tsx` pin, retry, read-only and focus guards each RED with their line reverted; review fixes `test_a_registry_that_lost_a_used_contract_still_reads_the_session` and `test_dev_mode_off_sends_no_repository_path` RED → GREEN.

- Part H shapes, Mendel (2026-10-12), `packages/mendel-api/tests/test_shapes.py`: `test_each_shape_matches_its_golden` RED with a field added to `AskedGap` ("pipeline_phrasing.asked changed shape at version 1"); `test_every_json_column_is_registered` RED with a `Json` column added to `QueueVisit` (extra item); `test_a_row_in_an_older_shape_is_refused_not_misread` RED with `_check` returning early (DID NOT RAISE StaleShape); `test_every_json_column_is_jsonb_in_the_database` RED with `pipeline_phrasing.asked` altered back to `json`. All GREEN restored.

- Part H shapes, Wiener (2026-10-12), `packages/wiener-api/tests/test_wiener_shapes.py`: golden RED with a field added to `wiener_core.state.Attempt`; census RED with a `Json` column on `RunArtifact`; stale-row RED with `_check` returning early (DID NOT RAISE); JSONB census RED with `run_task.labels` altered back to `json`; `test_the_attempt_filters_count_a_task_with_no_attempts_as_one` RED with the Postgres spelling reduced to a bare `jsonb_array_length` ("cannot get array length of a scalar"). All GREEN restored.

- Part H durable run parameters (2026-10-12), `packages/wiener-api/tests/test_durable_params.py`: `test_submit_writes_the_parameters_beside_the_run_and_queues_only_its_id` RED with the job carrying `body.params` again; `test_a_failed_write_leaves_no_queued_run` RED with the write moved after the row commits (a queued row remained); `test_the_worker_queues_lost_runs_again_when_it_starts` RED with `requeue_queued` dropped from `on_startup`. All GREEN restored.

- Part H draft deletion (2026-10-12), `packages/mendel-api/tests/test_draft_deletion.py`: `test_a_deleted_draft_leaves_no_row_and_no_directory` RED with `pipeline_observation` dropped from the delete list (foreign key); `test_its_model_calls_keep_their_record_and_lose_their_text` RED with the calls deleted instead of cleared; `test_a_fork_of_it_keeps_its_history_and_forgets_where_it_came_from` RED with the evidence hand-over skipped (evidence access FK) and again with the fork columns left set (`forked_from` FK); `test_a_draft_with_a_gate_running_is_refused` RED with the live-gate check off (DID NOT RAISE); `test_a_session_reads_its_cleared_call_as_cleared` RED with `cleared` dropped from `session.calls` (KeyError). All GREEN restored.

- Part H run deletion (2026-10-12), `packages/wiener-api/tests/test_run_deletion.py`: `test_a_finished_run_leaves_nothing_behind` RED with `RunIntent` skipped (foreign key); `test_a_live_run_is_refused` RED with the phase check off (DID NOT RAISE); `test_its_pipeline_stays_while_another_run_uses_it` RED with the artifact deleted unconditionally (foreign key). All GREEN restored.

- Part H retention settings (2026-10-12): `packages/comeni-core/tests/test_retention_settings.py::test_every_category_is_on_the_menu_with_its_default` RED with `RUNS` taken out of its section; `packages/wiener-api/tests/test_settings_route.py::test_a_retention_limit_is_written_and_read_back` RED with Wiener's `Store.put` returning early. Both GREEN restored.

- Part H retention sweep (2026-10-12): `packages/mendel-api/tests/test_retention_sweep.py` — boundary test RED with the age comparison reversed; `test_a_pass_with_nothing_to_do_still_says_it_ran` RED with zero counts not written; `test_the_forge_s_replies_are_not_swept` RED with the `agent == "builder"` filter dropped. `packages/wiener-api/tests/test_wiener_retention_sweep.py::test_a_live_run_s_files_are_never_touched` RED with `running` added to the swept phases (after giving the live run an `ended_at`, without which the mutation was invisible). `packages/mendel-api/tests/test_no_quote_outlives_its_reply.py` RED with the reply copied into the session row inside `record_reading`. All GREEN restored.

- Part H frontend (2026-10-12): `DeleteDraft.test.tsx` and `DeleteRun.test.tsx` "asks first" RED with the delete sent on the first press (after the test was made to wait a tick — without it the mutation passed, the request starting a tick later); `Preferences.test.tsx` "writes a Wiener limit to Wiener" RED with every write routed to Mendel, "keeps Mendel's limits usable when Wiener does not answer" RED with the page gated on Wiener's menu, "says when each side last cleared" RED with the line removed; `CallPanel.test.tsx` cleared-reply RED with the sentence off; `Run.test.tsx` work-cleared RED with the line off. All GREEN restored.

- Issue 305 (2026-10-12): `Preferences.test.tsx` "says one of a thing in the singular" RED before the fix ("1 replies") → GREEN.

- Part H review fixes (2026-10-12): `test_working_files_go_within_minutes_of_the_end` RED with `clear_ended_work` clearing nothing; `test_the_worker_clears_ended_work_every_five_minutes` RED with the cron removed; `test_a_reply_that_lands_after_its_draft_was_deleted_keeps_no_text` RED with the insert hook off; `test_a_run_whose_parameters_are_gone_fails_instead_of_launching_empty` RED with the check off; `test_a_job_queued_before_the_upgrade_still_carries_its_parameters` RED with the old-signature write off. All GREEN restored.

- Part I.0 A (2026-10-13): the heard-quote guard `test_heard.py` RED (3 of 5: `test_a_quote_nobody_typed_is_not_heard`, `…_case_and_spacing_folded`, `…_cannot_join_two_turns`) with `heard.find` returning the first turn whatever was quoted; GREEN restored. Draft deletion of the `asked` family: `test_deleting_a_draft_takes_what_was_asked_with_it` RED with `pipeline_asked` out of `_SUBJECTS`; GREEN restored.

- Part I.0 A walk fixes (2026-10-15): `test_suggestions.py::test_the_route_lists_what_is_waiting` (issue 322) written before the fix, RED as the walk saw it (`assert [] == [(…, 'read length is 50', True)]`: `_view` never passed `suggestions`); GREEN once it does. The existing `test_the_route_applies_and_dismisses` asserted an empty list, which the defect also produced.
- `test_measurement.py::test_text_is_read_by_the_declared_kind` and `…_left_for_check_to_refuse` (issue 323) written first, RED (`'MeasurementRegistry' object has no attribute 'coerce'`); `test_heard_replies.py::test_a_number_written_as_text_is_read_by_its_declared_kind` RED exactly as the walk refused it (`MI0204 … measurement read_length ('read_length' is a integer, got '150')`); GREEN once `replies.admit` reads each fact's value by its kind. `"fifty"` stays refused (added to `test_an_undeclared_id_is_refused_at_admission`).
- `test_authoring_chat_changes.py::test_a_refusal_says_what_it_refused` (issue 325), the walk's reply word for word, RED (`'setting sequenced_read_length' in 'MI0204: the reply names something this registry does not declare'`: the notice kept the first line only); GREEN once admission's indented lines are kept.
- `test_authoring_ai.py::test_the_chat_call_is_shown_every_measurement_with_what_it_holds`, `…_told_which_measurement_the_open_question_asks`, `…_setting_name_is_held_to_the_declared_ones` and `test_authoring_chat_changes.py::test_the_model_is_told_what_the_waiting_question_asks` (issue 324) written first, all RED (`KeyError: 'vocabulary'`, `unexpected keyword argument 'open_question'`, `KeyError: 'parameters.name'`, and the rendered prompt naming no `read_length`); GREEN under `builder.chat.v4`.
- `test_gap_explain.py::test_a_sample_is_as_many_files_as_a_format_reading_it_takes` and `…_counts_come_from_each_formats_declared_range` (issue 328) RED first (`explanation() got an unexpected keyword argument 'files'`, no `_sample_files`); `SampleUpload.test.tsx` "asks for one file where a sample is one file" RED (no *Choose one file.*; the pair hint shown); GREEN with `Explanation.files` from each trusted format's declared `files` range.
- `test_fact_views.py::test_nothing_built_is_not_outdated` (issue 329) RED (`assert False is True`: a gathering session reported outdated); the older `test_authoring_get_restores_disagreement_and_current_context` had asserted `is False` for a session still gathering, the defect itself, and was corrected; GREEN once the view reports outdated only over a built projection. The after-build cases (`test_fact_corrections.py`, `test_correction_forks.py`, `test_authoring_canvas.py`) stay green.
- `tests/repo/test_deployment_boundaries.py::test_a_worker_starts_after_the_api_that_migrates_its_database` (issue 330), development and production, RED (`api has no healthcheck to wait on`); GREEN once both APIs answer `/api/health` as their healthcheck and `mendel-worker`, `ai-worker`, `wiener-worker`, `wiener-ingest` wait on `service_healthy`. To be confirmed live by the next fresh `make dev`.
- `test_authoring_gathering.py::test_phrasing_is_queued_for_this_gap_only_once_not_per_poll` (issue 331, operator's decision B) RED (`assert 2 == 1`: `genome.fasta` queued beside `fastq.reads`); GREEN once only the question on offer is phrased.
- `test_authoring_chat_changes.py::test_one_refused_item_sets_itself_aside_and_the_rest_is_kept` (issue 326, operator: B), the walk's scene 3, RED (`assert None == 100`: the correct `read_length` fact was lost with the undeclared setting); GREEN once the chat call admits item by item. `test_words_naming_what_was_set_aside_are_not_shown` passed before the change only because the whole reply was dropped; it now holds the rule that words naming a set-aside id are not shown. `test_a_tool_the_registry_does_not_declare_is_refused` keeps the product claim: the undeclared pin never reaches the reply, and the row keeps `MI0204`.
- `test_authoring_chat_changes.py::test_what_is_not_offered_is_quoted_once` and `…_model_question_with_no_choices_is_said_not_carded` (issue 327, engine-side items 2 and 3) RED with the walk's own text (`assert 2 == 1`: *Heard "also I want…": you asked for also I want…*; a `question` block with no options); GREEN once the not-offered receipt quotes once and a choice-less model question is said. `…_with_choices_is_still_a_card` is the control, green throughout.
- `test_gap_explain.py::test_a_measurement_sample_is_as_many_files_as_the_types_that_measure_it` (issue 328, found by the second walk: read length's upload said *Choose one file.*, a regression of the first fix) RED (`assert 1 == 2`); GREEN once a measurement question takes the most files of the types that measure it.
- `tests/guards/test_unknown_facts.py::test_a_tool_reading_an_unknown_fact_is_flagged` (issue 338, defect 340), both cases, written before the resolver change, RED on today's code (`AssertionError: nf-core/trimgalore@0.6.10 … assert 'trimgalore.fact.paired' in ['star_align.seq_platform']`; with strandedness removed featureCounts was likewise unflagged and emitted `-s 0`); GREEN once `resolve()` records a `FactDecision` for an unknown fact a chosen tool reads and `orchestrate.build` passes `facts_read`.
- `test_authoring_ai.py::test_the_prompt_lists_a_measurement_as_a_measurement_and_never_as_a_type` (issue 327, found by walk 3, #348: *read length is 50* came back as `requires measurement.read_length`) RED without the filter (`assert 'measurement.' not in 'Types (file…'`); GREEN once `_vocabulary_text` leaves the derived `measurement.*` types out of the type list. Measured on gemma3:12b by `tools/measure_prompts.py`'s `chat: against measured`: 0/3 without, 3/3 with.
- `test_turn_blocks_v2.py::test_a_shape_one_turn_is_stamped_two_and_left_as_it_was` (issue 341's shape change, the first use of Part H §3.3) RED with the migration's rewrite removed (`assert (…, 1) == (…, 2)`); GREEN with it, and downgrade returns the row to 1. `test_shapes.py::test_each_shape_matches_its_golden` was what found the change, under `make check`.
- `test_authoring_chat_changes.py::test_a_value_against_the_sample_is_asked_about_and_followed_on_yes` (issue 345, operator: ask *are you sure?*, then follow what they said) RED on the old engine (`assert 50 == 101`: the walk's *read length is 50* recorded over the measured 101 without a word); GREEN once a stated value against a measured one is offered as the question and *Yes* records it as said. `…_the_sample_agrees_with_is_heard_as_before` is the control. `SuggestionCard.test.tsx` "asks Yes or No…" covers the card. Live in walk 3's session: before and after the goal was confirmed, one card asked; *No* kept 101; *Yes* recorded 50 and re-routed STAR → HISAT2.
- `test_authoring_chat_changes.py::test_what_the_record_already_says_is_not_offered_again` (found by the same live check: the model re-listed the known want and inputs, four cards to apply) RED without the filter (`Left contains one more item: 'counts.matrix'`); GREEN once a change the record already holds is not offered, and the engine's fallback no longer says *Noted.*
- `test_heard_replies.py::test_an_undeclared_id_is_refused_at_admission`'s two `measurement.read_length` cases (a want, an input) and `test_authoring_routes.py::test_the_goal_card_is_not_offered_a_measurement_as_a_type` (issue 346, walk 3) RED before `registry.builder_types` (`DID NOT RAISE ValueError` twice; `assert not ['measurement.adapter_content', …]`); GREEN once every builder door reads it. A `requires` of one was already refused: its states list may not be empty, and the type has none.
- `test_authoring_chat_changes.py::test_once_confirmed_what_is_not_offered_is_noted_without_a_click` (issue 347, walk 3) RED on the old engine (`Left contains one more item: SuggestionView(… kind='asked' …)`); GREEN once a heard `asked` change after confirmation is recorded rather than offered.
- `test_authoring_chat_changes.py::test_once_built_what_is_not_offered_changes_nothing_and_says_so` (issue 354, walk 4) RED on the old engine with the walk's own receipt (`'…fasted yeast". changes nothing Affected steps will be reviewed again.' != '…fasted yeast". Nothing in the pipeline changes.'`, and the wrap-up repeated); GREEN once a confirmed note retains its continuation, keeps the projection current and makes no revision, and a wrap-up already said at that revision is not said again.
- `test_authoring_chat_changes.py::test_a_correction_receipt_reads_as_sentences` (issue 354) RED (`'Adds hisat2_build' in '…read length is 50. adds hisat2_build, …settings, wiring or evidence Affected steps…'`); GREEN once the correction's receipt makes the diff a sentence of its own. The amend receipt (*Your change adds …*) keeps the clause.
- `LivingBuilder.test.tsx` "says why a tier-4 offer went, and calls it open only once decided" (issue 354) RED (`Received: SUBREAD_FEATURECOUNTSstep 5 of 5 · openwithdrawn`); GREEN once a withdrawn offer reads *answers changed* without its tier's *open*. The accepted tier-4 row keeps *· open*, the control.

## Redesign 1, 2026-10-19 — tokens and type (#371)

Each guard is in `frontend/src/tokens.test.ts`. Every break below was reverted with
`git checkout`, and the file then ran 19/19 green.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-19 | sets the same tokens in every theme | `--now-line` removed from the dark media block | failed | `expected [ '--action', … (34) ] to deeply equal [ … (35) ]` |
| 2026-10-19 | lets an explicit light choice beat a dark system | `:root:not([data-theme="light"])` in the dark media block became `:root` | failed | `expected '/* The token system…' to match /@media \(prefers-color-scheme: dark\)…/` |
| 2026-10-19 | keeps every text colour readable on the grounds it is drawn on | light `--ink-3` set to `#9AA0B4` | failed | `expected [ …(3) ] to deeply equal []` (the three `--ink-3` pairs, with their ratios) |
| 2026-10-19 | keeps retired colour names retired | `text-[var(--link)]` added to a className in `runs/Run.tsx` | failed | `expected [ 'runs/Run.tsx' ] to deeply equal []` |
| 2026-10-19 | sets every face in the family the artboards use, and bundles it | `--font-display` set back to Geist | failed | `--font-display names a face the boards do not use` |
| 2026-10-19 | draws labels in the interface face, not shouted | `uppercase` added to a className in `runs/Run.tsx` | failed | `expected [ 'runs/Run.tsx' ] to deeply equal []` |
| 2026-10-19 | sizes the type roles as the boards do | `--text-body` set to 13px | failed | `--text-body: expected '@import "tailwindcss";…' to match …` |
| 2026-10-19 | rounds corners with the three named radii only | `rounded-[3px]` added to a className in `runs/Run.tsx` | failed | `expected [ 'runs/Run.tsx' ] to deeply equal []` |
| 2026-10-19 | raises every main button | `shadow-raise` removed from `build/Gate.tsx`'s main button | failed | `expected [ 'build/Gate.tsx' ] to deeply equal []` |
| 2026-10-19 | paints a plain ground: no field, no translucent panels | a `.field-scan` rule appended to `main.css` | failed | `expected [ 'main.css' ] to deeply equal []` |
| 2026-10-19 | draws a filled main button as the action, not as selected | `home/First.tsx`'s primary set back to `bg-[var(--now)] text-paper` | failed | `expected [ 'home/First.tsx' ] to deeply equal []` |
| 2026-10-19 | draws words in the -ink shade of a meaning, never its plain mark colour | `text-[var(--done)]` added to a className in `runs/Run.tsx` | failed | `expected [ 'runs/Run.tsx' ] to deeply equal []` |
| 2026-10-19 | draws labels in the interface face, not shouted (widened to every string literal) | `uppercase` added to the `EYEBROW` constant in `home/Now.tsx`, which the className-only scan missed | failed | `expected [ 'home/Now.tsx' ] to deeply equal []` |
| 2026-10-19 | rounds corners with the three named radii only (widened) | the run graph's node `rx={10}` set back to `rx={3}` | failed | `expected [ 'runs/Graph.tsx' ] to deeply equal []` |
| 2026-10-19 | sizes the type roles as the boards do (body) | `body { font-size }` set back to `13px` | failed | `expected '…' to match /font-size:\s*var\(--text-body\);/` |
| 2026-10-19 | `forge/registry/origins.test.tsx`: keys a model's proposal amber | the model origin's tone set back to `var(--now)` | failed | `expected 'var(--now)' to be 'var(--measured)'` |
| 2026-10-19 | `app/Jump.test.tsx`: draws above the settings overlay, which comes later in the page | the palette rendered inside the header (before the portal) | failed | the jump dialog was not the last dialog and sat inside `<header>`; the browser showed it hidden under Settings while holding focus |

## Forge MVP 0, 2026-10-19 — the old forge goes (#361)

`tests/guards/test_forge_write_boundary.py` was deleted with `mendel-forge`, the package it
scanned; part 5 (#366) brings the new forge's boundary and its guard.
`test_no_pure_package_imports_an_impure_one` searched for the text `mendel_forge`. It now checks
the AST imports of each pure package against every name in `IMPURE_PACKAGES`. The break below was
reverted by restoring the file, and the purity guards then ran 19/19 green.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-19 | `tests/guards/test_purity.py::test_no_pure_package_imports_an_impure_one` (widened) | `if False: import mendel_api` appended to `comeni_core/__init__.py` | failed | `a pure package imports an impure one; the dependency arrow points the other way:` naming the file and `mendel_api` |

## Redesign walk fixes, 2026-10-22 (#384–#390)

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-22 | `test_proposal_previews_v2.py::test_a_shape_one_preview_says_which_settings_are_optional` (#384's shape change) | the migration's rewrite replaced with `pass` | failed | `KeyError: 'optional'`; `test_shapes.py::test_each_shape_matches_its_golden` was what found the change |
| 2026-10-22 | `test_emit.py::test_an_omittable_route_writes_nothing_for_an_unanswered_setting` (#384) | written before `OMITTABLE` existed | failed | `ImportError` on `OMITTABLE`; the test then holds each optional route to an emitter that writes nothing for it |
| 2026-10-22 | `test_card_unset.py::test_a_setting_the_call_cannot_leave_empty_is_not_said_to_stay_unset` (#384) | the card's list taken from every no-domain gap, as before | failed | `['seq_platform'] == []`: a positional setting was said to stay unset |

## One builder, plan 1 — structural intent (A1), 2026-10-22

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-22 | `test_person_intents.py::test_excluding_the_only_producer_is_a_coded_conflict_naming_it` | the router's empty-after-exclusion check disabled | failed | `UnroutableError: nothing produces alignment.bam with states ['coordinate_sorted']` — the exclusion went unnamed |
| 2026-10-22 | `test_person_intents.py::test_switching_off_a_role_the_goal_needs_is_a_coded_conflict` | `_blocking_absence` replaced with `None` | failed | `UnroutableError: nothing produces alignment.bam with states []` — the role went unnamed |
| 2026-10-22 | `test_person_intents.py::test_an_intent_that_applies_nowhere_is_reported` | `inert_intents` returning `[]` | failed | `assert [] == [ProducerExclusion(…)…]` |
| 2026-10-22 | `test_person_intents.py::test_a_pin_whose_producer_cannot_feed_the_port_is_a_coded_conflict` | the router's source-pin branch disabled | failed | `DID NOT RAISE IntentConflict` |

## One builder, plan 2 — one builder, no fork (#395), 2026-10-22

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-10-22 | `test_edit_reading.py::test_removing_trimgalore_mid_walk_offers_the_role_reading_and_changes_nothing` | written before `record_edit` read edits | failed | `MI0217: editing opens when the walk is done` (the walk refused it) |
| 2026-10-22 | `test_edit_reading.py::test_confirming_an_impossible_exclusion_is_refused_with_its_code_and_writes_nothing` | written before the correction refused an `IntentConflict` | failed | `assert 200 == 422`: the exclusion was kept and the pipeline left outdated |
| 2026-10-22 | `test_edit_reading.py::test_a_correction_after_a_hand_edit_lands_in_the_same_pipeline` | the draft set to `ownership = "manual"` by hand, the fork still present | failed | `assert 2 == 1`: the correction forked a linked draft. It passed once Task 3 stopped flipping ownership, before the fork was deleted |
| 2026-10-22 | `test_draft_session.py::test_an_open_that_loses_the_race_answers_with_the_winner` | the route's `except` narrowed back to `IntegrityError` | failed | `422 MI0200: this draft already has an authoring session` |
| 2026-10-22 | `test_draft_session.py::test_a_drawn_step_confirmed_asks_for_its_inputs` (#399) | written against a drawn goal confirmed when it opened | failed | `assert 'stopped' == 'gathering'`: the goal had no inputs |
| 2026-10-27 | `test_authoring_queue.py::test_a_second_message_waits_for_the_first_reply` (#392) | written before `answer_authoring_turn` checked `earlier_pending` | failed | `Failed: DID NOT RAISE Retry`: the second message's reply ran while the first was still pending |
| 2026-10-27 | `test_authoring_queue.py::test_a_queued_message_is_grounded_on_the_draft_when_it_is_read` | none: it passed before the change | passed | records that `turn_context` already grounds a reply when its job starts; kept as the guard of that, not of the new code |
| 2026-10-27 | `LivingSurface.test.tsx` › *shows a pending turn as working, and the composer stays open (issue 392)* | written against `composerDisabled` including `pendingTurn` | failed | `expect(element).not.toBeDisabled()`: the composer was disabled while a reply was running |
| 2026-10-28 | `tests/registry/test_tool_versions.py::test_every_contract_names_the_tool_version_its_module_pins` (#407) | the registry submodule at `c95e04b`, before the ids were corrected | failed | names all six: `nf-core/samtools/index@1.21.0: its module pins 1.24`, `…/sort@1.21.0`, `star/align@1.11.0` and `genomegenerate` (2.7.11b), `subread/featurecounts@2.0.6` (2.1.1), `trimgalore@0.6.10` (2.3.0) |
| 2026-10-29 | `tests/registry/test_loading_diagnostics.py::test_MD0025_a_module_without_a_contract` (#410) | written before `layers.load` checked that a contract binds every module | failed | `Failed: DID NOT RAISE Exception`. Against the registry submodule at `98b4566` (before the three were removed) the shipped-registry tests then failed with `MD0025: module nf-core/bedtools/sort (…/registry/tools/nf-core/bedtools/sort/module.yml) has no contract binding it` |
| 2026-10-30 | `tests/repo/test_protocol_doc.py::test_the_protocol_diagram_is_fresh` (after the engine moved to `comeni-flow`, #364) | the `say` node's label changed in `mendel_authoring/protocol.py` | failed | `docs/explanation/diagrams/authoring-protocol.md disagrees with protocol.py — run: uv run python tools/generate_protocol_doc.py`; before the change, `generate_protocol_doc.py --check` passed with no regeneration (the diagram is byte-identical across the move) |
| 2026-10-30 | `tests/guards/test_forge_runner.py::test_only_the_forge_test_job_holds_the_runner` (#365) | a stray module importing `wiener_runner` | failed, naming the file; removed, passed | `assert {...stray.py...} <= {...}` |
| 2026-10-30 | `tests/repo/test_compose.py::test_only_the_worker_holds_the_publishing_token` (#366) | `COMENI_FORGE_GITHUB_TOKEN` on every Mendel service, as it stood | failed before the move, as the old test asserted the opposite; passed once the token moved to `mendel-worker` | `assert ['api', 'mendel-worker', 'ai-worker'] == ['mendel-worker']` |
| 2026-10-30 | `tests/guards/test_forge_runner.py::test_every_reader_asks_for_the_active_registry` (#367) | nine services reading `settings.registry_root`, as they stood | failed, listing them; each moved to `active_registry()`, passed | `assert {...services/build.py...} == {...settings.py}` |


## Forge MVP 3, slice 4 — 2026-11-03

| guard | seeded defect | observed failure | restored |
|---|---|---|---|
| `packages/mendel-api/tests/forge/test_forging_ai.py::test_review_quote_is_checked_and_cannot_change_items` | Removed the source-membership check in `forge_review.review_piece`, retaining only the empty-quote check | Assertion failed: quote was `THIS QUOTE IS NOT IN THE MODULE` instead of `None` | Same test passed after restoration |

- 2026-11-03, Forge MVP 3 slice 5: `ItemConstructor.test.tsx`'s “a background refresh
  cannot advance the revision of the value being edited” captures revision 7, refreshes to
  revision 8 and still submits against 7. Mutating the command to read the refreshed
  `item.current_n` failed (expected 7, received 8). Restoring the captured revision passed
  the frontend suite. Logs: `/tmp/forge-slice5-revision-mutation.log` and
  `/tmp/forge-slice5-ui-final.log`.

- 2026-11-03, Forge MVP 3 slice 6: removing the expected-revision comparison in
  `forge_rule_preview.read` made `test_forge_rule_preview.py::test_stale_rule_is_refused`
  fail (200 instead of 422). Restoring it passes. Removing the removed-item filter in
  `forging.summaries` made `test_forging_api.py::test_forging_progress_excludes_removed_items`
  fail (2 total instead of 1). Both mutations were restored before the final suite.
  Logs: `/tmp/forge-slice6-stale-mutation.log`, `/tmp/forge-slice6-progress-mutation.log`.

- 2026-11-03, Forge MVP 3 merge review (#443/#444):
  `ConstructorFields.test.tsx::removing an entry retains the surviving value's kind and editable value`
  failed before the fix (retained null editor kind 4 instead of numeric kind 1).
  `test_forging_api.py::test_constructor_options_obey_the_required_test_piece` failed because
  `tests:none` was advertised. Both passed after restoration of the intended behavior.
  Logs: `/tmp/forge-review-list-red.log`, `/tmp/forge-review-constructor-red.log`,
  `/tmp/forge-review-list-green.log`, `/tmp/forge-review-constructor-green.log`.

- 2026-11-03, Forge MVP 3 #431: the contract retry and person-refusal field-detail regressions
  failed before their fix: the retry reported only the wrong piece, and the person saw only
  the validation-error count. Both now name every invalid process field. The affected API/model
  suites passed (48 tests). Logs: `/tmp/forge-431-fields-red.log`, `/tmp/forge-431-fields-green.log`.


- 2026-11-03, Forge MVP 3 merge review #446: CI and an isolated empty forge cache reproduced
  the source-hint test failure (empty inputs/outputs). The test now supplies its own source;
  the API suite passes with the external cache empty. Missing source is tested separately and
  still returns empty hints. Logs: `/tmp/forge-review-cache-red.log`,
  `/tmp/forge-review-cache-green.log`; failed CI run `41673042651`.

- 2026-11-03, Forge MVP 3 #428/#431: the approved-new-answer and process-only completion guards
  failed against the original code; the removal UI test failed before its action existed.
  Explicit state fields and input-alternative guards also failed before being read through the
  port models. Logs: `/tmp/forge-blockers-pure-red.log`, `/tmp/forge-blockers-ui-red.log`,
  `/tmp/forge-blockers-port-forms-red.log`.
- Removing the status filter in `validation_items` made three unapproved-answer permission
  cases fail (proposed/reopened/rejected). Restored before the final 363 backend tests and 95
  guards passed. Log: `/tmp/forge-blockers-approval-mutation.log`.

- 2026-11-03, #428 removal interaction: extending the removal regression to forbid a competing
  Answer action failed while that action remained visible. Hiding competing row decisions
  while the removal form is open passed; backend revision checks remain unchanged.
  Log: `/tmp/forge-blockers-competing-action-red.log`.

- 2026-11-03, Forge MVP 3 #441: `test_new_family_requires_an_explicit_declaration_and_loads_with_it`
  failed against the original writer: `assembly.fasta` still raised MD0316 after adding its
  Family item. Disabling Family output reproduced this failure (`/tmp/forge441-assembly-red.log`).
  Removing family dependency recording made
  `test_a_new_type_can_depend_on_a_pending_family_and_reopens_when_it_changes` fail at its
  `depends_on` assertion (`/tmp/forge441-dependency-red.log`). Both mutations were restored.
  The Family constructor creation/edit guards failed before its schema fixture exposed the
  kind (`/tmp/forge441-ui-red.log`); the complete frontend suite then passed (996 tests).

- 2026-11-04, #451 option `new` from the registry:
  `test_the_engine_not_the_model_says_which_options_are_new` failed with "the draft was refused:
  the model's `new` flag decided, not the registry" once `mark_new` was removed from
  `draft_piece`, and passed once it was restored.
- 2026-11-04, #452 engine checks: disabling the scope comparison in `checks.findings` made
  `test_quasts_walk_suggestions_are_each_flagged` fail at its code map, because consensus lost
  MF0520. Restored.
- 2026-11-04, #453 reviewer may say nothing: restoring v1's exact-key rule in `review_piece` made
  `test_a_reviewer_with_no_concern_says_nothing_and_is_not_asked_again` fail with "The reviewer
  commented on items it was not given, or twice on one." Restored.
- 2026-11-04, #454 flagged suggestion not pre-selected: forcing `flagged = false` in
  `QuestionCards.tsx` made "an engine finding shows on the collapsed row…" fail at the missing
  `Answer:` button assertion. Restored; the complete frontend suite passed.
- 2026-11-04, #453 reviewer key label: with the label stripping removed from `review_piece`,
  `test_a_reviewer_key_with_the_prompts_status_label_is_read_as_the_key` failed with "The
  reviewer commented on items it was not given". That is the refusal a live gemma3:12b reply
  hit. Restored.
- 2026-11-05, #457 per-purpose call settings: written before the change,
  `test_a_model_choice_can_tune_the_call` failed because the model setting accepted only
  `connection` and `model`, and `test_a_purpose_tunes_its_own_call` failed because
  `ModelAccess` had no `reasoning_effort` and the choice's temperature was ignored. On the
  live stack, a forge call to `chatgpt/gpt-6.1-sol` at the installation's temperature 0 was
  refused ("doesn't support temperature=0.0 while reasoning is active"); with Settings →
  Models → Adapting tools at temperature 1, it answered.
- 2026-11-05, #457 redraft context: `test_a_redraft_sees_only_what_the_person_settled` failed
  with "the earlier open proposal anchored the redraft" on the v5 code, which listed every item
  as "so far". That is how GPT left gemma's open quast questions alone. With `_DRAFTED_WITH`
  set back to v5, `test_the_questions_prompt_says_the_versions_topic_is_not_a_port` failed.
  Both pass on v6. Restored.
- 2026-11-05, #459 contract prompt: `test_the_contract_prompt_teaches_nf_include_and_a_folder_format`
  failed on `forge.draft.v4` with "an example still ends in .nf". With `settled` narrowed back
  to questions only, `test_a_contract_redraft_does_not_see_its_earlier_open_proposal` failed.
  Both pass. Restored. Live on quast with GPT: on v5 the first try was accepted, with
  `modules/nf-core/quast/main` and `results` as `folder`.
- 2026-11-07, #468 forge chat item kinds: `test_the_chat_can_add_the_first_constraint_row`
  failed on `forge.chat.v2` ("'contract:constraint:row<n>' in …" false). With the guide's
  `tests:test` line renamed, `test_the_item_guide_names_every_kind_the_engine_reads` failed
  ("does not describe ['tests:test']"); an earlier substring version of it passed against that
  break and was tightened. Both pass on `forge.chat.v3`. Restored.
- 2026-11-07, #468 draft param domain: `test_the_draft_teaches_a_param_domain_by_its_kind` failed
  on `forge.draft.v6` (the domain sentence absent). Passes on `forge.draft.v7`. Restored.
- 2026-11-07, #468 new type fields: `test_the_guide_spells_out_a_new_type` failed with the guide
  before this change ("scope" absent). Passes. Restored.
- 2026-11-07, #470 forge tests leave an optional input out: without the fix,
  `test_an_optional_input_a_test_gives_no_data_is_off` failed (channels included `tool_fasta`,
  `tool_gff`) and `test_a_test_may_leave_an_optional_input_out` failed ("nothing feeds input
  'b'"). Both pass. Restored.
- 2026-11-07, #471 weblog plugin: without the fix,
  `test_the_site_config_loads_the_weblog_plugin_the_image_installs` failed at import
  (`WEBLOG_PLUGIN` absent), before its assertions; the defect itself was seen in the worker
  log (`Unrecognized config option 'weblog.enabled'`) and in a run stuck `queued`. Passes.
- 2026-11-07, #472 folder outputs in forge tests: `test_a_folder_output_is_matched_by_its_folder`
  failed without the fix ("output results: nothing published matches quast"). Passes. Restored.
- 2026-11-07, #473 publishing a type extension: without the fix,
  `test_an_extension_the_registry_already_has_is_placed_as_nothing` failed (MF0517 "would
  change a shared file" though the state was there). Passes. Restored.
- 2026-11-08, #475 deploy secrets in tests: `test_deploy_secrets_from_the_developer_environment_are_dropped`
  failed before `configure` dropped them; with tokens in `.env`, 64 Wiener and forge tests failed
  (401s, a forge token found). Passes, and those tests pass.
- 2026-11-08, #477 ext defaults: `test_an_untemplated_ext_default_outside_the_substitutable_class_is_refused`
  failed before the `Param` check; `mendel docs` then refused QUAST as released (MD0221).
  `test_the_guide_leaves_out_a_default_the_module_falls_back_on` failed against items.v1. Pass.
- 2026-11-08, #479 wanted states in the builder's gaps: `test_a_wanted_state_leaves_out_the_inputs_of_producers_it_rules_out`
  failed before `gaps(required=...)` (its precondition, that reads are asked without the state,
  held). Passes.
- 2026-11-08, #475 widened: `test_the_developers_model_is_dropped` failed before COMENI_AI_* was
  dropped; two gathering tests failed in isolation with the developer's model. Pass.
- 2026-11-08, #481 optional inputs in gathering: `test_dont_have_an_optional_input_leaves_it_out_and_goes_on`
  failed (the session stopped); `test_an_input_only_optional_ports_read_is_an_optional_gap`
  failed (no `optional` on a gap). Pass.
- 2026-11-13, #487 the pieces' allowlist moved into `mendel lint` (MD0027):
  `test_a_piece_imports_only_the_allowlist` now calls `registry_lint.piece_problems`. With
  `import socket` appended to `fastq.py` it failed (`fastq.py reaches past the allowlist:
  ['socket']`); restored, pass.
- 2026-11-14, #463 the builder agent's door: `test_only_the_characterisation_and_agent_doors_can_reach_a_sample`
  and `test_the_builder_agent_door_is_one_typed_result_per_tool_call` failed before
  `builder_agent` was declared (the set was `{"characterisation"}`; no such payload). A recorded
  level-0 loosening, the operator's decision: the agent's tool results may carry a sample's name
  (`SamplesView.names`, `marks.SampleName`), declared in `SAMPLE_FIELDS`; the engine's sentences
  and refusals in `FREE_TEXT_FIELDS`. The same run caught task 3's `ProducerPin.because`,
  `ParamOverride.because` and `Overrode.rule`/`cite` reaching doors 1 and 4 undeclared, and a bare
  `str` author; declared, and `by` became the `Author` enum. Pass.
- 2026-11-15, #463 the scripted walk goes: doors `goal_extraction` and `tier4_resolution` are
  removed with `AuthoringRequest` and `AmbiguityRequest`, and with them
  `test_every_ambiguity_field_can_cross_the_door`, `test_every_tier_four_question_can_actually_cross_the_door`,
  `test_the_door_carries_what_the_forge_measured_a_model_needs` and
  `test_the_authoring_door_cannot_reach_a_name_a_path_or_a_sample`; `Excerpt` and the walk's
  turn and prompt leave `FREE_TEXT_FIELDS` (`test_free_text_lives_only_where_declared` failed
  on the unreachable `Excerpt` entries until they went). The person's words still reach a model,
  through the agent's loop, which declared nothing: the door is now `AgentRequest` (the
  conversation as `AgentTurn`s, and the tool results), and
  `test_the_builder_agent_door_is_the_conversation_and_one_typed_result_per_tool_call` failed
  before it (`['tool', 'ok', 'view', 'refusal'] != ['turns', 'results']`); `AgentTurn.content`
  is declared free text. `test_the_conversation_crosses_as_the_declared_payload` failed before
  the loop built its history from the payload (no `conversation`). Pass.
- 2026-11-15, #463 final review, provenance and turn failure:
  `test_a_tie_nobody_answered_stays_the_resolvers_and_flagged` failed before the fix
  (`ValueSource.HUMAN is not ValueSource.RESOLVER`: the agent's projection labelled an
  unanswered tie "accepted by a person"); `test_what_the_agent_withdraws_is_recorded_as_the_ais`
  failed (`'person' != 'model'` on the retract). `test_a_tool_that_crashes_fails_the_turn_and_nothing_stays_running`,
  `test_a_turn_that_cannot_be_queued_fails_and_can_be_retried` and
  `test_a_turn_whose_worker_died_is_failed_when_the_page_reads_it` failed with the error
  escaping or the turn left pending; `test_a_tool_name_the_engine_cannot_print_is_a_refusal`
  raised `ValidationError`. Concurrency: `test_a_build_overtaken_by_the_persons_change_is_not_drawn_as_current`
  (the old build landed `ok=True`), `test_a_change_landing_between_the_check_and_the_write_is_refused`
  (no `expecting`), `test_a_tool_that_half_wrote_does_not_make_the_next_write_stale` (false
  MI0201), `test_an_mcp_write_after_the_persons_change_is_refused` and
  `test_mcp_answers_only_where_the_protection_level_allows_the_agent` (both answered `ok`),
  `test_a_malformed_authorization_header_is_a_clean_refusal`. All pass after.
- 2026-11-16, redesign Checkpoint A (#511): each run against the code before its fix, by copy and
  `git show HEAD:path`. `test_a_symlinked_file_pointing_outside_is_not_read` (the scan read
  `secret.txt` through `L09_R1.fq`), `test_a_symlinked_folder_out_of_the_root_is_not_listed` and
  `test_listing_a_file_is_refused_not_a_crash` (both failed on the old `roots.py`), and
  `test_scan_of_many_samples_holds_one_samples_heads_at_a_time` against a scan that read every head
  first (peak 62, not 2). All pass after.
- 2026-11-16, redesign Task 7 (#508, #511): `test_submit_refuses_an_input_outside_the_data_roots`
  and `test_submit_takes_staged_samples`, run against the committed `routes/runs.py` (no guard, no
  `stage` shape): both failed. Both pass after.
- 2026-11-17, walk fixes (#535): `sizes nothing with spacing steps 8 or 9` (frontend
  `tokens.test.ts`) run against the committed `analysis/data/Overview.tsx` (`h-9`, 60 px here),
  by copy and `git show HEAD:path`: failed. `every row and the header share one width` failed on
  the `w-max` rows; `the agent hears data change until it has built` failed with one notice of
  two; the analysis-list test failed on `draft d1` not refreshed. All pass after.

## Builder turn completion, 2026-11-17

Guard: `packages/mendel-api/tests/agent/test_loop.py::test_checking_samples_without_tools_is_a_slip_not_completion`.
The baseline was exercised before changing the loop, not simulated by deleting its test.

| date | guard | what was reverted | what happened | message |
|---|---|---|---|---|
| 2026-11-17 | `test_checking_samples_without_tools_is_a_slip_not_completion` | Original `_ANNOUNCES` / text-only ANSWERED implementation, before this fix | `uv run pytest packages/mendel-api/tests/agent/test_loop.py::test_checking_samples_without_tools_is_a_slip_not_completion -q` failed: 1 failed in 0.59 s | `AssertionError: progress narration ended the turn before read_data ran`; `assert 1 == 3` |

After replacing heuristic completion, the same guard passed in the focused run of
`test_loop.py`, `test_agent_routes.py`, `test_keep_review.py`, `comeni-ai/tests/test_agent.py`
and `tests/guards/test_egress.py`: **83 passed in 7.85 s**. The test uses the exact live
“I'm checking the uploaded yeast samples…” response, then existing `read_data` / `ask` tools;
it does not depend on a missing `reply` implementation to fail. Both runs used scripted
transport and isolated databases on localhost:5442, without live model calls.

**Retired the same day by operator override.** At the operator's request the slip rule was
removed (builder protocol v4: a tool-free reply is the answer; `docs/superpowers/plans/2026-11-17-builder-explicit-turn-completion.md`,
"Operator override"). `test_checking_samples_without_tools_is_a_slip_not_completion` and the
other slip tests asserted the removed rule and were deleted. Their replacement,
`test_a_tool_free_reply_is_the_answer_and_ends_the_turn`, records the current contract: one
model call, the text as the answer (not narration), no reminder, no required tool choice. It
is a behaviour test, not an invariant guard. MI0227 is retired: nothing emits it, so
`test_every_declared_code_is_emitted` refused it; its band comment in `diagnostics.yml` keeps it
from being reused.

## MULTIQC's one tuple, 2026-11-17 (#507)

| date | guard | broke | result | message |
|---|---|---|---|---|
| 2026-11-17 | `test_conformance.py` "a tuple filled short of the module's width" | restored `conformance.py` without the MD0111 width check | failed | `StopIteration`: no MD0111 for `{ports: [reports]}` against MULTIQC's tuple of 6 |
| 2026-11-17 | `test_fan_in.py` "the gathered reports fill the module's one tuple" | restored `emit.py` with the bare `.collect()` and no `pad` | failed | the call is `MULTIQC(FASTQC.out.zip.collect())` |

Across the registry the width check flagged MULTIQC alone among 20 port entries before its
contract gained `pad: 4` (comeni-registry `multiqc-pad`, 5f2407b).

## Every kind of data reaches an aggregator, 2026-11-17 (#435, #483)

| date | guard | broke | result | message |
|---|---|---|---|---|
| 2026-11-17 | `test_fan_in.py` "the aggregator gathers a report on each kind of data" | restored `router.py` and `resolve.py` without per-kind routing and `_gather_every_producer` | failed | MULTIQC's reports fed by `fastqc.zip` alone |
| 2026-11-17 | `test_fan_in.py` "the gathered reports are mixed into one call" | the same | failed | no `FASTQC.out.zip.mix(QUAST.out.results)` |
| 2026-11-17 | `test_join.py` "a gathered port in a shared slot passes every sample's files" | restored `emit.py` from before #507 | failed | `.combine(X.collect().map { it[1] })`, one sample's file |

## Issue sweep, 2026-11-17 (#484, #448, #67)

| date | guard | broke | result | message |
|---|---|---|---|---|
| 2026-11-17 | `test_forge_testing.py` "a test may leave out a port in a shared slot", its params assertion (#484) | restored `entry_params` to every channel's params | failed | `['input'] == ['bai', 'bam', 'model']` |
| 2026-11-17 | `test_layered.py` "a tuple key is recorded as one word" (#448) | none needed: run before the fix | failed | `"('nf-core/star/align@2.7.11b', 'small')" is not a key` |
| 2026-11-17 | `test_diagnostics.py` "explain ends with what to write" (#67) | restored `diagnostics.py` from HEAD | failed | no `Fix:` block in the long form |
| 2026-11-18 | `test_conformance.py` "inputs wired in the wrong order" (#414) | `against` without the `_misplaced` call | failed | no MD0112 for HISAT2_BUILD with `gtf` and `fasta` swapped; across the registry MD0112 found nothing before the swap |
| 2026-11-18 | `test_gates.py` "a stub gate materialises every local input" (#542) | restored `gates.py` from HEAD | failed | no `stub-data/samplesheet.csv`; FASTQ pairs written for a samplesheet pipeline |
| 2026-11-18 | `test_said_against_measured.py` "a choice on a contradicted fact is flagged with both values" (#510) | `Pin.tier()` always tier 3 | failed | STAR at tier 3 on `read_length: 150, said` against 99 measured |
| 2026-11-18 | `test_changes.py` "the AI may not contradict what the data measured" (#510) | the MI0228 condition short-circuited | failed | the AI's 150 written over a measured 99 |

## Issue sweep, 2026-11-18 (#505, #467)

| date | guard | broke | result | message |
|---|---|---|---|---|
| 2026-11-18 | `test_rule.py` "a long sample name is cut to what a sample may carry" (#505) | the cut back at 256 | failed | a 240-character name kept whole |
| 2026-11-18 | `test_decisions.py` "the AI's choices come back as the AI's" (#505) | `from_goal` without `by` and `because` | failed | the AI's pin and setting came back as the person's |
| 2026-11-18 | `test_loop.py` "a session's turns run one at a time" (#505) | `run_turn` without the advisory lock | failed | the turn ran while the one before held the session |
| 2026-11-18 | `tests/golden/spine/main.nf` (#467) | `_default_entry` back to `[ [:], f ]` | failed | `test_matches_the_golden_file`: the default entry gives no id |
| 2026-11-18 | `test_keep_review.py` "the agent is told a reviewed step is reviewed" (#505) | `ai_unreviewed` back to "the AI chose here" | failed | `hisat2_align` still flagged after "Looks right" |
| 2026-11-18 | `test_tool_errors.py` "a key the model never named is the engine's error" (#505) | restored `tools.py` from HEAD | failed | `KeyError: pieces` came back to the model as a refusal |

## Walk defects, 2026-11-18 (#509, #535)

| date | guard | broke | result | message |
|---|---|---|---|---|
| 2026-11-18 | `test_fixes.py` "a file named as a reference is not a sample" and "a left-out sample's files say so" (#535) | restored `routes/data.py` from HEAD | failed | `recognised` is `None` for the reference; no `left_out` on the files |
- 2026-11-18, perf audit (#545): `test_a_build_loads_the_registry_once_per_registry_state` run against the
  committed `orchestrate.build` (`layers.load` on every build): failed. `test_a_build_from_the_cached_registry_is_the_build_from_a_fresh_one`
  failed before `prepared` existed and, once its digest check was added, against a `prepare` that pinned a
  wrong layer digest (the first version passed that mutant, as both builds share `prepare`). Both pass after.
- 2026-11-18, perf audit (#561): `test_reading_the_decisions_locks_nothing` run against the committed
  `decisions.py` (`_draft` with `FOR UPDATE` in `read`/`revision`): failed on the `FOR UPDATE` select.
  `test_reading_more_facts_sends_no_more_statements` against it: failed, 16 statements for 4 facts against
  13 for one. Both pass after.
- 2026-11-18, perf audit (#570): `test_a_rescan_reuses_what_unchanged_samples_measured` run against the
  committed `scan.py` (every sample measured on every scan): failed, `an unchanged sample was measured again`.
  `test_a_changed_registry_measures_every_sample_again` against a key without the registry digest: failed.
  Both pass after.
- 2026-11-18, perf audit (#565): `test_the_polled_run_views_do_not_replay_the_record` run against the
  committed `routes/runs.py` (`state_of` in the three routes): failed, `a polled view read the run's
  record`. `test_the_counts_kept_per_event_are_the_counts_of_the_tasks` against `_shifted` with its
  decrement removed: failed. `test_the_series_never_folds_the_event_stream`, repointed at
  `repository.events`, against a series route that called `projection.state_of`: failed. All pass after.
- 2026-11-18, perf audit (#566): `test_folding_one_task_is_folding_the_run` failed before `fold_task`
  existed, and against a `fold_task` that skipped its count shift. `test_ingest_reads_only_the_task_an_event_touches`
  run against the committed `projection.append` (`restored()` before each fold): failed, `ingest loaded every
  task of the run`. `test_a_broken_exporter_does_not_lose_the_terminal_event`, now with telemetry on, against
  an `append` that exported its task-less state: failed. All pass after.
- 2026-11-18, perf audit (#551): `test_a_turn_resolves_each_state_of_the_decisions_once` run against the
  committed `agent/read.py` (on `issue-sweep`): failed, `the resolve tool built the pipeline more than once`.
  Passes after.
- 2026-11-18, perf audit (#560): `test_the_data_routes_do_their_blocking_work_off_the_event_loop` run against
  the committed `routes/data.py` (on `issue-sweep`): failed, `inside_folder ran on the event loop`. Passes after.
- 2026-11-18, perf audit (#555): `test_an_openai_shaped_route_is_told_which_conversation_a_call_continues`
  and `test_a_scripted_transport_keeps_the_cache_key_it_was_sent` failed before `cache_key` existed.
  `test_every_call_of_a_session_names_the_same_conversation` against a loop that sent no key: failed.
  All pass after.
- 2026-11-18, perf audit (#561 part 3): `test_reads_in_one_request_decide_once_per_revision` failed before
  `remembered` existed. `test_every_http_request_has_its_own_memo` against `main` with the middleware's memo
  replaced by a `nullcontext`: failed. Both pass after.
- 2026-11-18, perf audit (#575): `test_declared_data_is_not_read_with_plain_safe_load` run against the
  committed sources: failed, six readers outside the allowlist. Passes after.
- 2026-11-18, perf audit (#576): `test_the_forging_list_costs_the_same_statements_however_many_forgings`
  run against the committed `summaries()`: failed, 13 statements for two forgings against 7 for one.
  `test_a_module_is_parsed_again_only_when_its_files_change` failed before `module_source` existed.
  Both pass after.
- 2026-11-18, perf audit (#577): `test_a_sync_of_an_unchanged_commit_reads_nothing_again` run against the
  committed `catalogue._sync`: failed, `an unchanged commit was read again`.
  `test_the_upstream_check_clones_each_pinned_commit_once` against the committed `check`: failed, 2 clones.
  Both pass after. The `quast` fixture in `test_forging_ai.py` added a module at an unchanged commit, which
  no upstream does; it syncs at `c2` now.
- 2026-11-19, perf audit (#546): `test_preparing_a_build_parses_each_module_once` run against the committed
  `conformance.py` and `orchestrate.py`: failed, `{3} == {1}`. Passes after.
- 2026-11-19, perf audit (#547): `test_compiling_materialises_the_pipeline_once` run against the committed
  `drafts.emitted`: failed, `(2, 1) == (1, 0)` (two materialisations, one throwaway dump). Passes after.
- 2026-11-19, perf audit (#549): `test_the_cli_build_loads_the_registry_once` run against the committed
  `cli/resolve_verbs.py`: failed, `3 == 1`. Passes after.
- 2026-11-19, perf audit (#552): `test_a_tool_call_that_names_no_step_reads_no_blueprint` run against the
  committed `loop._node_of`: failed, two statements. Passes after.
- 2026-11-19, perf audit (#554): `test_each_round_marks_where_the_next_one_can_read_from_the_cache` run
  against the committed `_cacheable`: failed, the tool result unmarked. Passes after.
- 2026-11-19, perf audit (#557): `test_a_passing_provider_failure_is_tried_again_and_each_try_recorded`
  failed before `_conversed` existed and against `TRIES = 1`. Passes after.
- 2026-11-19, perf audit (#562): `test_the_drafts_list_reads_each_kept_pipeline_once_per_keep` run against
  the committed `list_drafts`: failed, `a kept pipeline was parsed again unchanged`. Passes after.
- 2026-11-19, perf audit (#563): `test_a_measurers_test_names_are_read_once_per_registry_state` failed
  before `_tests_in` existed. Passes after.
- 2026-11-19, perf audit (#567): `test_a_page_of_events_is_read_as_a_page` run against the committed
  route: failed, 13 rows read for a page of 2. `test_the_console_tail_reads_only_the_end_of_the_log`
  against the committed `plain_tail`: failed, `the whole log was read`. Both pass after.
- 2026-11-19, perf audit (#568): `test_each_run_is_beaten_in_its_own_transaction` run against the
  committed `heartbeat_job`: failed, `[-1, -1] == [-1, 0]` (the first beat undone with the second).
  Passes after.
- 2026-11-19, perf audit (#571): `test_scan_of_many_samples_holds_one_samples_heads_at_a_time` is widened
  from a peak of 2 heads to at most `2 * AT_ONCE`: two samples are measured at once. It still fails on a
  scan that reads every head first (peak 60). Output identity was checked with `bench_scan_par.py`.
- 2026-11-19, perf audit (#572): `test_the_child_starts_without_pydantic` run against the committed
  `run.py`: failed, `True`. `test_the_child_writes_the_report_wire_writes` holds the stdlib report to
  `wire.Report.to_json` over 11 shapes, invalid ones included. All pass after.
- 2026-11-18, perf audit (#558): `test_a_long_conversation_sends_only_its_recent_turns` failed before
  `agent_history_turns` existed, and against a `conversation()` without its limit. Passes after.

## #535 minors, 2026-11-18

| date | guard | broke | result | message |
|---|---|---|---|---|
| 2026-11-18 | `test_roots.py` "a rule deciding several roles names them all" | restored `kinds.py` from HEAD | failed | only `trimming` named |
| 2026-11-18 | `Forge.test.tsx` "a refused command's error stays with its part" | restored `Inspector.tsx` from HEAD | failed | the error still shown on the next part |
| 2026-11-18 | `test_scan.py` "a change while the agent works is said after it" | restored `chat.py` from HEAD | failed | the reference added during a pending turn was never said |
| 2026-11-18 | `test_drafts.py` "a file kept by an older Mendel does not empty the list" (#507 follow-up) | restored `drafts.py` from HEAD | failed | `422`: MD0207 for the one version-9 file emptied the list |
- 2026-11-19, perf follow-ups (#590): `test_a_request_walks_the_layers_once_and_again_after_writing_its_own`
  failed before `registry.remembered` existed; it also checks the digest moves after an own-layer write
  inside the same request. `test_a_prepared_build_asks_git_only_what_can_change` failed on 5 git calls.
  Both pass after.
- 2026-11-19, perf follow-ups (#592): `test_the_polled_view_counts_the_files_where_they_are_kept` run against
  the committed `_view`: failed, `the file list was loaded`. Passes after.
- 2026-11-19, perf follow-ups (#593): `test_an_unchanged_run_answers_the_poll_with_not_modified` failed
  before the ETags (no `etag` header). `test_a_finished_process_is_reaped_without_anyone_waiting` run
  against the committed `_spawn`: failed, `returncode` stayed `None`. Both pass after.
- 2026-11-19, perf follow-ups (#593): `test_the_tail_reads_without_holding_a_thread` run against the committed
  socket: failed, `the socket read Redis in a thread`. Passes after.
- 2026-11-21, Forge home's *can't yet* (#534): `test_unreachable_wants.py` failed before the route (404);
  passes after. `CantYet.test.tsx` covers shown, chip searches, hidden.
- 2026-11-21, catalogue sync (#450): `test_the_history_is_read_without_rename_detection` failed before
  `--no-renames` (the `git log` carried rename detection). Passes after; on a fresh blobless clone of
  nf-core/modules the `git log` went from 82.1 s to 0.5 s with identical dates for 2,161 modules.
- 2026-11-20, the forge drafts `does:` (#500): `test_a_contracts_does_line_round_trips_through_items` and
  `test_contract_drafts_use_draft_v10` failed before the change (no `does` in the process item; prompt
  v9 without it). Both pass after.
- 2026-11-20, containers by digest (#308): `test_a_pinned_container_is_what_the_run_pulls` failed before
  `_container_scope` (no `container =` line); `test_a_pinned_container_agrees_with_the_tag_its_module_names`
  and `test_an_unpinned_container_warns_and_refuses_nothing` failed before the conformance change (MD0107
  on a pinned contract; no MD0113). The resolver tests failed before `comeni_vendor.images` existed. All
  pass after; the 51 slow gates pull by digest.
- 2026-11-20, STAR memory from the genome (#509): `test_star_runs_with_the_index_size_its_genome_measures_to`
  run against the committed engine and registry: failed, `--limitGenomeGenerateRAM 2047483648` absent (the
  label's request, clamped). `test_upgrade_says_how_many_decisions_replayed` failed with the directive
  widened in `needed()` only (`1 newly asked`), which found the pre-pass. Both pass after.
- 2026-11-20, STAR_ALIGN's memory (#601): `test_a_real_alignment_asks_for_what_its_genome_needs` run
  against the base engine and registry: failed, no `decided/star_align.memory.tsv` (the aligner kept its
  label). Passes after; `nextflow log` shows both STAR tasks asking 2 GB.
- 2026-11-20, litellm and `.env` (#602): `test_importing_litellm_after_comeni_ai_reads_no_dotenv` run
  against the committed `comeni_ai`: failed, the probe read `from-the-dotenv`. Passes after. Under full
  collection with a developer `.env`, `test_a_run_says_which_analysis_sent_it` and
  `test_no_token_says_why` failed (401, a token present) and pass after.
- 2026-12-03, the architecture model (spec 2026-12-03-architecture-as-code), `tests/repo/test_architecture_model.py`,
  each broken by hand, then `likec4 export json` and `pytest -m architecture`:
  `test_the_pure_packages_are_tagged_pure` failed with `#pure` removed from `packages/dag-core/architecture.c4`
  (`tagged #pure: [...]` without `dag-core`); `test_every_package_has_a_component` failed with
  `packages/wiener-core/architecture.c4` moved away (`packages with no architecture.c4: ['wiener-core']`);
  `test_every_compose_service_is_drawn_or_left_out` failed with `compose 'wiener-term'` removed from
  `architecture/containers.c4` (`Compose services not in architecture/containers.c4: ['wiener-term']`). All pass
  after restoring.
- 2026-12-03, generated architecture: `test_no_import_leaves_a_pure_package_for_an_impure_one` failed with a hand-added
  `comeni.mendel.mendel_resolver -[imports]-> comeni.mendel.mendel_api` in `architecture/generated/imports.c4`
  (`pure packages importing impure ones: [...]`), and `tools/generate_architecture.py --check`
  (`test_the_generated_architecture_is_fresh`) failed on the same edit (`imports.c4 disagrees with the code`).
  Both pass after regenerating.
- 2026-12-03, `likec4 validate` as the rename guard: renaming `mendel_resolver` to `rules_engine` in
  `packages/mendel-resolver/architecture.c4` failed validation (`architecture/generated/imports.c4 Line 9: Could not
  resolve reference to Referenceable named 'mendel_resolver'`, and the story view naming it); valid again after the
  revert.
- 2026-12-03, C4 levels (plan 2026-12-03-architecture-c4-levels): `test_no_component_of_a_pure_package_uses_an_impure_one`
  failed with a hand-added `comeni.lib.mendel_resolver.rules -[uses]-> comeni.lib.comeni_ai.access` in
  `architecture/generated/uses.c4` (`pure components using impure ones: [...]`), and passes after regenerating.
  `test_a_likec4_keyword_is_refused_as_a_key` was written after `likec4 validate` refused wiener-core's component
  key `views` (a LikeC4 keyword); it failed before `RESERVED` existed and passes after.
- 2026-12-03, C4 levels: `test_every_via_names_a_real_call_site` failed with the drafts arrow's `via` changed to
  `mendel_api.services.drafts:keep_draft` (`via naming nothing: ['comeni.mendel.api -> comeni.drafts: …']`), and
  passes with `keep`. Before levels 1 and 2 were rewritten it listed 29 arrows with no `via`.
- 2026-12-04, C4 levels review fixes: `test_a_parenthesised_import_of_a_root_is_followed` failed with the
  multi-line branch in `archmodel/uses.py` switched off and passes with it; `test_an_import_of_a_package_root_
  reaches_the_defining_component` failed before root re-exports were followed (`import dag_core` from
  `wiener_api.routes.runs` drew no arrow). `test_each_runs_entry_is_its_services_compose_command` failed with the
  intake's entry set back to `wiener_api.routes.ingest:create_ingest_app` (Compose runs
  `wiener_api.main:create_ingest_app`) and passes with the Compose form.
- 2026-12-05, closing the `via` guard's gaps: with a hand-drawn `comeni.mendel.api -[uses]-> github` added,
  `test_generated_kinds_join_only_what_the_generator_joins` failed (`arrows using a generated kind between the wrong
  elements`); with `comeni.mendel -> github` (drawn from the group), `test_every_via_names_a_real_call_site` failed
  (`arrows with no via`); with `via 'frontend/src/api'` (a folder), it failed (`via naming nothing`). All pass restored.
- 2026-12-05, readable C4 views (plan 2026-12-05-architecture-c4-readability):
  `test_every_package_says_which_part_of_comeni_it_belongs_to` failed with `part:` removed from comeni-vendor's
  `architecture.yml` (`assert ['comeni-vendor'] == []`), and passes restored.
  `test_every_glance_arrow_is_backed_by_the_code` failed with an invented `glance.mendel.inspect -[glance]->
  glance.wiener.recorder` (`comeni.lib.comeni_inspect imports nothing of comeni.lib.wiener_core`), and with the
  registry arrow's via changed to `mendel_resolver.layers:loaded` (`via naming nothing`); passes restored.
  `test_the_containers_overview_stays_small` failed with `nfcore` added to the overview (`17 boxes: [...]`), and
  passes restored (16).
  `test_a_label_reads_the_same_whatever_order_the_names_came_in` failed under 2 of 6 `PYTHONHASHSEED` values with
  the exact-name tie-break removed from `archmodel.uses.label` (`State`/`state` swapped; found when
  `generated/uses.c4` came out different on a second run), and passes under all with it.
  Task 5: `test_a_components_view_shows_what_its_container_runs` (rewritten: no container box; a 'What it starts'
  group holding only components the container runs) failed against the previous generator (`include
  comeni.mendel.ai_worker` present), and passes with the boundary layout. `test_code_elements_take_their_components_part_colour`
  failed before `code.py` styled elements (`assert 0 == 2`), and passes. `test_optional_and_development_only_services_sit_in_their_own_boxes`
  failed before `deployment.render` grouped services (no `telemetry = zone`), and passes.
  #627: `test_one_container_in_several_services_is_titled_by_each_service` failed before `deployment.render`
  titled shared instances (no `instanceOf comeni.telemetry 'grafana'`), and passes.
  `test_a_view_draws_no_arrows_into_the_packages_around_it` failed against the generator that drew quiet
  boundary arrows (`'color muted' in block`), and passes with `_apart` excluding them.
- 2026-12-05, pegi3s as a real catalogue source (#65): `test_forging_a_pegi3s_tool_is_refused_with_its_reason`
  failed with the `SHIPS_MODULE` check in `forging.start` disabled (`201 == 409`: an adaptation of `pegi3s/mafft`
  was started that no step could finish, having no `main.nf`), and passes restored.
- 2026-12-06, the Console in production (#609): `test_production_runs_every_service_nginx_proxies_to` failed with
  `wiener-term` put behind a profile in `docker-compose.prod.yml` (`proxied to, not run in production:
  {'wiener-term'}`), and passes with the overlay as it is. #609's premise was wrong: the production overlay already
  keeps `wiener-term` from the base file; the test now holds that.
- 2026-12-06, dead-code pass (#623): `test_a27_a_config_process_block_cannot_be_broken_out_of` rewritten to drive
  `emit._process_scope`; it failed against the emitter writing `withName: {step.process}` raw (`DID NOT RAISE
  ValueError`), and passes with every site going through `_render_process_name`.
| 2026-12-06 | `norule.test.ts` "invariant 15 … offers no control that takes a filesystem path", narrowed (#515, operator): a file input is no longer an offence, a path-asking control still is | `Samples.tsx` given `placeholder="path to the condition file"` | failed | `analysis/data/Samples.tsx: a control asking for a path` |
| 2026-12-06 | `test_standard.py` "a checksum mismatch deletes the file and fails the set" (#514, audit D4) | the sha256 comparison in `standard.download` disabled (`if False and …`) | failed | `DID NOT RAISE Failed`: a tampered annotation was unpacked and the set read as ready |
| 2026-12-06 | `test_standard.py` "the reference folder is not a folder to tick" (#514) | the tree and folder routes given `settings.data_roots` instead of `person_roots` | failed | the reference folder listed among the folders a person ticks |
| 2026-12-06 | `test_aws_batch_runner.py` "a launched batch run leaves no secret in its folder" and "the executor facts … never the secret" (#618, audit D3) | `AwsBatchRunner.site_config` given a `secretKey = …` line | failed | the secret found in the run's `site.config` |
| 2026-12-07 | `test_azure_batch_runner.py` "the executor is named in site_config … no key" and "a launched azure run … leaves no key" (#618, audit D3) | `AzureBatchRunner.site_config` given an `accountKey = …` line | failed | the Batch account key found in the run's `site.config` |
| 2026-12-07 | `test_ssh_runner.py` "wrap sends nextflow … no key" and "a launched ssh run … key in its environment only" (#618, audit D3) | `SshRunner.wrap` writing `"key": <private key>` into `ssh-session.json` | failed | the private key found in the run's folder |
| 2026-12-07 | `test_sources.py` "a local run reading a source gets its keys in the environment only" (#516, audit D3) | the launcher writing `source_environment` into `site.config` | failed | the S3 source's secret found in the run's `site.config` |
| 2026-12-07 | `tests/guards/test_input_form_branches.py` "nothing outside the strategies compares the input form" (#648) | written before `inputs.py`, against the nine `input_form is` branches in `emit.py`, `gates.py`, `readme.py` and `bundle.py` | failed | `Left contains 9 more items, first extra item: mendel-api/src/mendel_api/services/bundle.py:95`; passes once each asks `inputs.form_of` |
| 2026-12-07 | `tests/guards/test_input_form_branches.py`, `bindings.py` taken off its allow-list (#649) | the guard run against `bind` still comparing `input_form` twice | failed | `Left contains 2 more items, first extra item: mendel-api/src/mendel_api/services/data/bindings.py:83`; passes once `bind` asks `BINDINGS` |
| 2026-12-07 | `test_emit.py` "a saved direct pipeline emits exactly what it did" (#650) | `DirectInput.stub_param` changed to `stub-data/*_R{1,2}.fq.gz` | failed | the `nextflow.config` diff names `+ *_R{1,2}.fq.gz"`; `tests/golden/spine-direct/` is the spine golden as it stood before #650 |
| 2026-12-07 | `test_bindings.py` "a sheet's pairs channel refuses single-end samples" (#650) | written before `RowBinding` refused a lone file | failed | `a lone file in a pair channel was bound`; passes with `_lone` shared by both bindings |
| 2026-12-07 | `test_sources.py` "a launched run reads cloud cells through links and no keys" (#651, audit D3) | the launcher giving Nextflow every named source's keys (`read` = all cloud URIs' sources) instead of a pattern's only | failed | `assert 'AWS_SECRET_ACCESS_KEY' not in {… 'AWS_SECRET_ACCESS_KEY': 'wJalr…'}` |
| 2026-12-07 | `test_object_store.py` "a signed url lasts only its time to live" [azure, against Azurite] (#651) | — (behaviour test) | — | a 1 s SAS fetched after 2.5 s answers 403; S3 links carry `X-Amz-Expires=604800` once the client signs with v4 (it signed v2 before, which the test caught) |
| 2026-12-07 | `test_ssh_runner.py` "a cluster reads a sheet's cloud cells through links" and "a launched cloud run on a cluster sends no cloud key" (#652, audit D3) | `SshRunner.cloud_input` returning the bare URI, and its environment given an `AWS_SECRET_ACCESS_KEY` | failed | `assert (0 == 2)` links in the sheet; `{'AWS_SECRET_…', 'COMENI_SSH_KEY'} == {'COMENI_SSH_KEY'}` |
| 2026-12-08 | `test_loop.py` "a read_facts result reaches the database without its view" (step 2 of the agent rework: facts derived, never logged) | the builder's sink built without `kept=stored` | failed | the `read_facts` result stored with its `facts` view in `agent_event.body`; passes with sample-carrying views kept as stubs |
| 2026-12-08 | `test_egress.py` free-text list: `("RepliedView", "message")` removed (step 2: the answer is plain text, no `reply` tool) | — (the view and its kind deleted with the tool) | — | the literal list shrinks by one; no new string crosses a door |
| 2026-12-08 | `test_models.py` table and column lists: `agent_event` argued and added, `pipeline_authoring_turn.blocks` removed (step 2) | — (the guard fails until a new table is argued) | failed first | `Extra items in the left set: 'agent_event'`; passes with the argument written beside it |
| 2026-12-10 | `test_conversation.py` "the service imports nothing of the builder" (forge plan, slice 0) | `from mendel_api.agent.builder import BUILDER` added to `agent/conversation.py` | failed | the import found and named; passes once removed |
| 2026-12-10 | `test_models.py` table and column lists: `agent_conversation` argued and added, `pipeline_authoring_turn` renamed `agent_turn`, `session.mode` moved to the conversation (forge plan, slice 0) | — (the guard fails until a new table is argued) | failed first | the new table and renamed columns reported; passes with the argument written beside them |
| 2026-12-10 | `test_models.py` column list: `agent_conversation.event_seq` argued and added (final review of the agent rework) | — (the guard fails until a new column is argued) | failed first | `event_seq` reported; passes with the argument beside it |
| 2026-12-10 | `test_models.py` column list: `agent_conversation.turn_seq` argued and added (final review, minor 5) | — (the guard fails until a new column is argued) | failed first | `turn_seq` reported; passes with the argument beside it |
| 2026-12-10 | `test_models.py` table list: the five `forge_proposal*` tables argued and added (forge plan, slice 2a) | — (the guard fails until a new table is argued) | failed first | `Extra items in the left set: 'forge_proposal_revision'`; passes with the argument beside it |
| 2026-12-10 | `test_models.py` table list: the old forge tables (adaptation, item, revision, review, step, message) removed at the cut-over (forge plan, slice 2a) | — (the guard lists exactly the models' tables) | failed first | `Extra items in the right set` naming them; passes once removed |
| 2026-12-10 | `test_egress.py` free-text list and forge door: `forge_drafting` (ForgeRequest) replaced by `forge_agent` (ForgeAgentRequest), its free-text fields listed one by one (forge plan, slice 3) | — (the guard fails until each new string field is listed) | failed first | the new `ForgeFile`, `ForgeItemLine`, `ProposalStateView`… fields reported; passes with each listed and argued; "only the builder's door reaches a sample" still holds |
| 2026-12-13 | `test_egress.py` and `tests/support/egress.py`: the `forge_sample` door (ForgeSampleRequest) added to `FORGE_DOORS`; `SampleHeadView.head` counted in `SAMPLE_FIELDS` (a person's file's start, by fingerprint, chosen by them, read in place); `ForgeSampleToolResult` free text listed; `test_only_the_agent_door_can_reach_a_sample` now `{"builder_agent", "forge_sample"}`; new `test_the_forge_agent_door_refuses_a_samples_head`; `test_the_forge_door_carries_no_lab_data` walks what `forge_agent` reaches (#524, slice 4) | — (each guard fails until the door, field and set are declared together) | failed first | 5 failed with the sets updated and no door (`forge_sample` not in PAYLOADS; the head refused nowhere); then 4 (bare-str `kind`/`origin`, unlisted `refusal`, the module-wide walk); all pass once declared with marks |
| 2026-12-13 | `test_mount.py` path bodies: `POST /api/forge/proposals/{proposal_id}/samples` `path` allowed — a file of a person's own, chosen to draft a measuring piece from, checked against the data roots (`MF0542`) and read in place, never copied (the operator's decision, 2026-12-13; #524 slice 4). Public samples are fetched from an `https://` address, never uploaded, so no body carries a file | — (the guard fails on any body naming a path) | failed first | `a request body takes a filesystem path: ['POST /api/forge/proposals/{proposal_id}/samples (application/json) path']`; passes with the entry argued; the first draft's base64 upload of a public file replaced by a URL |
| 2026-12-13 | `test_forge_agent.py::test_the_agent_reads_a_persons_sample_through_the_forge_sample_door`: the stored `read_sample` result is a stub (no view), so a file's start is never logged in `agent_event`; the live turn still reads it through `forge_sample` (#524 slice 4; found on the walk) | `kept=lambda event: event` on the forge kind | failed first | `AssertionError: a file's start is never logged` (the head stored whole); passes with `forge.stored` keeping a sample view as its tool and outcome |
| 2026-12-15 | `test_proposal_tests_and_publishing.py::test_publishing_after_the_assistant_read_an_own_file_asks_a_person_to_confirm`: once the conversation read a person's own file (`samples.read_own`), publishing is refused (`MF0543`) in the API and again in the worker until a person confirms none of their data is in the change; the pull request names who confirmed (#524 slice 4, the operator's decision) | `_own_data` made a no-op (`if False and …`) | failed first | `Failed: DID NOT RAISE Refused`; passes with the check restored |
| 2026-12-15 | `tests/repo/test_served_surface.py::test_the_served_surface_is_unchanged`: the composed app serves exactly the recorded routes (read from its OpenAPI document), the `/api/mcp` mount, and each worker's jobs, so moving the agent into `mendel-agent` cannot drop one (#660) | the forge proposal router's `include_router` replaced by `pass` | failed first | `AssertionError` on the surface (the proposal routes missing); passes with the line restored |
| 2026-12-15 | `tests/guards/test_agent_boundary.py::test_mendel_api_never_imports_the_agent`: no module under `packages/mendel-api/src` imports `mendel_agent`, at module level or nested in a function; the rest of Mendel reaches the agent only through `mendel_api.agent_hook` (#660) | `import mendel_agent` added inside a function in `mendel_api/services/session.py` | failed first | `mendel-api imports mendel-agent: packages/mendel-api/src/mendel_api/services/session.py:71`; passes with the import removed |
| 2026-12-15 | `test_piece_fingerprints.py::test_a_changed_piece_is_left_out_in_require_mode`: before a registry piece runs on the server, its folder is checked against the signed manifest of the release in use; under `MENDEL_REGISTRY_SIGNATURES=require` a piece whose files changed after signing is left out of `usable_pieces` (#661) | the digest comparison in `measurers._unsigned` removed | failed first | the changed `fastq` format stayed usable (and the warn test saw no log); passes with the comparison restored |
| 2026-12-18 | `tests/repo/test_compose.py::test_prod_requires_signed_registry_code_whatever_dotenv_says`: production pins `MENDEL_REGISTRY_SIGNATURES=require` on api, mendel-worker and ai-worker, so a `.env` saying `warn` cannot run unsigned registry code in production (#661) | the api's pin turned back into `${MENDEL_REGISTRY_SIGNATURES:-require}` | failed first | `api` resolved to `warn` with `.env` saying so; passes with the pin restored |
| 2026-12-18 | `test_registry_trust.py::test_a_verifier_that_cannot_start_is_untrusted_never_a_crash`: any failure to run Sigstore's check (no network, no writable cache) is recorded as untrusted with its reason, never raised out of `follow` (#661; found on the dev stack) | — (the handler caught only Sigstore's own errors) | failed first | `PermissionError: [Errno 13] Permission denied: '/.cache'` escaped; passes once any failure becomes `Untrusted` |
| 2026-12-19 | `test_purity.py::test_pure_packages_import_nothing_impure` (`comeni_core/zipstream.py`) | the module added before its imports were argued for | failed in `make guards` | `imports io`, `imports zipfile`, `not on this package's allowlist`; both added with the reason, passed |
| 2026-12-20 | `test_identity.py::test_every_field_counts` (contract `support.contracts.every_field_counts`): every field of a main object changes its identity, or is listed in `not_identity` with a reason (audit 3) | `note` left out of what `Identified.identity` hashes | failed first | `Uncounted: Thing.note changed and the identity did not`; passes restored |
| 2026-12-20 | `test_one_pipeline.py` (22 tests over `support.goals.GOALS`): what the engine built is what is shown, saved, compiled and reopened (audit 1) | `drafts._build_of` made to resolve the drawing again, as 0.0.4 did | failed first, every goal and every lost-value test | the saved file differs from the build; passes with the stored build read |
| 2026-12-20 | `test_altered.py`: a workflow, config or tool file that is not the one the pipeline was saved with is refused on arrival and does not start (audit 3, I4) | the comparison in `artifacts.run_identity` made `if False` | failed first, 4 tests | altered files were stored with status 201; passes restored |
| 2026-12-20 | `test_what_runs.py::test_every_change_that_runs_differently_is_seen`: every field whose change alters the emitted bytes is named when a file is opened (audit 3, I2) | 0.0.4's comparison; then, found by the test, `facts` skipped at every depth and both files sorted by name | failed first each time | 51, 11 and 1 silent fields; none with the bytes compared in the saved order |
| 2026-12-20 | `test_data_identity.py`: labels stay with files, links keep their names, changed files are not sent, no unsafe name leaves (audits 2 and 3: D2, D3, D5, I1) | 0.0.4's code, reproduced by the audit's probes before this test was written | behaviour seen, test not run on it | *control* on the treated sample; `L7_0001` for `patientA`; a changed file in the run's parameters; `S1$(id -u)` in the samplesheet |
| 2026-12-20 | `test_one_maker.py::test_each_main_object_is_made_in_one_place` | a `Dataset(...)` added to `routes/data.py` | failed first | `{'Dataset': ['mendel-api/src/mendel_api/routes/data.py']}`; passes without it |
| 2026-12-20 | `test_destinations.py`: each cell a task reads holds its own sample's bytes, at this machine, AWS, Azure and a cluster through the real rsync (audit 2: D1, D9) | every sample given one folder; then files copied to their folder rather than their place | failed first, 5 and 2 tests | two samples read one file; a saved direct pipeline found none of its pairs on a cluster |
| 2026-12-20 | `test_run_ends.py`: a failed upload, a changed file, a dead head, a lost or half copy each read as what they are (audit 2: D3, D6, D8, D11) | 0.0.4's launcher and session, reproduced by the audit's probes before this test was written; D11 by reading the code | behaviour seen, test not run on it | *queued* after a failed upload; *succeeded* with no results |
| 2026-12-20 | `test_one_drawing.py`: Build, the run and the report draw the same wires, a join's included (audit 1, P8) | `wiring.sources` made to read `source` alone, as every drawing did in 0.0.4 | failed first | the wire from HISAT2 to the sort missing; passes with both halves read |
| 2026-12-20 | `test_questions.py::test_a_fact_nobody_knows_is_a_question`, `test_one_pipeline.py::test_the_agent_is_told_a_fact_nobody_knows_and_asked_to_ask_it` (audit 1, P3) | `open_questions` made to skip fact decisions, as every list did in 0.0.4 | failed first, both | strandedness unknown, and no list said so; passes restored |
| 2026-12-20 | `test_one_fact.py::test_a_measured_value_has_one_class` (audit 3, I7) | a class `Again` with `measurement` and `value` added to `mendel_api/services` | failed first | `{'Again': 'mendel-api/src/mendel_api/services/summary_probe.py'}`; passes without it |
| 2026-12-22 | `test_seed_demo.py::test_every_seed_request_matches_the_api`: each request the demo seed sends is checked against the real routes, not a fake (audit 4, X1) | the seed made to send `graph` in its import body again | failed first | `POST /api/pipeline/drafts/import refuses the body`; the old seed failed on `POST /pipeline/drafts`; passes restored |
| 2026-12-22 | `test_seed_demo.py::test_the_checker_sees_routes`: the request checker finds the served routes and refuses a missing one (audit 4, X1) | the checker made to return when no route answers | failed first | passes restored |
| 2026-12-22 | `frontend/src/format.guard.test.ts`: sizes and times are formatted only by `format.ts`; no other formatter and no unit typed after a computed number (audit 4, X13) | a `size()` formatter added back to `Files.tsx` | failed first: listed `Files.tsx`, `Start.tsx`, `values.ts`, `Overview.tsx`, `RunOn.tsx`, `Send.tsx`, `units.ts`, `Machine.tsx`, `Runners.tsx`, `states.tsx` | passes with one formatter |
| 2026-12-22 | `test_one_inspect_launcher.py`: only `comeni_inspect.launch` starts the inspection child; the forge, the API and the harness do not call `subprocess.run` for it (audit 4, X3) | the three callers as they were | failed first: listed `mendel_api/services/inspect.py` and `mendel_forge/workshop/prove.py`, then the harness | passes with one launcher |
| 2026-12-22 | `test_launch.py::test_a_killed_child_is_unreadable`, `test_empty_stdout_is_unreadable`, `test_workshop_prove.py::test_a_crashed_inspection_is_not_a_read` (audit 4, X3) | the launcher made to ignore the exit code and read empty output as `{}`, as the forge did | failed first, all three | a killed or empty inspection counted as a read; passes restored |
| 2026-12-22 | `test_one_file_rule.py`: only `placement` and the stores that speak a scheme spell `s3://`, `az://` or `file://`; the launcher has no path rule of its own (audit 4, X5) | `LEGACY = ("s3://", "az://")` added to the launcher | failed first, naming `launcher.py` | passes restored; `test_file_at.py` pins `file:///data/a.fq` placed as `/data/a.fq` |
| 2026-12-22 | `test_param_shapes.py`: a staged or pattern parameter is read only through `comeni_core.data.params` (audit 4, X17) | `v.get("stage")` added back to the launcher | failed first; before the fix it listed 11 sites in placement, the launcher and the bindings | passes restored |
| 2026-12-22 | `test_one_admission.py`: submit, preview and launch call no check of their own; each admits through `services.admission` (audit 4, X18) | `paths_outside` called in `submit` again | failed first; before the fix it listed the inline checks in all three | passes restored; `test_admission.py` pins one code for one value at all three |
| 2026-12-22 | `StepCard.standing.test.tsx`: a value the person may leave is on the card once, where the totals count it; `test_standing.py` pins the server's one rule (audit 4, X12) | the card's old grouping (settled = not open and not measured) put back | failed first | passes with the served groups |
| 2026-12-22 | `test_no_type_id_suffix.py`: no type is guessed from its id's last word or singled out by name; `Vocabulary.types_named` reads declared extensions (audit 4, X4) | the reference picker, kinds and route as they were | failed first, 7 sites | passes; `test_reference_candidates.py` offers `.gff3` once registry v0.9.3 declares extensions (strict xfail until then) |
| 2026-12-22 | `test_no_raw_build.py`: the agent writes no attribute `build`, spreads no `**x.build`, calls no `x.build.get`; nobody reads a scan's state or a drawing's nodes by key (audit 4, X17) | `view.py` and `edits.py` as they were | failed first: `view.py:59`, `edits.py:73` | passes restored; `test_builds_typed.py` pins `place` under the lock |
| 2026-12-22 | `test_one_outputs_layout.py`: only `comeni_core.artifact.outputs` spells `decided/`, `comeni/measure/` or `.measured.json`, and nobody splits a rule by `:` (audit 4, P3-1 #6) | the report's `MEASURER_PREFIX` written out again | failed first; before the fix it listed 14 sites in five packages | passes restored; the example's `main.nf` is byte-identical |
| 2026-12-22 | `test_wiener_prefixes.py`: every Wiener route prefix reaches Wiener through nginx and Vite (audit 4, X20) | a made-up `/api/labs` Wiener prefix | failed first | passes; `/api/health` is a named exception (Mendel's through the proxy) |
| 2026-12-22 | `test_compose.py::test_every_mendel_service_requires_signatures_in_prod` (audit 4, X20) | `ai-worker`'s production pin removed, with `MENDEL_REGISTRY_SIGNATURES=warn` in the environment | failed first | passes restored |
| 2026-12-22 | `test_ci_calls_make.py`: the pull-request check runs `make check` and copies none of its steps; every package is built (audit 4, X20) | the workflow as it was | failed first: hand steps, a 3-of-15 build list | passes |
| 2026-12-22 | `test_nextflow_pins.py`: the Dockerfile, the download's image and CI's installs all run `NEXTFLOW_RUN` (audit 4, X20) | the workflow as it was | failed first: CI installed no pinned version | passes |
| 2026-12-22 | `test_phase_from_the_fold.py`: only the projection writes a run's phase, from the fold (audit 4, X6) | the worker and launcher as they were | failed first: `worker.py:94`, `launcher.py:372` | passes; `test_lost.py` and `test_lost_runs.py` pin lost, launching, recovery and one export |
| 2026-12-22 | `test_one_goal_list.py`: the goal's `when` facts are named once, in `goal/premise.py` (audit 4, X16) | the literal put back in `rules/format.py` | failed first; before the fix it named `when.py`, `format.py`, `premises.py` | passes restored |
| 2026-12-22 | `test_one_fact_kind.py`: nothing outside the fact-kind classes names a `MeasurementKind` member or compares a kind's value (audit 4, X15) | `ORDERED` put back in `cases.py` | failed first; before the fix it listed 32 sites in 13 modules | passes restored; one named exception, the layers' join check |
| 2026-12-22 | `test_one_condition_parser.py`: nothing outside `logic/condition.py` reads a `when` raw (operators, `in`/`not` keys, `absent`/`present` words) (audit 4, X2) | run on the code before plan 1 Task 5, in a throwaway worktree | failed first: 16 readers in 8 modules (`when.py`, `format.py`, `validate.py`, `cases.py`, `at_run.py`, `contract.py`, `constraints.py`, `materialise.py`) | passes; on the branch it also caught `materialise._fact_cases` still reading a parsed condition as a dict, which no test saw |
| 2026-12-22 | `test_one_port_fill.py`: whether an output fills an input is asked of `fills` or `Alternative.accepts`, never compared by hand (audit 4, X16) | run on the branch before the change | failed first: 12 hand-written copies in `registry.py`, `candidates.py`, `registry_choices.py`, `compatibility.py`, `resolve.py` (3), `router.py` (4), `validate.py` | passes; one named exception, `router.raise_to`, compares two states' strength. Widened after the plan 1 review: it missed `a.states <= source[3]` twice in `resolve.py` (a states field on one side only); with the wider rule it listed both, now fixed |
| 2026-12-22 | `test_one_emission.py`: `main.nf` and `nextflow.config` are named only in `comeni_core.artifact.bundle`, and only `mendel_compiler.emission` calls `emit_config` (audit 4, X16) | run on the branch before the change | failed first: 9 writers naming the files or calling both emitters (`gates.py` ×2, `drafts.py` ×2, `imported.py`, `bundle.py`, `artifact_verbs.py`, `report.py`, `resolve_verbs.py`), plus `pipeline_file.EMITTED_FILES`, the gate commands and Wiener's config path | passes; 5 named exceptions read a vendored module's own `main.nf` |
| 2026-12-22 | `test_one_route.py`: what a route can do is asked of `route(via)`, never by comparing `via` to a member (audit 4, X15) | run on the branch before the change | failed first: comparisons in `contract.py`, `pipeline.py` (3), `materialise.py`, `conformance.py` (2), resolver `at_run.py`, and `emit.py`'s `_meta_injection`, `_check_measuring` and its MD0330 test | passes; two named exceptions, `_ext_scope` and `_directive_scope`, gather their own route's settings |
| 2026-12-23 | `test_one_ended_set.py`: which run phases have ended is said once, by `RunPhase.ended` (audit 4, X7) | `TERMINAL = {"succeeded", "failed", "cancelled", "lost"}` appended to `verbs.py` | failed first on the branch: 7 copies (`runs.py`, `repository.py`, `deletion.py`, `telemetry.py`, `verbs.py`, `retention.py`, spelled `.value`), and again on the deliberate break | passes; two named exceptions in packages that do not depend on wiener-core |
| 2026-12-23 | `test_runner_kinds.py`: no Wiener code outside `runners/` compares a runner kind or asks `isinstance` of a runner, and the browser compares no runner kind or `"local"` (audit 4, X15) | `remote=runner.kind != "local"` put back in `routes/runners.py` | browser half failed first, as written before its fix: `RunOn.tsx` ×7, `RunPage.tsx` ×8, `runners.ts` ×2, `Runners.tsx`. The Python half was written after its fix, so it was seen to fail only on the deliberate break | passes |
| 2026-12-23 | `test_runner_kinds.py`, widened to source kinds (`s3`, `azure`) and to the runner modules themselves (audit 4, X15) | an `if s.kind == "azure"` branch appended to `runners/local.py` | written after the fix it guards, so not seen to fail on the old code; failed on the deliberate break | passes |
| 2026-12-23 | `test_change_kinds.py`: no mendel-api module but `change_kinds.py` compares a change's kind (audit 4, X9) | an `if change.kind == "units"` appended to `changes.py` | written after the fix; its check run on the old `changes.py` (from git) found 54 comparisons; failed on the deliberate break | passes |
| 2026-12-23 | `test_sample_views.py`: no module names a sample view's kind by hand; views carrying data are found by their marks (`kinds_carrying`) (audit 4, X10) | — | written after the fix; its pattern matches the two hand-written checks in the old `forge.py` (from git) | passes |
| 2026-12-23 | `test_dialects.py`: only `comeni_ai.dialects` matches a model id's prefix (audit 4, X15, X16) | — | written after the fix; its check run on the old `client.py` and `formats.py` (from git) found `client.py:263,507,509,539,591` and `formats.py:97` | passes |
| 2026-12-25 | `test_providers.py`: no module but `providers.py` compares a provider id, and the browser compares none (audit 4, X15) | — | written after the fix; its patterns match the old files (from git): `probe.py` ×3, `model_setup.py` ×3, `settings_actions.py` ×1 (after widening the Python pattern to `.get("provider") ==`), `ConnectionSetup.tsx` ×6, `ModelConnections.tsx` ×1 | passes |
| 2026-12-25 | `test_forge_kinds.py`: no forge or forge-service module asks a piece's kind or reads `data.get("by")` by hand, outside the kinds, their proofs and CLI shapes (audit 4, X15) | an `if args.kind == "codec"` appended to `workshop/cli.py` | written after the fix; its check run on the old files (from git) found `prove.py` ×3, `cli.py` ×3, `service.py` ×4, `work.py` ×1; on the branch it also found three in `services/forge/proposals.py`, now fixed; failed on the deliberate break | passes |
| 2026-12-25 | `test_rule_shapes.py`: `constraints.py` compares no `GroupKind`, and the Step tab and canvas compare no rule kind (audit 4, X19) | — | written after the fix; its patterns match the old files (from git): `constraints.py` ×5, `OptionalInputs.tsx` ×8, `LivingCanvas.tsx` ×3 | passes |
| 2026-12-25 | `test_browser_reads_kinds.py`: the browser keeps no table of, and compares no id of, run phases, runners, cloud sources, providers or output kinds (audit 4, X7–X19) | `const X = { awsbatch: "AWS Batch", ssh: "SSH" }` planted in a scratch module | written at the end of plan 2; run on the browser before plan 2 (commit `0da4a5e2`) it finds 44 hits in 14 files; failed on the planted table | passes; four named exceptions (a gate's states, a step's states, task counts). Rebuilt after the plan 2 review: it was too narrow; it now scans whole files and holds eight planted shapes; on the browser before plan 2 it finds 79 hits in 17 files |
| 2026-12-26 | `test_one_builder.py`: no package makes a pipeline from a drawing (`support.drawn`, `from_drawing(`, …), and a draft's build is only the stored one (audit 1, task 13) | `def _old(graph): return from_drawing(graph)` appended to `services/drafts.py` | row added at the whole-branch review, which found it missing; seen to fail on the planted call | passes |
| 2026-12-28 | `tests/repo/test_nextflow_in_ci.py`: every lane that runs `make check` installs Nextflow first and sets `COMENI_REQUIRE_NEXTFLOW=1`, and that switch turns a skip for want of Nextflow into a failure (audit 5, item 3) | the workflows as they were (install after `make check` in `ci.yml`, none in `release.yml`); the hook run with Nextflow off the `PATH` | failed: `.github/workflows/ci.yml:check runs make check without Nextflow`; with `PATH` stripped, `test_gates.py`'s skip became `COMENI_REQUIRE_NEXTFLOW=1, and this test skipped: … nextflow not installed` | passes; the hook's wiring itself has no `pytester` test (deferred minor) |
| 2026-12-28 | `tests/artifact/test_upgrade.py::test_the_chain_reaches_the_current_version`: one upgrade step per schema version from 10, each with an old-version fixture (audit 5, plan B) | `UPGRADES = ()` in `comeni_core/artifact/upgrade.py` | failed: `assert [] == [10]` | passes |
| 2026-12-28 | `tests/artifact/test_upgrade.py::test_no_fixture_is_named_for_a_schema_version` (audit 5, plan B) | an empty `tests/fixtures/pipeline-v12/` | failed | passes |
| 2026-12-28 | `tests/emit/test_runtime_profiles.py`: every container runtime and every executor profile a place names is a profile the emitted `nextflow.config` declares, read by `bundle.declared_profiles` (audit 5, plan C) | the emitter before `RUNTIME_SCOPE` (docker and singularity only) | failed: `Extra items in the left set: 'apptainer'` | passes |
| 2026-12-28 | `packages/mendel-agent/tests/test_turn_changes.py::test_every_column_of_an_undoable_decision_is_carried_or_named_provenance` (audit 5, item "undo drops states_order") | `_FIELDS["want"]` without `states_order`, as it was | failed: `want … Extra items in the left set: 'states_order'` | passes |
| 2026-12-28 | `tests/repo/test_backup_stop.py`: before a pre-upgrade backup every Compose service but the database is stopped, read from Compose, and the Makefile names no services to stop | the Makefile's hand-kept `WRITERS` list, and a `backup.py` with no `stop_writers` | failed (both tests) | passes |
| 2026-12-28 | `tests/repo/test_nextflow_in_ci.py::test_the_hook_turns_a_real_skip_into_a_failure`: the `COMENI_REQUIRE_NEXTFLOW` hook's wiring, on a real pytest run | `report.outcome = "failed"` replaced with `pass` in `tests/support/pytest_bootstrap.py` | failed | passes |
| 2026-12-29 | `tests/repo/test_release_bundle.py::test_no_volume_or_network_carries_a_fixed_name` and the fixed-name refusal in `tools/release_smoke.sh`: a release bundle never names a volume or network outright | failed against the generator before the fix (volumes.comeni-pg named comeni-labs_comeni-pg); the smoke guard refused the old bundle (exit 1) and accepted the regenerated one (exit 0). Incident behind it: a smoke run attached a second PostgreSQL to the developer database volume; both databases dumped cleanly afterwards | observed 2026-12-29 |
| 2026-12-29 | open-gate guards (tests/artifact/test_questions.py) | the study gate reports what is open on real starters | dropping the sheet-facts exclusion fails 1; dropping the omittable condition fails 6; dropping the fact loop fails 2; putting !stop second in the per-sample fallback fails the varies test | observed 2026-12-29 |
| 2026-12-29 | `tests/repo/test_release_workflow.py::test_the_web_app_installs_on_every_architecture_the_release_builds`: no platform-only npm package is a required dependency | failed against `frontend/package.json` as v0.1.0 was first tagged (`@oxlint/binding-linux-x64-gnu`, `@rolldown/binding-linux-x64-gnu` in devDependencies), passed once they moved to optionalDependencies. Incident: the v0.1.0 release run's arm64 web build stopped at `npm ci` with EBADPLATFORM | observed 2026-12-29 |
| 2026-12-30 | `tests/repo/test_release_bundle.py::test_deleting_the_data_removes_a_locked_registry_layer`: `uninstall --delete-data` removes read-only registry layers | failed with the unlock step replaced by a no-op (the folder survived); passes with `chmod -R u+w` before `rm -rf`. Incident: the 0.1.0 uninstall on the operator's machine stopped at `rm: Permission denied` under `~/comeni/registries` | observed 2026-12-30 |
| 2026-12-30 | `tests/repo/test_release_images.py::test_the_launcher_works_as_the_folders_owner_not_root` (slow): the Docker-only launcher writes Comeni's files as the folder's owner | failed with the launcher's setpriv branch disabled (the placed bundle was root's); passes with it | observed 2026-12-30 |
| 2026-12-30 | `tests/repo/test_release_bundle.py::test_deleting_the_data_through_the_launcher_empties_the_mounted_folder` and `::test_the_launcher_says_how_to_run_it_without_the_socket` | the first failed with uninstall's plain `rm -rf "$home"` (a mount point cannot be removed); the second failed with the socket check made a no-op (the launcher went on to run docker) | observed 2026-12-30 |
| 2026-12-30 | data-safety guards in `tests/repo/test_release_bundle.py` (`test_each_install_gets_its_own_project`, `test_deleting_the_data_stops_at_something_comeni_did_not_make`, `test_the_secrets_key_is_generated_so_model_keys_can_be_saved`, `test_a_moved_folder_is_used_from_then_on`, `test_a_failed_backup_says_so_and_keeps_the_last_good_one`, `test_stop_stops_and_takes_no_options`, `test_deleting_the_data_keeps_the_persons_own_data`, `test_a_database_from_another_postgres_major_is_refused`) | each failed with its protection in `ops/release/comeni.in` replaced by a no-op (eight mutations, one per test); all pass with them. From the 2026-12-30 data audit | observed 2026-12-30 |
| 2026-12-30 | `tests/repo/test_release_images.py::test_the_launcher_restores_read_only_folders` (slow) | failed with GNU tar removed from the launcher image (BusyBox tar: can't make dir … Permission denied); passes with it | observed 2026-12-30 |
| 2026-12-30 | `tests/repo/test_release_bundle.py::test_every_release_script_parses_in_old_bash` | failed on `comeni.in` with `"${found:-this machine's address}"` (bash -n: unexpected EOF), the line macOS's bash 3.2 cannot parse; passes once the default moved out of the expansion | observed 2026-12-30 |
| 2026-12-30 | second-review guards in `tests/repo/test_release_bundle.py` (`test_restore_keeps_results_the_backup_does_not_hold`, `test_restore_resets_this_machines_user`, `test_the_launcher_refuses_a_backup_folder_it_cannot_see`, `test_restore_keeps_this_installs_project`) | each failed with its protection replaced (restore taking `wiener/` whole, the uid not reset, the `--to` visibility check skipped, the backup's project name kept); all pass with them | observed 2026-12-30 |
| 2026-12-31 | `frontend/src/preferences/controls.guard.test.ts` (the setting row names no setting key and does not switch on a kind) | failed against the row before #695 (`switch (setting.kind)` and the `running.runners` / `models.connections` key checks); passes with the control registry | observed 2026-12-31 |
| 2026-12-31 | `packages/comeni-core/tests/test_settings_catalogue.py::test_each_sections_technical_rows_sit_together_so_they_fold_as_one` | failed with Running's lost-run setting between its reported rows (two *Technical details* folds on the page); passes with them together | observed 2026-12-31 |
| 2026-12-31 | `frontend/src/preferences/controls.guard.test.ts` "names a model one way" | failed listing `ModelConnections.tsx`, `ModelPicker.tsx` and `controls.tsx`, each stripping the dialect prefix itself; passes with `modelName` in `providers.ts` | observed 2026-12-31 |
| 2026-12-31 | `frontend/src/preferences/controls.guard.test.ts` "the page asks the registry about a control" | failed on `SettingsPage.tsx` checking `control === "timeline"` for the sweep line and axis; passes with the timeline's `groupHead` in the registry | observed 2026-12-31 |
| 2026-12-31 | `packages/wiener-api/tests/test_claim_race.py::test_two_workers_claiming_at_once_take_two_runs_and_neither_waits` | failed with `with_for_update()` in place of `skip_locked=True` (the second claimer waited, then took the same run); passes with `SKIP LOCKED` | observed 2026-12-31 |
| 2026-12-31 | `packages/wiener-api/tests/test_run_ends.py::test_a_restart_ends_only_the_launches_this_worker_claimed` | failed with the claim not writing `pid_host` (another worker's restart ended the launch); passes with the owner written at the claim | observed 2026-12-31 |
| 2026-12-31 | `packages/wiener-api/tests/test_settings_route.py::test_a_place_with_runs_waiting_or_going_cannot_be_removed` | failed before the `refusals` hook (the place was removed with a queued run on it); passes with `places_in_use` wired | observed 2026-12-31 |
| 2026-12-31 | `packages/wiener-api/tests/test_durable_params.py::test_submit_writes_the_parameters_beside_the_run_and_sends_nothing_to_redis` | failed while submit enqueued `launch_job`; passes with the row as the queue | observed 2026-12-31 |
| 2026-12-31 | `packages/wiener-api/tests/test_claim.py::test_a_launch_whose_worker_is_gone_is_ended_once_it_has_waited_long_enough` | failed before `_orphaned_launches` (the run stayed launching); passes with the heartbeat ending it | observed 2026-12-31 |
| 2026-12-31 | `frontend/src/home/progress.test.ts` "is the analysis that sent it, so two analyses with the same pipeline keep their own runs" | failed with Home matching runs by digest alone (both analyses showed the newest run); passes with `belongsTo` from `analysis/run/model.ts` | observed 2026-12-31 |
| 2026-12-31 | `tests/repo/test_seed_demo.py::test_a_demo_pipeline_is_uploaded_with_its_analysis` | failed with the upload sending no analysis; passes with the draft id sent | observed 2026-12-31 |
| 2026-12-31 | `frontend/src/home/progress.test.ts` "is the analysis that sent it, among analyses built from the same pipeline" | failed before `ownerOf` (the card, New results and Activity named every run after one analysis); passes with the run page's rule | observed 2026-12-31 |
| 2026-12-31 | `packages/mendel-api/tests/authoring/decisions/test_draft_deletion.py::test_a_draft_holding_every_kind_of_decision_is_deleted` | failed with deletion's own seven-table list (`ForeignKeyViolation` on `pipeline_whole`); passes with the tables read from `decisions._FAMILIES` | observed 2026-12-31 |
| 2026-12-31 | `frontend/src/app/LegacyRun.test.tsx` "falls back to the digest for a run Wiener sends with an empty analysis, as it does" | failed with `run.analysis ?? …` (Wiener's `""` is not nullish, so the fallback never ran); passes with `ownerOf` | observed 2026-12-31 |
| 2026-12-31 | `packages/wiener-api/tests/test_sent_by.py` (12 tests) | failed before `sent_by` and the server-side filters (an analysis upload recorded no sender, `?analysis=` was ignored, `/runs/latest` was a run id); pass with decision 1 | observed 2026-12-31 |
| 2026-12-31 | `frontend/src/registry/RegisteredTests.test.tsx` | failed with runs joined by display name and uploads naming no test; passes with the fingerprint as the key | observed 2026-12-31 |
| 2026-12-31 | `packages/mendel-api/tests/forge/test_wiener_runner.py::test_submit_uploads_then_runs_with_the_bearer_token` | failed with the Forge's upload naming no sender; passes with `sent_by=forge` | observed 2026-12-31 |
| 2026-12-31 | `packages/wiener-api/tests/test_place_keys.py::test_a_removal_racing_a_submit_waits_for_it_then_refuses` | failed with `put_places` counting unfinished runs before taking the place's lock (the place was removed under a run just sent); passes with the lock first | observed 2026-12-31 |
| 2026-12-31 | `packages/wiener-api/tests/test_place_keys.py::test_a_run_cannot_name_a_place_that_does_not_exist` | needs `fk_run_runner` (the run inserted with no place before the migration); passes with it | observed 2026-12-31 |
| 2026-12-31 | `packages/wiener-api/tests/test_places_table.py` (5 tests) | failed with places as a JSON setting (no row, no soft delete, no `removed` list); pass with the `runner` table | observed 2026-12-31 |
| 2026-12-31 | `frontend/src/preferences/Runners.test.tsx` "a saved place's name is fixed and its label is what you rename" | failed with the name editable on a saved place; passes with it read-only | observed 2026-12-31 |
| 2026-12-31 | `packages/mendel-api/tests/forge/test_proposal_store.py` (dependencies as rows; MF0544; the pull request read from its own row) | failed with `depends_on` and `pull_request` copied on `forge_proposal`; pass with `forge_proposal_dependency` and `forge_pull_request` as the owners | observed 2026-12-31 |
| 2026-12-31 | `packages/mendel-api/tests/pipelines/test_drafts.py::test_a_draft_with_no_build_is_never_the_same_as_what_was_kept` | fails with a naive `build != kept_build` (two empty builds read as unchanged); passes with no build read as changed | observed 2026-12-31 |
| 2026-12-31 | `packages/comeni-core/tests/test_settings_installation.py::test_a_connection_a_task_uses_cannot_be_removed` | failed while removing a connection a task named was accepted (the task fell back to nothing); passes with `_kept_in_use` refusing | observed 2026-12-31 |
| 2026-12-31 | `tests/repo/test_release_bundle.py::test_a_backup_leaves_out_a_registry_release_still_downloading` | failed with `registries` archived whole (the hidden `.partial` download was in the backup, and tar stops when it changes while read); passes with each finished release archived and restore matching held paths from one listing | observed 2026-12-31 |
| 2026-12-31 | `packages/wiener-api/tests/test_sources.py::test_a_source_s_check_is_kept_as_a_source_s_not_a_place_s` | failed with sources' checks in `runner_check` as `source:<name>`; passes with `source_check` | observed 2026-12-31 |
| 2026-12-31 | `packages/wiener-api/tests/test_place_keys.py::test_a_check_names_a_place_that_exists` | needs `fk_runner_check_runner` (a check for no place was accepted before the split); passes with it | observed 2026-12-31 |
| 2026-12-31 | `packages/mendel-agent/tests/test_conversation.py::test_a_tool_knows_the_model_call_that_asked_for_it` | failed with `tool_context(who)` (no way to read the call); passes with the call passed in | observed 2026-12-31 |
| 2026-12-31 | `packages/mendel-agent/tests/test_data_tools.py::test_a_fact_the_ai_sets_names_the_model_call_that_set_it`, `packages/mendel-api/tests/forge/test_forge_agent.py::test_a_drafting_turn_proposes_as_the_ai_and_leaves_it_for_a_person` | both failed with the call left out of the observation and the forge command; pass with it | observed 2026-12-31 |
| 2026-12-31 | `packages/mendel-api/tests/forge/test_catalogue_sync.py::test_a_source_never_synced_or_synced_a_day_ago_is_due`, `test_catalogue_api.py::test_opening_the_registry_refreshes_what_is_a_day_old`, `tests/infrastructure/test_worker_schedule.py::test_a_launch_refreshes_the_registry_and_no_clock_does`, `frontend/src/registry/Catalogue.test.tsx` (refresh once) | all failed with the 3 am sync, the hourly release follow and no refresh route; pass with refresh on launch and on opening the Registry | observed 2026-12-31 |
| 2027-01-01 | `packages/wiener-api/tests/test_runners.py::test_the_places_are_the_database_s_and_never_ask_redis`, `test_object_store.py::test_a_store_builds_its_cloud_client_when_first_used_not_when_listed`, `frontend/src/home/Home.test.tsx` (asks for the worker only while runs wait) | each failed with the worker asked inside the place list and the S3 client built in the constructor; pass with the split and the lazy client | observed 2027-01-01 |
| 2027-01-01 | `frontend/src/forge/forgeSwitch.guard.test.ts` | failed with a second reader of `/health/forge` injected in `registry/Selected.tsx` (Received `registry/Selected.tsx`); passes with `forge/useForgeOn.ts` the only reader | observed 2027-01-01 |
| 2027-01-01 | `frontend/src/ui/guides.guard.test.ts` | failed listing `analysis/Assistant.tsx`, `home/Ask.tsx`, `home/NewAnalysis.tsx`, `home/Welcome.tsx` (bare `/settings#models` links); passes with each door a `GuideLink` | observed 2027-01-01 |
| 2027-01-01 | `frontend/src/ui/guideTargets.guard.test.ts` | failed with `registry-version` pointed at `registry.nowhere` (Received `"registry.nowhere"`); passes with every guide target rendered as `data-guide` or a settings key, and every card line naming a `FactKey` | observed 2027-01-01 |
| 2027-01-02 | `frontend/src/ui/guideTargets.guard.test.ts::every tour stop's target exists` | failed with stop 8 pointed at `build.nowhere` (Received `"build.nowhere"`); passes with every stop and click target rendered as `data-guide`, a `data-guide` template, or a `guide` prop | observed 2027-01-02 |
| 2027-01-02 | `tests/guards/test_one_token_reader.py` | failed with a second `installation().get(catalogue.PUBLISHING_TOKEN)` added to `services/reports.py` (Left contains `reports.py`); passes with `github_publisher._token` the only reader | observed 2027-01-02 |
