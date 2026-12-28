"""Read, write, stamp, and detect divergence in a pipeline artifact directory.

``comeni-core`` owns the ``Pipeline`` schema. This module owns its YAML representation and the
relationship between ``pipeline.yml`` and generated files such as ``main.nf``.
"""

from pathlib import Path

import yaml
from comeni_core import yaml_strict
from comeni_core.artifact.bundle import EMITTED_FILES, Bundle
from comeni_core.artifact.digest import digest_of_bytes
from comeni_core.artifact.emitted import Emitted
from comeni_core.artifact.pipeline import SCHEMA_VERSION, Pipeline
from comeni_core.artifact.starter import Starter
from comeni_core.diagnostics import coded
from comeni_core.goal.asked import Goal
from comeni_core.plan.tiers import Tier

FILENAME = "pipeline.yml"

"""What this compiler generates. Named once, because `publish` records their digests, `emit`
compares against that record and `upgrade` reports on it — three lists would be one drift away
from a verdict about a file nobody looked at."""

HEADER = """\
# This pipeline, in full. Read it; edit it; then rebuild the Nextflow from it:
#
#     mendel emit pipeline.yml --out .
#
# Every value carries a `why:` — the tier it exited at, who settled it, which registry layer
# it came from, and the citation behind it. That is the point of the file: one place that
# answers "what settings does this pipeline use, and why".
#
# `intent:` and `facts:` are INERT to `mendel emit`. They are the input to *resolution*, and
# the facts emission needs are already materialised into `channels[].meta`, so editing `want:`
# or a measurement changes nothing until `mendel upgrade` re-resolves against a registry.
#
# `emitted.from_digest` is the digest of everything above it. Nextflow runs `main.nf`, not
# this file — that digest is what notices if you edit here and forget to re-emit.
"""


def dump(pipeline: Pipeline) -> str:
    """The bytes of the file.

    `sort_keys=False` keeps Pydantic's declaration order, which is the order a person should
    read these sections in — `version`, then what was asked for, then what it resolved to.
    Alphabetical would put `call` above `id` and scatter the answer. It is deterministic
    either way, which is what byte-identical emission needs.
    """
    body = yaml.safe_dump(
        pipeline.model_dump(mode="json"),
        sort_keys=False,
        default_flow_style=False,
        allow_unicode=True,
        width=96,
    )
    return HEADER + "\n" + body


class NotAStarter(ValueError):
    """A whole `pipeline.yml` given where a starter was expected."""


def goal_from(path: Path) -> Goal:
    """What to build, from a starter: `intent` and `facts` only (spec §8.5). A whole
    `pipeline.yml` is not a starter: it is upgraded, never rebuilt from its top half."""
    data = yaml_strict.load(path)
    extra = sorted(set(data) - {"version", "intent", "facts"}) if isinstance(data, dict) else []
    if extra:
        raise NotAStarter(
            f"{path} has {', '.join(extra)}, so it is not a starter: a whole pipeline.yml is "
            "re-resolved with `mendel upgrade`; a starter has only `intent:` and `facts:`")
    return Starter.model_validate(data).goal


def load(path: Path) -> Pipeline:
    """Parse one, strictly.

    Through `yaml_strict` so a repeated key is refused rather than silently taking the last
    one (A31). This file is hand-edited by design, which makes it the likeliest place in the
    whole system for a key to appear twice.

    Every model-level code — `MD0207`, `MD0211`, `MD0212`, `MD0215` — fires here, because they
    are properties of the document rather than of the verb reading it.
    """
    return Pipeline.model_validate(yaml_strict.load(path))


def loads(text: str) -> Pipeline:
    """The same, for a file's text."""
    return Pipeline.model_validate(yaml_strict.loads(text))


def write(directory: Path, pipeline: Pipeline) -> Pipeline:
    """Write it, read it back, and hand back **the copy that was read**. `MD0206`.

    Emission then runs on the round trip rather than on the object in memory, so a field that
    does not survive YAML is a refused build instead of a file that quietly means less than it
    says. `ResolvedValue._drop_computed` exists because the IR did not round-trip at all and —
    in its own words — *"nothing noticed, because nothing read an IR back until now"*. This is
    what makes that impossible to repeat.
    """
    path = directory / FILENAME
    path.write_text(dump(pipeline))
    reparsed = load(path)
    if reparsed != pipeline:
        raise ValueError(
            coded("MD0206", f"{path} does not parse back to what it was written from. The pipeline "
            f"directory is not trustworthy and nothing further was emitted. This is a bug in "
            f"Mendel rather than in your goal — `mendel explain MD0206`.")
        )
    return reparsed


def _staged_measuring(directory: Path) -> list[str]:
    """The generated measuring steps' files (#465): written by this compiler, not vendored, so
    their digests are recorded with `main.nf`'s."""
    root = directory / "modules" / "comeni" / "measure"
    return sorted(str(p.relative_to(directory)) for p in root.rglob("*") if p.is_file())


def stamp(directory: Path, pipeline: Pipeline, gate=None) -> Pipeline:
    """Record what was written, what it was written from, and which gate it passed.

    Last, and on the failing-gate path too: a directory holding generated files with no record
    of where they came from is exactly the divergence `MD0213` exists to catch.

    `model_copy` rather than assignment, because `Pipeline` is door 4's payload and therefore
    frozen — what was reviewed is what is sent. That is the right shape for these two fields
    anyway: both are evidence about a finished pipeline, and evidence should not be edited in
    place. The stamped copy is returned so a caller cannot keep using the unstamped one.

    `gate` is applied **before** the digest, because `from_digest` covers it. Recording the
    digest and then setting the verdict would make every gated build stale the moment its
    verdict arrived.
    """
    stamped = pipeline.model_copy(update={"gate": gate})
    stamped = stamped.model_copy(
        update={
            "emitted": Emitted.of(
                directory,
                [*EMITTED_FILES, *_staged_measuring(directory)],
                from_digest=stamped.content_digest(),
                # The version the digest was taken under. Only this version is read.
                schema_version=SCHEMA_VERSION,
                runs=Bundle.in_directory(directory).identity,
            )
        }
    )
    (directory / FILENAME).write_text(dump(stamped))
    return stamped


def hand_edited(directory: Path, pipeline: Pipeline) -> list[str]:
    """Which generated files differ from what was recorded. `MD0214`.

    A file that is **absent** is not hand-edited — it is missing, and rewriting it destroys
    nothing. That is deliberate: it is the escape hatch `MD0214`'s fix names, and without it
    someone who hand-edited `main.nf` would have no way forward except editing the digest,
    which is teaching them to defeat the guard.
    """
    if pipeline.emitted is None:
        return []
    return sorted(
        record.name
        for record in pipeline.emitted.files
        if (directory / record.name).exists()
        and digest_of_bytes((directory / record.name).read_bytes()) != record.digest
    )


def is_stale(pipeline: Pipeline) -> bool:
    """Has the file changed since the Nextflow was generated from it? `MD0213`.

    `None` means no evidence — a build whose gate failed. It must never read as "identical",
    so it is not stale either; there is simply nothing to compare. Nor is a file upgraded from
    an earlier schema (`artifact.upgrade`): its digest was taken under that schema, so a
    difference says nothing about an edit, and its generated files are checked on their own
    digests (MD0214).
    """
    if pipeline.emitted is None or pipeline.emitted.from_digest is None:
        return False
    if pipeline.emitted.schema_version not in (None, SCHEMA_VERSION):
        return False
    return pipeline.emitted.from_digest != pipeline.content_digest()


def stale_reasons(pipeline: Pipeline) -> list[str]:
    """Settings whose value moved and whose reason did not. `MD0223`.

    The file's own header says *"Read it; edit it"*, and `settings[].value` is what it points
    a person at. Editing one is therefore the ordinary case, not the suspicious one — and
    until this check existed the edit reached the tool while the justification beside it went
    on describing the value it replaced. `min_mqs` 0 → 30 emitted `-Q 30` under
    `reason: contract default for min_mqs`, and `publish` certified it at exit 0. Audit A104.

    A **diagnostic rather than a validator**, deliberately. Refusing at load would mean the
    file a reader is invited to edit cannot be edited; what is wanted is to be told to update
    the reason, in the same breath as being told the edit worked.

    Skipped where `for_value` is `None` — a file written before 1.14 has no such field, and
    absence is not disagreement.

    **Except for a tier-4 setting somebody answered, which is issue #48.** A value nothing
    resolved also has `for_value: null`, so by shape alone it is indistinguishable from a
    pre-1.14 field — and the one case where a human is most likely to be editing a value was
    the one case this could not see. Answering the question in the file left `why.reason`
    reading *"no rule covered … please review"* beside a value somebody had just chosen, and
    `emit` accepted it at exit 0.

    **Three conditions, and the third is what keeps this from being a nag.** No recorded
    value, tier 4, *and* a decision carrying a `human_override`. An **unanswered** tier-4
    setting is supposed to say "please review" and must not be flagged for doing so; a check
    that fires on correct output is a check people stop reading.
    """
    answered = {
        decision.key for decision in pipeline.decisions if decision.by_person
    }
    stale = []
    for step in pipeline.steps:
        for setting in step.settings:
            key = f"{step.id}.{setting.name}"
            if setting.why.for_value is not None:
                if setting.why.for_value != setting.value:
                    stale.append(
                        f"{key}: value is {setting.value!r}, but the reason beside it was "
                        f"written about {setting.why.for_value!r} — {setting.why.reason}"
                    )
            elif setting.why.tier is Tier.AMBIGUOUS and key in answered:
                stale.append(
                    f"{key}: a human answered this tier-4 question with {setting.value!r}, "
                    f"and the reason beside it is still the resolver's — "
                    f"{setting.why.reason!r}. Put your reasoning in the decision's "
                    f"`override_reason`, and make `why.reason` say the override answered it."
                )
    return stale


def differences(saved: Pipeline, rebuilt: Pipeline) -> list[str]:
    """What a pipeline built again from a saved file's decisions does differently, in plain
    words, sorted (#521). Empty means the file can be kept as it is.

    **Everything that would run differently, and nothing else.** A step's tool, its contract, its
    values and the inputs are said in words. Whether anything else differs is asked of the emitted
    workflow and config, never of a list of fields: such a list missed 51 that change a run (audit
    3, 2026-12-20). A changed `why:` is no difference; the file's own text is what is kept.
    """
    said: list[str] = []
    before = {step.id: step for step in saved.steps}
    after = {step.id: step for step in rebuilt.steps}
    for node in sorted(before.keys() - after.keys()):
        said.append(f"step {node} ({before[node].module.contract_id}) is no longer built")
    for node in sorted(after.keys() - before.keys()):
        said.append(f"step {node} ({after[node].module.contract_id}) is built now and was not "
                    "in the file")
    for node in sorted(before.keys() & after.keys()):
        was, now = before[node], after[node]
        if was.module.contract_id != now.module.contract_id:
            said.append(f"step {node}: {was.module.contract_id} in the file, "
                        f"{now.module.contract_id} now")
            continue
        if was.module.digest != now.module.digest:
            said.append(f"step {node}: {was.module.contract_id} has changed since the file was "
                        "saved")
        values = {s.name: s.value for s in now.settings}
        for setting in sorted(was.settings, key=lambda s: s.name):
            if setting.name not in values:
                said.append(f"{node}.{setting.name}: {setting.value!r} in the file, not set now")
            elif values[setting.name] != setting.value:
                said.append(f"{node}.{setting.name}: {setting.value!r} in the file, "
                            f"{values[setting.name]!r} now")
        for name in sorted(values.keys() - {s.name for s in was.settings}):
            said.append(f"{node}.{name}: not in the file, {values[name]!r} now")
    channels_before = {c.name for c in saved.channels}
    channels_after = {c.name for c in rebuilt.channels}
    said += [f"input {name} is no longer asked for"
             for name in sorted(channels_before - channels_after)]
    said += [f"input {name} is asked for now" for name in sorted(channels_after - channels_before)]
    rebuilt = _in_the_order_of(saved, rebuilt)
    if not said and _runs_differently(saved, rebuilt):
        said = _fields(saved.model_dump(mode="json"), rebuilt.model_dump(mode="json"))
    return said


def _in_the_order_of(saved: Pipeline, rebuilt: Pipeline) -> Pipeline:
    """`rebuilt` with its steps and inputs in the order `saved` has them: the order they are
    written in is no difference. **Neither is sorted**: where two steps share a routing rule the
    workflow is made from the first, so sorting can hide a difference in the other."""
    steps = {step.id: n for n, step in enumerate(saved.steps)}
    channels = {channel.name: n for n, channel in enumerate(saved.channels)}
    return rebuilt.model_copy(update={
        "steps": sorted(rebuilt.steps, key=lambda step: steps.get(step.id, len(steps))),
        "channels": sorted(rebuilt.channels,
                           key=lambda channel: channels.get(channel.name, len(channels)))})


def _runs_differently(one: Pipeline, other: Pipeline) -> bool:
    """Whether the two make another workflow or config: the bytes are compared, so nothing that
    changes a run can be missed, whatever field it is in."""
    from mendel_compiler.emission import emitted

    return emitted(one) != emitted(other)


_REASONS = frozenset({"why", "presence"})
"""Why something is as it is, wherever it stands: never emitted."""
_BESIDE = frozenset({"about", "ai_choices", "ai", "decisions", "emitted", "gate", "intent", "facts",
                     "registry", "confirms"})
"""What is recorded at the top of a pipeline beside its steps: never emitted. **At the top only**:
the rule sending each sample to a tool has `facts` of its own, and they run."""


def _fields(saved: object, rebuilt: object, where: str = "") -> list[str]:
    """Each field that differs, by where it is, for a difference nothing above has words for."""
    if isinstance(saved, dict) and isinstance(rebuilt, dict):
        skipped = _REASONS if where else _REASONS | _BESIDE
        return [line for key in sorted(saved.keys() | rebuilt.keys()) if key not in skipped
                for line in _fields(saved.get(key), rebuilt.get(key),
                                    f"{where}.{key}" if where else key)]
    if isinstance(saved, list) and isinstance(rebuilt, list) and len(saved) == len(rebuilt):
        return [line for n, (was, now) in enumerate(zip(saved, rebuilt, strict=True))
                for line in _fields(was, now, f"{where}.{_label(was, n)}")]
    return [] if saved == rebuilt else [f"{where} is not as it was in the file"]


def _label(item: object, n: int) -> str:
    """A list's entry by its name, where it has one."""
    if isinstance(item, dict):
        return next((str(item[k]) for k in ("id", "name", "port", "key") if item.get(k)), str(n))
    return str(n)
