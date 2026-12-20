"""A sample sheet: `params.input` is a CSV, and every per-sample channel is a projection of
one of its columns (#466, #484). The Groovy that reads it, and the test and stub sheets the
gates and a bundle write."""

from comeni_core.artifact.pipeline import Grain, Pipeline
from comeni_core.data.key import PATTERN

from mendel_compiler.groovy import _channel_name, _study, _with_meta
from mendel_compiler.groovy_lookup import literal

SAMPLESHEET = "ch_samplesheet"
"""The parsed table, which every sample-scoped channel is a projection of."""


SAMPLE_COLUMN = "sample"
"""The column carrying a sample's identifier. **Mendel never sees a value in it** — invariant
15: the pipeline references `params.input`, and the rows are the laboratory's."""


def _from_samplesheet(pipeline: Pipeline) -> list[tuple[str, str]]:
    """`params.input` is a CSV, and each sample-scoped channel is a projection of one column.

    ═══ WHY A TABLE AND NOT TWO GLOBS ════════════════════════════════════════════════════════

    Two `fromFilePairs` calls zip by position, so nothing ties a sample's reads to *its own*
    annotation — the pipeline would run, pair sample 1's reads with sample 3's GTF, and produce
    a counts matrix nobody could tell was wrong. A row is what makes *reads with their
    respective annotations* expressible at all.

    ═══ NO EXPLICIT JOIN TO DERIVE THEM, AND THAT IS DELIBERATE ═════════════════════════════

    Every sample-scoped channel derives from **one** `splitCsv`, so they emit in row order and
    a process consuming several of them sees one row's values together. Joining them back on
    `meta.id` would be re-deriving an alignment that was never lost — and `.join()` on a queue
    is a synchronisation point, so it would also make the pipeline wait for the whole table
    before the first sample could start. A shared slot whose contract pairs two per-sample
    ports (`by_sample`, #464) still joins them at the call; the projections share
    `[id: row.sample]` and duplicate ids are refused, so that join is exact.

    A run-scoped channel is untouched: it is one file for the whole analysis, it has its own
    `params.<name>`, and it has no column.
    """
    lines = [
        (
            SAMPLESHEET,
            f"Channel.fromPath(params.input, checkIfExists: true)"
            f".splitCsv(header: true)"
            f"{_safe_names()}"
            f"{_no_duplicate_ids(any(c.units for c in pipeline.channels))}{_cells(pipeline)}",
        )
    ]
    carried = {f.describes for f in pipeline.sheet_facts}
    for channel in pipeline.channels:
        if channel.grain is not Grain.SAMPLE:
            lines.append(
                (
                    _channel_name(channel.name),
                    _study(channel),
                )
            )
            continue
        if channel.optional:
            # A column some rows may leave blank needs per-row placeholders (#466).
            raise ValueError(f"{channel.name} is a per-sample input each run may leave empty, "
                             "which a samplesheet cannot carry yet (#466)")
        payload = _files(channel, pipeline)
        # The row's facts ride on the input they describe (#466), parsed and checked above.
        identity = (f"[id: row.{SAMPLE_COLUMN}] + row.comeni" if channel.type_id in carried
                    else f"[id: row.{SAMPLE_COLUMN}]")
        if channel.type_id in carried and _keys(pipeline):
            identity += " + [comeni_groups: row.comeni_groups]"
        name = _channel_name(channel.name)
        if channel.units:
            # One item per row, each knowing how many rows its sample has (#466): merged below.
            identity += " + [comeni_units: row.comeni_units]"
            name = f"{name}_rows"
        projection = f"{SAMPLESHEET}.map {{ row -> [ {identity}, {payload} ] }}"
        lines.append((name, _with_meta(projection, channel.meta)))
    return lines


def _files(channel, pipeline: Pipeline) -> str:
    """A row's files for one input: each named file, a blank cell stopping the run naming it;
    and where a fact is read off the row, one file or two as the row gives (#466)."""
    def one(column: str) -> str:
        return (f"file(row.{column} ?: error(\"samplesheet sample ${{row.{SAMPLE_COLUMN}}}, "
                f"column {column} is required\"))")
    if len(channel.columns) == 1:
        return one(channel.columns[0])
    first, second = channel.columns[0], channel.columns[1]
    if any(f.from_row and f.column == second for f in pipeline.sheet_facts):
        given = f"(row.{second} != null && row.{second}.trim() != '')"
        return f"({given} ? [ {one(first)}, file(row.{second}) ] : [ {one(first)} ])"
    return "[ " + ", ".join(one(c) for c in channel.columns) + " ]"


def _cells(pipeline: Pipeline) -> str:
    """Each row's facts, parsed and checked before any sample is processed (#466): every cell
    its declared kind and values, a blank only where the fact is optional, `auto` only where a
    step measures it. A bad cell stops the run naming the row, the sample and the column. The
    parsed values sit on `row.comeni`: each fact under its id and under a module's key, and
    `comeni_from`, which facts the row stated."""
    if not pipeline.sheet_facts:
        return ""
    values = ",\n".join(f"                {f.measurement}: {_cell(f)}"
                        for f in pipeline.sheet_facts)
    keys = [f"{m.key}: {_translated(f, m)}" for f in pipeline.sheet_facts for m in f.meta
            if m.key != f.measurement]
    module = (" + [" + ", ".join(keys) + "]") if keys else ""
    return (
        ".toList().flatMap { rows ->\n"
        "        rows.withIndex().collect { row, i ->\n"
        "            def n = i + 1\n"
        "            def v = [\n" + values + "\n            ]\n"
        "            row + [comeni: v" + module + " + [comeni_from: v.findAll { it.value != null }"
        ".collectEntries { [it.key, 'cell'] }]]\n"
        "        }\n"
        "    }" + _group_sizes(pipeline) + _references(pipeline)
    )


def _references(pipeline: Pipeline) -> str:
    """A reference to another row names a sample this samplesheet has; one that does not stops
    the run naming both rows (#466)."""
    refs = [f.measurement for f in pipeline.sheet_facts if f.kind.value == "sample_ref"]
    if not refs:
        return ""
    checks = "\n".join(
        f"        rows.each {{ row -> if (row.comeni.{r} != null && !ids.contains(row.comeni.{r})) "
        f"error(\"samplesheet sample ${{row.{SAMPLE_COLUMN}}}: {r} names ${{row.{r}}}, which is "
        "no row of this samplesheet\") }"
        for r in refs)
    return (".toList().flatMap { rows ->\n"
            f"        def ids = rows.collect {{ it.{SAMPLE_COLUMN} }} as Set\n"
            f"{checks}\n"
            "        rows\n"
            "    }")


def _keys(pipeline: Pipeline) -> list[str]:
    """The keys some step gathers by (#466), sorted."""
    return sorted({i.by for s in pipeline.steps for i in s.inputs if i.by is not None})


def _group_sizes(pipeline: Pipeline) -> str:
    """Each row learns how many samples share each key's value with it, so a group gathers as
    soon as its own samples are done (#466)."""
    keys = _keys(pipeline)
    if not keys:
        return ""
    # Samples, not rows: a sample's lanes are one member of its group (final review C1).
    counts = ", ".join(f"{k}: rows.groupBy {{ it.comeni.{k} }}.collectEntries {{ v, rs -> "
                       f"[v, rs*.{SAMPLE_COLUMN}.unique().size()] }}" for k in keys)
    sizes = ", ".join(f"{k}: sizes.{k}[row.comeni.{k}]" for k in keys)
    return (".toList().flatMap { rows ->\n"
            f"        def sizes = [{counts}]\n"
            f"        rows.collect {{ row -> row + [comeni_groups: [{sizes}]] }}\n"
            "    }")


def _cell(fact) -> str:
    if fact.from_row is not None:
        # Read off the row (#466): whether its input's second file is given.
        return f"(row.{fact.column} != null && row.{fact.column}.trim() != '')"
    return _stated_cell(fact)


def _stated_cell(fact) -> str:
    """One cell as a closure call: its value; `null` for a blank the fact may leave, or `auto`
    where a step measures it; otherwise a stop naming the row, the sample and the column. Only
    declared identifiers and values, each checked substitutable, reach the message."""
    where = f"samplesheet row ${{n}} (sample ${{row.{SAMPLE_COLUMN}}}), column {fact.column}"
    listed = ", ".join(literal(v, f"samplesheet column {fact.column}") for v in fact.values)
    kind = fact.kind.value
    if kind == "enum":
        parsed = (f"c in [{listed}] ? c : error(\"{where}: '${{c}}' is not one of "
                  f"{', '.join(fact.values)}\")")
    elif kind == "boolean":
        parsed = (f"c == 'true' ? true : c == 'false' ? false : "
                  f"error(\"{where}: '${{c}}' is not one of true, false\")")
    elif kind in ("key", "sample_ref"):
        # A laboratory's identifier for a relation (#466): letters, digits and `_ . -` only.
        parsed = (f"c ==~ /[A-Za-z0-9_.-]+/ ? c : error(\"{where}: '${{c}}' is not a key: "
                  "letters, digits and _ . - only\")")
    else:
        number = ("c ==~ /-?\\d+/ ? (c as long)" if kind == "integer"
                  else "c.isBigDecimal() ? (c as BigDecimal)")
        what = "a whole number" if kind == "integer" else "a number"
        parsed = f"{number} : error(\"{where}: '${{c}}' is not {what}\")"
        bounds = []
        if fact.minimum is not None:
            bounds.append(f"x < {float(fact.minimum)!r} ? error(\"{where}: '${{c}}' is below "
                          f"{_shown(fact.minimum)}\")")
        if fact.maximum is not None:
            bounds.append(f"x > {float(fact.maximum)!r} ? error(\"{where}: '${{c}}' is above "
                          f"{_shown(fact.maximum)}\")")
        if bounds:
            parsed = f"{{ -> def x = ({parsed}); " + " : ".join(bounds) + " : x }()"
    blank = "null" if not fact.required else f'error("{where} is required")'
    auto = ("null" if fact.auto
            else f'error("{where}: auto is allowed only where the run measures the fact")')
    return (f"({{ -> def c = (row.{fact.column} ?: '').trim(); "
            f"c == '' ? {blank} : c == 'auto' ? {auto} : ({parsed}) }}())")


def _shown(number: float) -> str:
    return str(int(number)) if float(number).is_integer() else str(number)


def _translated(fact, key) -> str:
    """The fact under a module's key, spelled as that module expects (`paired` true is
    `single_end` false)."""
    var = f"v.{fact.measurement}"
    if not key.translate:
        return var
    pairs = ", ".join(f"({literal(t.when, fact.column)}): {literal(t.then, fact.column)}"
                      for t in key.translate)
    return f"({var} == null ? null : [{pairs}][{var}])"


UNIT_COLUMN = "unit"
"""The column telling one sample's rows apart, such as its lanes, where an input may span several
rows per sample (#466)."""


def _no_units_twice() -> str:
    """Rows sharing a sample are its units; a repeated sample and unit is refused, naming them.
    Each row learns how many its sample has, so its lanes gather as soon as they are all done
    (#466)."""
    return (
        ".toList().map { rows ->\n"
        "        def keys = rows.collect { \"${it.sample} unit ${it.unit ?: ''}\" }\n"
        "        def twice = keys.countBy { it }.findAll { _k, v -> v > 1 }.keySet()\n"
        "        if (twice) {\n"
        "            error \"samplesheet has a repeated sample and unit: \" +\n"
        "                \"${twice.join(', ')}. \" +\n"
        "                \"Each row is one unit of a sample, such as a lane; give each its own.\"\n"
        "        }\n"
        "        def units = rows.collect { it.sample }.countBy { it }\n"
        "        rows.collect { it + [comeni_units: units[it.sample]] }\n"
        "    }.flatMap { it }"
    )


def _merging(pipeline: Pipeline) -> tuple[Pipeline, list[str]]:
    """Each input whose rows may repeat a sample, merged before anything reads it (#466): its
    rows split into one-row samples, which pass straight on, and samples with several, gathered
    by `groupKey` sized from the sheet and merged; the two streams make the input's channel. The
    rest of the emitter then sees a pipeline whose readers take that channel, one item per
    sample, and no merging step."""
    by_channel = {c.name: c for c in pipeline.channels}
    merges = [step for step in pipeline.steps if step.inputs and step.inputs[0].channel
              and by_channel[step.inputs[0].channel].units]
    if not merges:
        return pipeline, []
    lines, rewired = [], {}
    for step in merges:
        channel = _channel_name(step.inputs[0].channel)
        out = next(iter(_outputs_read(pipeline, step.id)), "reads")
        rewired[f"{step.id}.{out}"] = step.inputs[0].channel
        lines += [
            f"{channel}_units = {channel}_rows.branch {{ it -> one: it[0].comeni_units == 1; "
            "many: true }",
            f"{step.process}({channel}_units.many.map {{ meta, files -> "
            "[ groupKey(meta.id, meta.comeni_units), meta, files ] }.groupTuple().map { "
            "key, metas, files -> def m = metas[0]; "
            "def differ = metas.collectMany { x -> x.findAll { k, v -> m[k] != v }*.key }"
            ".unique(); if (differ) error(\"samplesheet sample ${m.id}: its rows disagree on "
            "${differ.join(', ')}\"); [ m, files.flatten() ] })",
            f"{channel} = {channel}_units.one.mix({step.process}.out.{out})",
        ]
    steps = []
    for step in pipeline.steps:
        if step in merges:
            continue
        inputs = [i.model_copy(update={"source": None, "channel": rewired[i.source]})
                  if i.source in rewired else i for i in step.inputs]
        steps.append(step.model_copy(update={"inputs": inputs}))
    return pipeline.model_copy(update={"steps": steps}), lines


def _outputs_read(pipeline: Pipeline, step_id: str) -> list[str]:
    return sorted({i.source.partition(".")[2] for s in pipeline.steps for i in s.inputs
                   if i.source and i.source.partition(".")[0] == step_id})


def _safe_names() -> str:
    """Refuse a sample whose name is not a key (`comeni_core.data.key`): nf-core's modules write it
    into a shell script as it is, so `S1$(id -u)` ran as a command. Comeni sends keys; this holds a
    samplesheet somebody wrote to the same rule."""
    return (
        ".map { row ->\n"
        f"        if (!(row.{SAMPLE_COLUMN} ==~ /{PATTERN}/)) {{\n"
        f"            error \"samplesheet sample '${{row.{SAMPLE_COLUMN}}}': a sample's name may "
        "hold only letters, digits, '_', '.' and '-', and may not start with '.' or '-'\"\n"
        "        }\n"
        "        row\n"
        "    }")


def _no_duplicate_ids(units: bool = False) -> str:
    """Refuse a table whose sample ids repeat, naming them. Plan 5B §5.4.

    Two sample-scoped channels are aligned by row, so a sample split across lanes or flowcells —
    several rows carrying one id — silently becomes several independent samples with the same
    name, and every per-sample output overwrites the last.

    **Refusing is honest and cheap; merging is not.** nf-core's answer is `cat_fastq`, a grouping
    step before anything else, and a step that changes cardinality on its way through is exactly
    what §10.5 says the contract model cannot express at all. So this says so rather than
    guessing, and names the ids so the person can fix the table.

    Emitted into the pipeline because that is where the table is: Mendel never reads one
    (invariant 15), so the only place this check can run is the run itself. Where an input may
    span several rows per sample, a repeated sample is its units instead (#466).
    """
    if units:
        return _no_units_twice()
    return (
        ".toList().map { rows ->\n"
        "        def seen = rows.collect { it.sample }\n"
        "        def twice = seen.countBy { it }.findAll { _k, v -> v > 1 }.keySet()\n"
        # **The `+` goes at the END of a line, and running it is what found that.** Groovy
        # continues a statement when a line ends with an operator; a line *beginning* with `+`
        # is a new statement applying unary plus to a string, so the message silently truncated
        # to "samplesheet has duplicate sample ids: " — the words before the first break, with
        # no ids. `nextflow lint` passed it, because it is valid Groovy that means something
        # else.
        "        if (twice) {\n"
        "            error \"samplesheet has duplicate sample ids: ${twice.join(', ')}. \" +\n"
        "                \"Each row is one sample; a sample split across lanes needs \" +\n"
        "                \"merging before this pipeline, which Mendel does not emit.\"\n"
        "        }\n"
        "        rows\n"
        "    }.flatMap { it }"
    )


STUB_SAMPLESHEET = "stub-data/samplesheet.csv"
"""What the `stub_data` profile points `params.input` at when the pipeline takes a table (#542):
two rows of empty files, written by `gates.materialise_stub_data`."""


STUB_SAMPLES = ("sampleA", "sampleB")
"""Two rows, not one: with one, a queue of one and a value channel look the same."""


def stub_samplesheet(pipeline: Pipeline, data: str) -> tuple[str, list[str]]:
    """The stub samplesheet's text and the files its cells name, under `data` (#542). A row per
    `STUB_SAMPLES`, each column an empty file, each fact the test samplesheet's value."""
    columns: list[str] = [SAMPLE_COLUMN]
    rows: list[list[str]] = [[sample] for sample in STUB_SAMPLES]
    files: list[str] = []
    for channel in pipeline.channels:
        if channel.grain is not Grain.SAMPLE:
            continue
        suffix = ".fastq.gz" if channel.type_id == "fastq.reads" else ".txt"
        for column in channel.columns:
            columns.append(column)
            for sample, row in zip(STUB_SAMPLES, rows, strict=True):
                name = f"{sample}_{column}{suffix}"
                files.append(name)
                row.append(f"{data}/{name}")
    for fact in pipeline.sheet_facts:
        columns.append(fact.column)
        for row in rows:
            row.append(_test_cell(fact))
    if any(c.units for c in pipeline.channels):
        columns.append(UNIT_COLUMN)
        for row in rows:
            row.append("1")
    return ",".join(columns) + "\n" + "".join(",".join(r) + "\n" for r in rows), files


TEST_SAMPLESHEET = "test-samplesheet.csv"
"""What the `test` profile points `params.input` at when the pipeline takes a table.

Written by `gates.materialise_test_samplesheet`, never by the emitter: the pipeline references
a path and the harness supplies the file, which is the same split `stub-data/` already makes.
"""


def test_samplesheet(pipeline: Pipeline) -> str:
    """The `test` profile's samplesheet: **one row**, from each type's declared `test_data`.

    One row is enough and two would be a claim this repository cannot back. A second row needs a
    second sample's URLs and the vocabulary declares one per type — inventing a second by reusing
    the first would give the run two samples with identical data and identical results, which
    looks like a fan-out test and is not one. `tests/emit/test_fan_out.py` runs two *stub* pairs,
    where a fixture costs nothing; here the fixture is somebody else's dataset.

    What this row does prove is the thing `-stub-run` cannot: that each column is wired to the
    input it names. A stub never reads its inputs, so a column pointing at nothing is exactly as
    green as one pointing at a genome — which is how two modules shipped with hollow references.
    """
    by_param = {name: channel for channel in pipeline.channels for name in channel.params}
    columns: list[str] = [SAMPLE_COLUMN]
    values: list[str] = ["test"]
    for channel in pipeline.channels:
        if channel.grain is not Grain.SAMPLE:
            continue
        for column, url in zip(channel.columns, by_param[channel.param].test_data, strict=False):
            columns.append(column)
            values.append(url)
    # Each fact column gets a value its check accepts (#466): `auto` where the run measures it,
    # the first allowed value, `true`, or the smallest number allowed.
    for fact in pipeline.sheet_facts:
        columns.append(fact.column)
        values.append(_test_cell(fact))
    if any(c.units for c in pipeline.channels):
        columns.append(UNIT_COLUMN)
        values.append("1")
    return ",".join(columns) + "\n" + ",".join(values) + "\n"


def _test_cell(fact) -> str:
    if fact.auto:
        return "auto"
    if fact.values:
        return fact.values[0]
    if fact.kind.value == "boolean":
        return "true"
    return _shown(fact.minimum if fact.minimum is not None else 1)
