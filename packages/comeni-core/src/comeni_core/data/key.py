"""A sample's key: the name tools are given.

A sample's own name is any text a folder can hold, and nf-core's modules put it in a shell script as
it is: `S1$(id -u)` ran. A key is letters, digits, `_`, `-` and `.`, so it is the same text in a
script, a file name and a samplesheet. **A name that is already safe is its own key.**
"""

from collections.abc import Sequence
from typing import Annotated

from pydantic import Field

PATTERN = r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,199}$"
"""What a key is. The workflow refuses a samplesheet whose names are anything else."""

SampleKey = Annotated[str, Field(pattern=PATTERN)]

_FIRST = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_")
_REST = _FIRST | {".", "-"}
_LONGEST = 200


def is_key(name: str) -> bool:
    """Whether a name is safe as it is."""
    return 0 < len(name) <= _LONGEST and name[0] in _FIRST and _REST.issuperset(name)


def _made_safe(name: str) -> str:
    kept = "".join(c if c in _REST else "_" for c in name)[:_LONGEST - 10]
    return kept if kept and kept[0] in _FIRST else f"_{kept[1:]}"


def keys(names: Sequence[str]) -> list[str]:
    """A key for each name, in order, no two the same even where case is ignored: a Mac or Windows
    would write one sample's results over another's. Safe names take theirs first."""
    found: dict[int, str] = {}
    taken: set[str] = set()
    for at in sorted(range(len(names)), key=lambda at: (not is_key(names[at]), at)):
        base = names[at] if is_key(names[at]) else _made_safe(names[at])
        key, n = base, 1
        while key.lower() in taken:
            n += 1
            # A dash: tools name a pair's second file `S1_2`, which must not read as a sample's.
            key = f"{base[:_LONGEST - 10]}-{n}"
        taken.add(key.lower())
        found[at] = key
    return [found[at] for at in range(len(names))]
