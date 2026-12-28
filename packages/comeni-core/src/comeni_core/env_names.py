"""A misspelled setting, named (audit 5).

pydantic-settings reads `WIENER_API_TOKEN` and ignores `WIENER_API_TOKN`: the token stays empty
and nothing says why. This names a prefixed variable that is close to a setting and is not one.
Only close ones: Compose and the Makefile set other prefixed names (container names, ports)
that are not settings and are not mistakes.
"""

from collections.abc import Iterable, Mapping
from difflib import get_close_matches


def misspelled(prefix: str, fields: Iterable[str], environ: Mapping[str, str],
               others: Iterable[str] = ()) -> list[str]:
    """A sentence for each `<prefix>NAME` in `environ` that names no field but is close to one.
    `others`: prefixed names something else reads on purpose, such as the test suite's."""
    known = {f"{prefix}{name}".upper() for name in fields}
    meant = known | set(others)
    said = []
    for name in sorted(environ):
        if not name.startswith(prefix) or name in meant:
            continue
        close = get_close_matches(name, known, n=1, cutoff=0.85)
        if close:
            said.append(f"{name} is not a setting, so it is ignored; did you mean {close[0]}?")
    return said
