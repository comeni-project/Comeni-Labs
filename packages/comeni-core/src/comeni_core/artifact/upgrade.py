"""A saved pipeline from an earlier release, brought to the current schema (audit 5).

One class per step, in order; a file is upgraded before its fields are read. Each step is pure
and returns a new mapping. Only this module compares schema versions: `Pipeline` asks it for the
current shape and refuses what it cannot reach. Versions below the first step were never
released and are rebuilt from their intent and facts instead.

A schema bump adds its step here and a fixture of the old version in
`tests/fixtures/old-pipelines/`; `tests/artifact/test_upgrade.py` fails until both exist.
"""

from typing import Any, ClassVar


class Upgrade:
    """One step: a file at `source` becomes a file at `source + 1`."""

    source: ClassVar[int]

    def apply(self, data: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError


class TenToEleven(Upgrade):
    """Version 11 added the optional `about` block, which a file without it does without, and
    changed nothing emitted. `emitted.schema_version` keeps 10: its digests were taken under it,
    and the drift check reads that as *predates the current schema*, never as an edit."""

    source = 10

    def apply(self, data: dict[str, Any]) -> dict[str, Any]:
        return {**data, "version": 11}


UPGRADES: tuple[Upgrade, ...] = (TenToEleven(),)


def upgraded(data: dict[str, Any]) -> tuple[dict[str, Any], int | None]:
    """`data` at the current version, and the version it was read from (`None` when it already
    was current, or when no step reaches it, which the caller refuses)."""
    from comeni_core.artifact.pipeline import SCHEMA_VERSION

    version = data.get("version", SCHEMA_VERSION)
    if version == SCHEMA_VERSION or not isinstance(version, int):
        return data, None
    steps = {step.source: step for step in UPGRADES}
    if version not in steps:
        return data, None
    was = version
    while version in steps:
        data = steps[version].apply(data)
        version = data["version"]
    return data, was
