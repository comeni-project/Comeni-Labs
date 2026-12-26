"""What every main object must keep (`comeni_core.identity.Identified`), as checks a test calls.

A new object gets them all by passing one full example: each field filled in, so none is skipped.
"""

from collections.abc import Iterator
from typing import Any

from comeni_core.identity import Identified
from pydantic import ValidationError


class Uncounted(AssertionError):
    """A field can change and the identity does not."""


def _leaves(value: Any, path: tuple = ()) -> Iterator[tuple[tuple, Any]]:
    """Every value in a JSON document with where it is, and every list that can lose an entry."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _leaves(item, (*path, key))
    elif isinstance(value, list):
        for at, item in enumerate(value):
            yield from _leaves(item, (*path, at))
        if value:
            yield path, value
    else:
        yield path, value


def _words(schema: Any) -> set[str]:
    """Every word a closed field of this class may hold, from its schema."""
    if isinstance(schema, dict):
        own = {w for w in schema.get("enum", []) if isinstance(w, str)}
        return own.union(*(_words(item) for item in schema.values()))
    if isinstance(schema, list):
        return set().union(*(_words(item) for item in schema))
    return set()


def _others(value: Any, words: list[str]) -> list[Any]:
    """Values unlike `value` that a field holding it might take."""
    if isinstance(value, list):
        return [value[:-1]]
    if isinstance(value, bool):
        return [not value]
    if isinstance(value, int | float):
        return [value + 1]
    if value is None:
        return [1, True, "x", []]
    return [f"{value}x", f"x{value}", f"{value[:-1]}0", f"{value[:-1]}1",
            *(word for word in words if word != value)]


def _with(document: Any, path: tuple, value: Any) -> Any:
    if not path:
        return value
    copy = dict(document) if isinstance(document, dict) else list(document)
    copy[path[0]] = _with(document[path[0]], path[1:], value)
    return copy


def every_field_counts(thing: Identified) -> int:
    """Change each field alone: the identity changes, unless the class says it does not count, and
    then it must not. Returns how many were changed. A field nothing could change is an error, so a
    field this cannot judge is never passed over."""
    kind = type(thing)
    document = thing.model_dump(mode="json")
    words = sorted(_words(kind.model_json_schema()))
    tried: set[str] = set()
    changed = 0
    for path, value in _leaves(document):
        for other in _others(value, words):
            try:
                altered = kind.model_validate(_with(document, path, other))
            except (ValidationError, ValueError):
                continue
            if altered == thing:
                continue
            where = ".".join(str(part) for part in path)
            # `files.0.size` is `files.size` in every entry.
            named = [part for part in path if isinstance(part, str)]
            counts = not any(".".join(named[:n]) in kind.not_identity
                             for n in range(1, len(named) + 1))
            if counts and altered.identity == thing.identity:
                raise Uncounted(f"{kind.__name__}.{where} changed and the identity did not")
            if not counts and altered.identity != thing.identity:
                raise Uncounted(f"{kind.__name__}.{where} is said not to count, and does")
            tried.add(str(path[0]))
            changed += 1
            break
    missed = sorted(set(kind.model_fields) - tried)
    assert not missed, f"{kind.__name__}: give an example whose {missed} can change"
    return changed


def survives_storage(thing: Identified) -> None:
    """Written and read back, as JSON text and as the document a table holds, it is the same."""
    kind = type(thing)
    for back in (kind.model_validate_json(thing.model_dump_json()),
                 kind.model_validate(thing.model_dump(mode="json"))):
        assert back == thing
        assert back.identity == thing.identity
