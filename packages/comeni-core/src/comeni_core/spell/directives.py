"""Supported Nextflow process directives and their source toolchain version.

Nextflow silently ignores unknown directives in a ``withName`` block, so parameter validation
uses this allowlist to prevent misspelled resource settings from becoming no-ops. The set is a
toolchain fact, not registry-owned biological vocabulary, and changes with Nextflow releases.
"""

NEXTFLOW_VERSION = "25.10.4"
"""The Nextflow version against which :data:`LEGAL_DIRECTIVES` was checked."""

NEXTFLOW_RUN = "26.10.2"
"""The Nextflow Comeni runs: the Dockerfile's `NXF_VER`, the download's image and CI's install
all name it, and `tests/repo/test_nextflow_pins.py` holds them to it (audit 4, X20)."""

LEGAL_DIRECTIVES: frozenset[str] = frozenset(
    {
        "accelerator",
        "afterScript",
        "arch",
        "array",
        "beforeScript",
        "cache",
        "clusterOptions",
        "conda",
        "container",
        "containerOptions",
        "cpus",
        "debug",
        "disk",
        "errorStrategy",
        "executor",
        "fair",
        "label",
        "machineType",
        "maxErrors",
        "maxForks",
        "maxRetries",
        "maxSubmitAwait",
        "memory",
        "module",
        "penv",
        "pod",
        "publishDir",
        "queue",
        "resourceLabels",
        "resourceLimits",
        "scratch",
        "secret",
        "shell",
        "spack",
        "stageInMode",
        "stageOutMode",
        "storeDir",
        "tag",
        "time",
    }
)
"""Process directives, from the Nextflow documentation for `NEXTFLOW_VERSION`.

**`ext` is deliberately absent.** `via: ext` owns that scope, and a setting must not be able to
reach it by two routes — two writers for one destination, forbidden at the source rather than
caught downstream.

Deprecated directives (`echo`, `validExitStatus`) are absent too: a check that permits what
Nextflow itself warns about is not doing its job.
"""

UNIT_TEMPLATES: dict[str, frozenset[str]] = {
    "memory": frozenset({"{value} MB", "{value} GB", "{value} TB"}),
}
"""The directives whose value names a unit, and the only templates each takes (#509).

A bare number is bytes to Nextflow, so a setting that sizes `memory` from a rule says what its
number counts. Every other directive takes one typed value and no template (`MD0204`)."""
