"""Groovy text the emitter and the input forms share: literals, channel names, meta maps,
and the study channels every form reads the same way."""

from comeni_core.artifact.pipeline import Grain


def _empty(width: int) -> str:
    """An empty tuple of the arity the process declares."""
    return "Channel.value([" + ", ".join(["[:]"] + ["[]"] * (width - 1)) + "])"


def _render_literal(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    text = str(value)
    if any(ord(c) < 32 for c in text):
        raise ValueError(f"control character in parameter value: {text!r}")
    # Single-quoted Groovy. Unescaped, "it's fine" is a syntax error and a crafted value
    # closes the quote and runs code — and in Plan 2 these values come from a model.
    escaped = text.replace("\\", "\\\\").replace("'", "\\'")
    return f"'{escaped}'"


def _channel_name(name: str) -> str:
    """`gtf` -> `ch_gtf`. A prefix, and nothing else.

    ═══ IT USED TO DERIVE THE NAME AND THAT WAS THE DEFECT ═══════════════════════════════════

    This took a **type id** and built `ch_fastq_reads` from it, with a docstring explaining
    that the last segment alone was not injective — `qc.report` and `multiqc.report` both
    became `ch_report`, so one assignment shadowed the other and two ports were fed the same
    channel, silently.

    That docstring was right about the collision and wrong about where the fix belonged.
    Deriving a channel's identity **here** is what made a channel a property of the type: two
    channels of one type had one name, one `params.*` and one hole, whatever the drawing said.
    The name is derived once, at materialisation, recorded on `Channel.name`, and checked for
    uniqueness by `MD0226`. This function adds `ch_`.
    """
    return "ch_" + name


def _render_meta(entries: list) -> str:
    """A Groovy map literal. Already sorted at materialisation."""
    rendered = ", ".join(f"{entry.key}: {_render_literal(entry.value)}" for entry in entries)
    return "[" + rendered + "]"


def _with_meta(expression: str, entries: list) -> str:
    """Merge measured facts into the channel's meta map.

    `meta + [...]` rather than replacing it: the entry channel already put an `id` there, and
    losing it would break `tag "$meta.id"` in every module.
    """
    if not entries:
        return expression
    return f"({expression}).map {{ meta, files -> [ meta + {_render_meta(entries)}, files ] }}"


def _groovy_text(text: str) -> str:
    """Text inside a Groovy double-quoted string: no interpolation, no early end."""
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$")


def _optional(channel, expression: str) -> str:
    """An input each run may leave empty (#460): its process gets the empty tuple it takes
    instead, so the same pipeline runs with or without the file."""
    if not channel.optional:
        return expression
    return f"params.{channel.param} ? ({expression}) : {_empty(channel.absent_width)}"


def _study(channel) -> str:
    """A channel read as given: a value channel for one study item, a queue for per-sample
    items, and a table of several study items read from its own CSV (#466)."""
    if channel.table is not None:
        return _table(channel)
    return _optional(channel, _as_value(_with_meta(channel.expression, channel.meta),
                                        channel.grain))


def _table(channel) -> str:
    """Several items for the study, one per row of the table at `params.<param>` (#466): each
    named, the name its `meta.id`, with the item facts a port selects on. A blank or repeated
    name stops the run naming the row; a file that does not exist stops it naming the file."""
    table, param = channel.table, channel.param
    facts = "".join(f", {fact}: row.{fact}" for fact in table.facts)
    files = ", ".join(f"file(row.{column}, checkIfExists: true)" for column in table.columns)
    return (f"Channel.fromPath(params.{param}, checkIfExists: true).splitCsv(header: true)"
            ".toList().flatMap { rows -> def seen = [] as Set; rows.withIndex().collect "
            "{ row, n -> if (!row.name) error(\"table " + param + " row ${n + 1} has no "
            "name\"); if (!seen.add(row.name)) error(\"table " + param + ": ${row.name} is "
            f"named twice\"); [ [id: row.name{facts}], {files} ] }} }}")


def _as_value(expression: str, grain: Grain) -> str:
    """A study's channel becomes a value channel; a per-sample one stays a queue."""
    return f"({expression}).first()" if grain is Grain.STUDY else expression
