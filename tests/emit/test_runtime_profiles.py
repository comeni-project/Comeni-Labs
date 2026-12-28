"""What Wiener asks Nextflow for is what the compiler wrote (audit 5, plan C).

Wiener names two profiles per run, the place's executor and its container runtime; the emitted
`nextflow.config` must declare both, or the run fails at launch with Nextflow's own message."""

import re

import yaml
from comeni_core.artifact.pipeline import Pipeline
from comeni_core.runtime import Runtime
from mendel_compiler.emit import emit_config
from support.paths import ROOT
from wiener_api.runners import KINDS
from wiener_api.runners.base import Runner


def _profiles() -> set[str]:
    saved = yaml.safe_load((ROOT / "tests/fixtures/saved-pipeline/pipeline.yml").read_text())
    config = emit_config(Pipeline.model_validate(saved))
    body = config[config.index("profiles {"):]
    return set(re.findall(r"^    ([a-z0-9_]+) \{", body, re.M))


def test_every_runtime_is_an_emitted_profile():
    assert {r.value for r in Runtime} <= _profiles()


def test_every_profile_a_place_names_is_emitted():
    """A place's executor profile is its kind unless it names its executor in `site.config`."""
    profiles = _profiles()
    executors = {kind.runner.kind for kind in KINDS.values()
                 if kind.runner.profile is Runner.profile}
    assert executors and executors <= profiles
    for kind in KINDS.values():
        assert {r.value for r in kind.runner.runtimes} <= profiles, kind.runner.kind
