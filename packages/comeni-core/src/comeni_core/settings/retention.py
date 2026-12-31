"""Retention choices and conversion to optional day limits.

`keep` means no automatic deletion, `0` means when a run ends, and other values are day counts.
Every limit uses the same axis, in time order, so Settings can draw them as bars on one timeline
(#700): each point is named short (`7 days`) and said as a sentence under its row.
"""

AXIS: list[tuple[str, str, str]] = [
    ("0", "End of run", "deleted when the run ends"),
    ("1", "1 day", "deleted after 1 day"),
    ("7", "7 days", "deleted after 7 days"),
    ("30", "30 days", "deleted after 30 days"),
    ("90", "90 days", "deleted after 90 days"),
    ("365", "1 year", "deleted after 1 year"),
    ("keep", "Forever", "kept until you delete it"),
]
"""Value, the point's name on the axis, and what it means for the files."""

WHEN_IT_ENDS = "0"
ONLY_FOR_RUNS = "only for the temporary files a run leaves behind"
"""Why *End of run* is not offered for anything that does not end with a run."""


def days(value: str) -> int | None:
    """A limit in days, or `None` for kept until deleted by hand."""
    return None if value == "keep" else int(value)
