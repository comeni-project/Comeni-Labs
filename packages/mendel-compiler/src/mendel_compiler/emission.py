"""A pipeline's emitted files, by name, in one place (audit 4, X16). Every writer, comparer and
digest asks `emitted`; none names the files or calls the emitters itself."""

from collections.abc import Callable

from comeni_core.artifact.bundle import CONFIG, EMITTED_FILES, WORKFLOW
from comeni_core.artifact.pipeline import Pipeline

from mendel_compiler.emit import emit, emit_config

EMITTERS: dict[str, Callable[[Pipeline], str]] = {WORKFLOW: emit, CONFIG: emit_config}
"""Each emitted file and what writes it, in `EMITTED_FILES` order."""
assert tuple(EMITTERS) == EMITTED_FILES


def emitted(pipeline: Pipeline) -> dict[str, str]:
    """Each emitted file's text, by name. Renders all of them before returning, so a refusal
    (MD0201 from the config) leaves a caller nothing half-written."""
    return {name: write(pipeline) for name, write in EMITTERS.items()}
