# One condition parser, one class per fact kind, one check each

Fixes audit 4 findings X2, X15 (building part: measured-fact kinds, routes, sized directives) and
X16 (building part: port filling, emitting, goal facts, Groovy call text). Raw evidence is in
`.superpowers/audit-4/P1-1.md` and `P1-2.md`; the grouped findings are in
[audits](../../notes/audits.md), section 4. The plan is
[one condition parser](../plans/2026-12-21-one-condition-parser.md).

## Intent

A rule's `when` is the place where measured facts turn into choices. Today about ten functions read
it, each with its own idea of the grammar, so a condition can pass validation and then crash the
build, or mean three things in three places. The operator's ruling (2026-12-21) is one good,
abstract parser: a condition is read once, when its file loads, into a typed object, and everything
that asks a question of a condition asks that object.

The same audit found the same shape in the fact kinds, the routes, the "does this output fill this
port" test and the emitted file pair: one concept, spelled in many places. They are fixed here
because they meet the condition parser (a comparison's validity depends on the fact's kind) and
because the fix is the same: one class per kind, one registry, one method on the owner.

## What is wrong today

### Conditions (X2)

The grammar is `absent`, `present`, `{not: x}`, `{in: [...]}`, `"<op> <number>"` with op one of
`>= > <= < == !=`, and any other value for equality. It is held as raw `dict`/`str` and read in:

| Reader | Where | What it does |
|---|---|---|
| Build-time matcher | `comeni_core/logic/when.py:22,63-129` | Own `_OPS`; converts the literal with `type(actual)(literal)` |
| Load-time parser | `mendel_resolver/rules/format.py:20,35-55` | Second `_OPS`; `_comparison` reads the literal as `float` |
| Dead matcher | `rules/format.py:123-139` | `DecisionRow.matches`, no callers |
| Run-time condition, core | `comeni_core/plan/at_run.py:230-254` | `condition_of`; a bad comparison becomes equality |
| Run-time condition, resolver | `mendel_resolver/at_run.py:321-335` | `_spelled`; a bad comparison is refused |
| Case enumeration | `mendel_resolver/cases.py:59-84` | Reads `in` before `not` |
| Coverage, one fact | `rules/validate.py:333-420` | Own interval logic |
| Kind checks | `rules/validate.py:480-520` | Declared facts only |
| Contract readers | `declared/constraints.py:94-97,138-145,271-280`, `declared/contract.py:560-570`, `artifact/materialise.py:470-476,622-628` | Read `in` before `not`; one more literal reader |

Consequences, reproduced:

- `">= 70.0"` on an integer fact loads (the validator reads `70.0` as a whole number) and
  `matches({'read_length': '>= 70.0'}, …)` raises `TypeError`: `int("70.0")` fails, the literal
  stays a string, and `100 >= "70.0"` is compared. `">= 70.5"` on a derived integer fact loads too,
  because the integer check runs only for declared measurements (`validate.py:501`).
- `"< beta"`: the matcher compares strings (true for `alpha`); `condition_of` turns it into
  equality with the text `"< beta"`; `_spelled` refuses it.
- `{not: x, in: [...]}` is read `not`-first in `when.py:87`, `plan/at_run.py:243` and resolver
  `at_run.py:328`, and `in`-first in `cases.py:72`, `constraints.py:271` and `materialise.py:564`.
  Nothing refuses it.
- Coverage for one fact uses `_uncovered_interval`, which treats `> 70` and `< 70` as covering
  every value. At 70 no row fires and the decision falls to tier 4 without MD0311. The
  enumeration in `check_table` would find it but is told to ignore one-fact tables
  (`validate.py:563`, `len(facts) > 1`).

### Measured-fact kinds (X15)

`MeasurementKind` (`declared/measurement.py:39`) has six members and no behaviour. Each place
branches on it:

- Value checks twice: `MeasurementRegistry.check` (`measurement.py:321-370`) and
  `ParamDomain.refuse` (`contract.py:253-278`), with different messages (`minimum 1.0` against
  `minimum 1`). `ParamDomain` accepts `key` and `sample_ref` and then says "accepts a number".
- Ordered kinds twice: `cases.py:18` and `validate.py:33`.
- Integer text read three ways: `MeasurementRegistry.coerce` (`measurement.py:296`, no
  production caller) accepts `+5`; the samplesheet Groovy (`mendel_compiler/sheet.py:186`) accepts
  `-?\d+`; the frontend uses `Number(label)`.
- Samplesheet cells (`sheet.py:174-195`) compare `kind.value` strings; an unknown kind is parsed
  as a number.
- Other branches: `validate.py:185-188` (the `fits` table), `layers.py:298`, `at_run.py:366,373`,
  `premises.py:232`, `constraints.py:292-294`, `materialise.py:216`,
  `mendel_api/services/rules_ai.py:45`.

### Routes and sized directives (X15)

`Via` (`spell/routes.py:6`) says "each one needs its own code in the emitter". Questions about a
route are asked with `is Via.X` in `emit.py:960-966`, `contract.py:315-359`,
`pipeline.py:209,429`, `conformance.py:512,532`, `materialise.py:636` and resolver
`at_run.py:56`. Which routes can be decided at run time is stated three times (`at_run.py:52-56`,
`emit.py:960-966`, `emit.py:1118-1125`). `UNIT_TEMPLATES` (`spell/directives.py:64`) lists only
`memory`, and `_sized_at_run` (`emit.py:1118`) renders every templated directive as `MemoryUnit`
with the labels' memory as fallback. A second sized directive would validate and emit memory.

### One check, written many times (X16)

- "Does this output fill this port" (same type, the port's states a subset) is inline at
  `compatibility.py:68`, `router.py:128,184,503,537`, `resolve.py:120,545,619,625` and
  `mendel_api/services/registry_choices.py:84`. `Alternative` (`contract.py:47`) has no method.
- `emit` and `emit_config` are paired, and `"main.nf"`/`"nextflow.config"` spelled, at
  `pipeline_file.py:22,301`, `cli/report.py:127-130`, `cli/artifact_verbs.py:103-126`,
  `cli/resolve_verbs.py:183-184`, `mendel_api/services/gates.py:124-125`, `drafts.py:435-436,573`,
  `imported.py:89-90`, `services/bundle.py:97` and `wiener_api/services/artifacts.py:242`. Two
  constants exist: `bundle.WORKFLOW`/`CONFIG` and `EMITTED_FILES`.
- The goal's `when` facts: `GOAL_SHAPED` (`when.py:36`), `_GOAL_FACTS` (`format.py:56`),
  `_RESERVED` (`premises.py:72`).
- `emit.py` builds a call as text in `_call` (`:297`), then five wrappers take it apart again with
  `partition("(")` and two splitters, `_split_args` (`:324`) and `_split_first` (`:777`), that
  ignore string literals: `_split_args('ch_a.map { error("(") }, ch_b')` returns one argument.

## Goals

1. A condition is parsed once, when the model holding it is validated, into a typed object. A
   condition that cannot be read is refused there with a coded diagnostic.
2. Every reader asks the typed object: matching, tier, run-time spelling, cases, coverage, kind
   fit, words, literals. No module outside the parser reads a condition's raw form.
3. The kind check runs for every fact with a kind: declared, derived, or a parameter's domain.
4. Coverage is one algorithm for one or many facts, so `> 70` with `< 70` is refused (MD0311).
5. Each measured-fact kind is one class in one registry; nothing else branches on the kind.
6. Questions about a route are asked of a route class; the sized directive carries its own unit.
7. Port filling is one function; emitting is one entry point returning the files; the goal facts
   are one list; the emitter keeps a call as a structure until it renders it.
8. `tests/golden/example/main.nf`, `tests/golden/spine/main.nf` and
   `tests/fixtures/pipeline-v11/pipeline.yml` do not change. Serialized rules and contracts dump
   to the same bytes, so contract and layer digests do not move.

## Non-goals

- The other X15 kinds (runners, model providers, forge pieces, data sources, report blocks) and
  the other X16 check (two "is this Claude" tests). They belong to other parts' plans.
- The browser's integer reading (`Settings.tsx:41-58`, `ToolForm.tsx:184-207`). It is listed
  under Open in the plan; the API would need to publish each kind's text pattern.
- New condition tests (ranges, `between`). The design makes one a new class and a registry entry;
  none is added now.
- A per-route emitter class (see Alternatives).
- F4 (change kinds) and F6 (stub suffix) from P1-2.

## Design

### Fact kinds: `comeni_core/declared/fact_kinds.py`

```python
class FactKind(ABC):
    kind: ClassVar[MeasurementKind]
    ordered: ClassVar[bool] = False      # `>=`-style comparisons are meaningful
    whole: ClassVar[bool] = False        # values are integers
    row_only: ClassVar[bool] = False     # read from each samplesheet row, never stated
    refers_to_row: ClassVar[bool] = False  # names another row's sample (sample_ref)
    settable: ClassVar[bool] = True      # may be a parameter's domain
    python_type: ClassVar[str | None]    # the type `tools/generate_types.py` writes, or None

    def refuse(self, subject: str, value: object, *, values: Sequence[str] = (),
               minimum: float | None = None, maximum: float | None = None) -> str | None
    def points(self, cuts: Sequence[float], values: Sequence[str],
               extensible: bool) -> list[object] | None   # cases a table's rows can tell apart
    def bounded(self, points: list[object], minimum: float | None,
                maximum: float | None) -> list[object]
    def fits(self, domain: "FactKind") -> bool          # a fact of this kind may fill a setting of `domain`
    def cell_groovy(self, *, where: str, listed: str, minimum: float | None,
                    maximum: float | None) -> str       # the samplesheet cell's parse, as Groovy

class IntegerKind(_Ordered), NumberKind(_Ordered), BooleanKind, EnumKind, KeyKind, SampleRefKind

FACT_KINDS: Mapping[MeasurementKind, FactKind]
def fact_kind(kind: MeasurementKind) -> FactKind
OVERLAY_VALUE   # the sentinel an extensible enum may gain (moved from cases.py `_OTHER`)
```

`_Ordered` is a small shared base for the two numeric kinds (bounds, cuts, Groovy bounds). The
cell patterns are class constants, `IntegerKind.TEXT = r"-?\d+"` and
`KeyKind.TEXT = r"[A-Za-z0-9_.-]+"`, used by `cell_groovy`. The Groovy each class returns is
byte-identical to what `sheet.py` writes today.

`MeasurementRegistry.check` and `ParamDomain.refuse` call `fact_kind(kind).refuse(...)`. Today
they word every branch differently. `ParamDomain`'s wording wins in every branch, because it names
the subject first and was written for people:

| Branch | `check` today | After (both) |
|---|---|---|
| enum | `'x' is not a declared value for 'm'; allowed: a, b` | `m accepts a, b, and 'x' is none of them` |
| boolean | `'m' is a boolean, got 'x'` | `m accepts a boolean` |
| number / integer | `'m' is a number, got 'x'` / `'m' is an integer, got 1.5` | `m accepts a number` / `m accepts an integer` |
| minimum / maximum | `'m' has minimum 1.0, got 0` | `m has minimum 1, and 0 is below it` |
| key, sample_ref | `'m' is a key, read from each samplesheet row; …` | unchanged (`check` only: `ParamDomain` refuses the kind) |

`MeasurementRegistry.coerce` is deleted and nothing replaces it: no production code reads a fact
from text. `ParamDomain` refuses a kind whose `settable` is false (no registry contract declares
one; checked 2026-12-21).

### Conditions: `comeni_core/logic/condition.py`

One test on one fact is an `Expectation`. A whole `when` is a `When`.

```python
class PredicateError(ValueError)          # moved from logic/when.py: a condition cannot be evaluated
class ConditionError(PredicateError)      # a condition cannot be read

class Expectation(ABC):
    source: ParamValue | dict             # the text as written; what it serializes back to

    @classmethod
    @abstractmethod
    def claims(cls, raw: object) -> bool  # this shape is mine; the claims are disjoint
    @classmethod
    @abstractmethod
    def read(cls, raw: object) -> "Expectation"   # called only after `claims`; raises ConditionError
    @abstractmethod
    def holds(self, actual: object) -> bool       # `actual` is MISSING when the fact has no value
    @abstractmethod
    def at_run(self, fact: str) -> AtRunCondition
    def positive(self) -> bool                    # tests the data (tier 3), not its absence
    def about_presence(self) -> bool              # `present` or `absent`: the only tests a `given.` port takes
    def literals(self) -> list[ParamValue]        # values it names
    def cuts(self) -> list[float]                 # boundaries on an ordered line
    def probes(self) -> list[ParamValue]          # values worth trying (constraint setups)
    def refusal(self, kind: FactKind) -> str | None   # why it cannot test a fact of `kind`; uncoded
    def words(self) -> str                        # "is 3", "is one of a, b", "is not x", ">= 70"
    def __str__(self) -> str                      # str(self.source): what readers print today

class Absent, Present, Not, In, Compare, Equals

EXPECTATIONS: tuple[type[Expectation], ...] = (Absent, Present, Not, In, Compare, Equals)
MISSING   # sentinel: the fact has no value

def expectation(raw: object) -> Expectation
```

`expectation(raw)` returns `raw` unchanged if it is already an `Expectation`. Otherwise it asks
every class in `EXPECTATIONS` whether it claims `raw`. Exactly one may claim: none is MD0305, and
two is a defect in the classes, asserted. The claims do not depend on the order of the tuple:

- `Absent`, `Present`: the strings `"absent"`, `"present"`.
- `Not`: a mapping whose keys are exactly `{"not"}`. A list value is refused by `read` (MD0305, as
  the validator does today).
- `In`: a mapping whose keys are exactly `{"in"}`.
- `Compare`: a string whose first word is one of `>= > <= < == !=`. `read` requires the rest to be
  a number; otherwise MD0350 ("`< beta` looks like a comparison but `beta` is not a number"). The
  literal is held as `float`. `holds` compares numbers: an `int` or `float` actual (not `bool`)
  against the literal. A non-number actual raises `PredicateError` (MD0350). `at_run` gives
  `AtRunCondition(test=AtRunTest(op), operand=[literal])`, the float the pipeline file already
  records. `refusal` gives a reason for a kind that is not `ordered`, and for a non-whole literal
  on a `whole` kind; the validator codes it MD0310, which the resolver owns.
- `Equals`: a scalar (not a mapping, not a list) that no other class claims: not `"absent"`,
  `"present"`, and not a string whose first word is an operator.
- Any other mapping, including `{not: …, in: …}`, is claimed by nobody: MD0305.

`When` is an immutable mapping from fact name to `Expectation`, in the order written:

```python
class When(Mapping[str, Expectation]):
    @classmethod
    def parse(cls, raw: Mapping[str, object] | "When") -> "When"   # values raw or Expectation; a
                                                                    # ConditionError names its fact
    def raw(self) -> dict[str, object]                    # the dict as written, for serializing
    def extended(self, more: Mapping[str, object]) -> "When"   # a copy with more conditions
    def matches(self, facts: Mapping[str, Fact]) -> bool  # cohort refusal (MD0312) lives here
    def tier(self) -> Tier
    def facts(self) -> tuple[str, ...]
    def at_run(self, *, prefix: str = "") -> list[AtRunCondition]   # facts under `prefix`, sorted by fact
    def words(self) -> str
    def __str__(self) -> str                              # str(self.raw()), as printing the dict does today
    def __repr__(self) -> str

    @classmethod
    def __get_pydantic_core_schema__(cls, source, handler)   # validate with `parse`, serialize with `raw`
    @classmethod
    def __get_pydantic_json_schema__(cls, schema, handler)   # the schema of the dict, as today
```

These fields become `When`: `DecisionRow.when`, `ConstraintRow.when`, `Group.when`
(`contract.py:532`), `OutputPort.produced_when` (`When | None`) and `InputPort.select`
(`When | None`). Defaults become `Field(default_factory=When)`. Serializers that leave an empty
`when` out test `raw()`. Parsing happens when the model validates, which is when the file loads.
Serializing writes back the source as written, so dumps, digests (`model_dump_json`) and the
OpenAPI schema stay the same.

`InputPort.select` keeps today's narrower grammar: a validator keeps its keys `MeasurementId`s
and refuses any expectation but `Equals`, `Present` and `Absent` (what `ParamValue` allowed:
`{status: tumor}`, `{control: present}`).

`logic/when.py` is deleted; `Fact`, `PredicateError` and the `when` functions' callers move to
`condition.py` and the `When` methods. `plan/at_run.condition_of` and resolver `_spelled` are
deleted; `AtRunCondition`s come from `Expectation.at_run(fact)` and `When.at_run`.

A `model_copy` does not validate. The one site that extends a row's `when` by copy
(`mendel_resolver/proposals.py:188`) passes `row.when.extended(...)`, which is already a `When`.

**Where a refusal is reported.** A `ConditionError` raised while a model validates arrives as a
pydantic `ValidationError`. Contracts already turn that into MD0002 with the file and field
(`declared/layered.py:393`), and the `ConditionError` text (with its own code and fact) is kept in
it. Rule files do not: `rules/table.py:113-119` calls `model_validate` bare. `parse()` there
catches `ValidationError` around both calls and raises `RuleValidationError` with the file, the
decision key from the raw block, and the first error's message, so the code (MD0305, MD0350) stays
first in the text that `pytest.raises(match=…)` and people read.

The cohort check stays in `When.matches`, which skips it for facts in `GOAL_FACTS`.

### Goal facts

`comeni_core/goal/premise.py` declares `REQUIRED_STATES = "required_states"` and
`GOAL_FACTS: frozenset[str] = frozenset({REQUIRED_STATES})`. `condition.py`, `rules/format.py`,
`rules/validate.py`, `rules/table.py` and `premises.py` import them. Other uses of the string are
not the `when` fact and stay: the goal model's field (`goal/asked.py`), the list of goal parts not
looked for (`artifact/landed.py:134`) and frozen migration data (`mendel_api/migration_data/`).

### Coverage

`check_table` enumerates cases for every fact count; the case points come from
`fact_kind(kind).points(cuts, values, extensible)` with cuts from each `Expectation.cuts()`, then
`fact_kind(kind).bounded(points, minimum, maximum)` for a declared fact, as `cases()` already does.
`_check_exhaustive`, `_uncovered_interval`, `_uncovered_values` and `_sole_premise` are deleted.
When the gap is `OVERLAY_VALUE`, MD0311 keeps the hint the deleted check gave ("coverage today is
not coverage tomorrow; add a catch-all").

Enumeration judges every one-fact table, not just declared ordered and enum facts with comparison
rows. Four kinds of table that load today are refused (registry v0.9.2 has none of them):

- `> 70` with `< 70`: 70 is uncovered.
- a one-fact boolean table that names only one value
- a one-fact table over a derived fact with a gap
- a one-fact integer table of equalities (`{n: 1}`, `{n: 2}`): 0 and 3 are uncovered

### Routes and sized directives: `comeni_core/spell/routes.py`, `spell/directives.py`

```python
class Route(ABC):
    via: ClassVar[Via]
    omittable: ClassVar[bool]          # an unanswered setting falls back to the tool's default
    keyed: ClassVar[bool]              # a param on this route names an `ext` key
    carried_in_meta: ClassVar[bool]    # the value travels in the sample's `meta` (pipeline.py:861)
    def decided_at_run(self, template: str | None) -> bool   # can read a fact from the task's meta

class ExtRoute, MetaRoute, DirectiveRoute, PositionalRoute
ROUTES: Mapping[Via, Route]
def route(via: Via) -> Route
OMITTABLE = frozenset(v for v, r in ROUTES.items() if r.omittable)   # kept, derived

@dataclass(frozen=True)
class Unit:                            # a directive whose value names a unit
    directive: str                     # "memory"
    templates: frozenset[str]
    nextflow_type: str                 # "MemoryUnit"
    label_unit: str                    # the unit a label's value is in: "GB"
    def label_pattern(self) -> str     # rf"{directive} = \{{ (\d+)\.{label_unit}", read from RESOURCE_LABELS
UNITS: Mapping[str, Unit] = {"memory": Unit(...)}
UNIT_TEMPLATES = {d: u.templates for d, u in UNITS.items()}   # kept, derived
```

Resolver `at_run.per_task`, emitter MD0330 (`emit.py:960-966`, `1118-1125`), the contract's key
and template checks and `pipeline.py:861` ask `route(via)`. `_sized` (`emit.py:1095`, a value
known at build) and `_sized_at_run` (`emit.py:1118`) take the type from `UNITS[setting.name]`;
`_label_memory` becomes `_label_values(unit)`, reading labels with `unit.label_pattern()`.
Emitter functions that gather one route's settings (`_meta_injection`, `_check_measuring`'s meta
test, `_ext_scope`, `_directive_scope`) select with `setting.via is Via.X`; that is a destination,
not a question about the route, and the guard lists those functions by name.

### Port filling: `comeni_core/declared/contract.py`

```python
def fills(type_id: str, states: Iterable[str], wanted_type: str, wanted_states: AbstractSet[str]) -> bool
class Alternative:
    def accepts(self, type_id: str, states: Iterable[str]) -> bool   # fills(type_id, states, self.type_id, self.states)
```

Sites, all converted: `compatibility.py:68` (names, not attributes), `router.py:128,184,503,537`,
`resolve.py:120,545,619,625`, `mendel_api/services/registry_choices.py:84`, and three that split
the test over two statements: `comeni_core/declared/registry.py:121-125` (`producers_of`, after
indexing by type), `mendel_api/services/candidates.py:142-144`, `mendel_resolver/validate.py:133-135`.
`mendel_forge/proposals/validate.py:101,368` compare a type's states with the states its
declaration allows; that is a different question and stays.

### Emitting: `mendel_compiler/emission.py`

```python
EMITTERS: tuple[tuple[str, Callable[[Pipeline], str]], ...] = ((WORKFLOW, emit), (CONFIG, emit_config))
def emitted(pipeline: Pipeline) -> dict[str, str]   # file name -> text, in EMITTERS order
```

The names stay in `comeni_core/artifact/bundle.py` (`WORKFLOW`, `CONFIG`), which also takes
`EMITTED_FILES = (WORKFLOW, CONFIG)`; a test checks it equals the names in `EMITTERS`.
`pipeline_file.py` imports `EMITTED_FILES` from `bundle` and keeps its lazy import of the emitter.
Every site listed above calls `emitted` and loops over it. `emit` and `emit_config` stay public for
the tests that read one file.

### Calls in the emitter: `mendel_compiler/emit.py`

```python
@dataclass(frozen=True)
class Call:
    process: str
    args: tuple[str, ...]
    def with_arg(self, n: int, arg: str) -> "Call"
    def render(self) -> str              # f"{process}({', '.join(args)})"
```

`_call` returns a `Call`; the crossing, folding, guard, filter and remeta wrappers take and return
one. Statements are rendered once, where `_calls` returns its lines. `_split_args` and
`_split_first` are deleted.

### Who calls what

| Question | Asked of |
|---|---|
| Does this row match these facts | `row.when.matches(facts)` |
| What tier does the row earn | `row.when.tier()` |
| How is it decided in the run | `row.when.at_run()`, or `row.when[fact].at_run(fact)` for one fact |
| Can this condition test this fact | `expectation.refusal(fact_kind(kind))`, coded MD0310 by the validator |
| Which cases can the rows tell apart | `fact_kind(kind).points(cuts, …)` |
| Is this value legal for this fact or setting | `fact_kind(kind).refuse(...)` |
| How does the run read this cell | `fact_kind(kind).cell_groovy(...)` |
| Can this route be decided at run time | `route(via).decided_at_run(template)` |
| Does this output fill this port | `alternative.accepts(type_id, states)` |
| What files does a pipeline emit | `emitted(pipeline)` |

## Alternatives considered

- **Keep `when` a raw dict and attach a parsed copy (private attribute).** Smaller diff: readers
  keep working while they move. Cost: two representations that can drift, and a reader can still
  read the raw dict, which is the fault. Rejected; a typed `when` field makes the type checker find
  every reader.
- **Normalize the source on load (write `">= 70.0"` as `">= 70"`).** Rejected: dumps and digests
  would move.
- **Resolve the kind at parse time.** A condition would need the measurement registry to load,
  and contracts load before the stack. Rejected; kind fit is `refusal(kind)` at validation.
- **Put the samplesheet Groovy in a compiler-side registry keyed by kind.** Keeps Nextflow text
  out of core, at the cost of a second registry that must cover the same kinds. Rejected:
  core already holds Nextflow knowledge (`spell/directives.py`), and one class per kind is the
  rule. `literal()` stays in the compiler; the caller passes the rendered `listed`.
- **A route class that renders its own emission.** The four routes write to three different
  places in two files; moving that would rewrite most of `emit.py` (1378 lines) with the golden
  files at risk. Deferred; listed under Open in the plan.
- **Try the classes in a fixed order, first claim wins.** Shorter, but the order then carries
  the meaning (`Equals` would accept `">= 70"` if it came first): an if-chain under a registry's
  name. Rejected for disjoint claims, checked by a test.
- **One splitter that respects quotes, instead of a `Call`.** Smaller, but keeps re-parsing our
  own output. Rejected; the structure is cheaper to keep than to recover.

## What changes for registry authors

- A condition that cannot be read is refused when the file loads, with its file and decision:
  `"< beta"` (MD0350), `{not: x, in: [...]}` (MD0305), `{not: [a, b]}` (MD0305, as before).
- A comparison on a derived integer fact with a non-whole boundary is refused (MD0310), as it
  already is for a declared one.
- Every one-fact table is checked by enumeration. The MD0311 text names the uncovered value
  (`no row matches read_length = 70`) rather than an interval. Newly refused: `> x` with `< x`;
  a boolean table naming one value; a derived-fact table with a gap; an integer table of
  equalities without a catch-all.
- A tool's `select:` on an input keeps its grammar: equality, `present`, `absent`.
- A parameter domain of kind `key` or `sample_ref` is refused.
- Today's registry (v0.9.2) uses `{}`, `">= 70"` and `"< 70"` only; none of it changes. No
  registry step is needed.
