---
name: code-health
description: Find and fix design faults in Comeni's code - copies kept in step by hand, switches on a kind, two ways to do one thing, shallow pass-through layers, raw data beside a typed owner, a job in the wrong place, tests that cannot fail. Use before implementing a plan task that adds or changes a kind, a shared value or a boundary; at the end of each plan on its whole branch; on a package or folder when asked to audit or tidy it; and on a diff before committing a change that touches shared values, kinds or more than one package.
---

# Code health

Comeni's code should be easy to follow and hard to break: each idea lives in one place, a module
hides its decisions behind a simple interface, and nothing is glued together by hand. This skill
finds where the code falls short and fixes it, with a test that proves each fix.

It draws on three bodies of work, held here in our own words with Comeni examples in
`references/smells.md`:

- **A Philosophy of Software Design** (Ousterhout): deep modules with simple interfaces;
  information hiding; complexity pulled down into the module, not pushed onto callers; errors
  defined out of existence where possible; each layer a different abstraction, no pass-through.
- **Refactoring** (Fowler): code smells as the signs to look for, and named refactorings as the
  way to fix them, in small steps that keep the tests green.
- **Object-oriented design principles**: SOLID (one responsibility; open to a new kind without
  editing callers; depend on interfaces) and GRASP (the information expert does the work; low
  coupling, high cohesion; polymorphism instead of switches; a stable interface in front of what
  varies).

## Research before implementing

Before changing code, read `references/smells.md` for the smells the target is likely to have,
and look up the matching principle or refactoring in its source (the book's catalogue,
refactoring.com, or a reputable summary) when the reference's line is not enough to decide. In
the report, name the smell and the refactoring used, so a reader can follow the reasoning. This
costs tokens; it is meant to. Do not copy text from the books: describe in your own words.

## Targets and depth

| Target | When | Depth |
|---|---|---|
| A diff (`git diff`, staged or a commit range) | before committing a change that touches a kind, a shared value or two packages | the changed lines and every reader of what they define |
| A plan task | before implementing it | the code the task changes and the abstraction it should extend |
| A package or folder | when asked | sample the likeliest places first (see "Where faults hide") |
| A branch | at the end of each plan | the whole `git diff main...HEAD`, fresh eyes |

Stop and report at about 50 tool calls on a package or branch; say what was not reached.

## The steps

1. **Scope.** Name the target and what it owns. List its kinds, shared values and boundaries.
2. **Find.** For each smell in `references/smells.md`, search the target the way that smell is
   found (the reference gives a search for each). Follow a finding out of the target when it
   crosses a boundary, and say so.
3. **Prove.** Show each finding by running something: a pure function through
   `uv run python -c`, a build into a scratch folder, a test that fails today. Reading is not proof;
   say which findings were only read. Never run bare `pytest` over `packages/` (database fixtures
   truncate tables); use `make test` or paths without database fixtures.
4. **Rank.** Wrong result (a person gets a wrong answer), misleading (a screen or record says
   something untrue), fragile (right today, nothing keeping it so). Fix in that order.
5. **Fix.** For each finding, in small steps:
   - write a test that fails because of the fault, and watch it fail;
   - apply the named refactoring: give the idea one owner, move behaviour to the object with the
     data, replace the switch with one class per kind in one registry, delete the old path;
   - run the tests; keep them green after every step;
   - add a guard where the fault could be written again (a test that fails if someone copies the
     list, switches on the kind, or bypasses the owner), and record it in
     `tests/fixtures/guard-ledger.md` with evidence that it fails against the fault.
6. **Report.** What was found, proved, fixed, guarded; what was left and why; any decision that
   belongs to the operator (a design trade-off, a registry change, wording on screen, anything
   irreversible such as a migration).

## What not to do

- Do not add a layer that only passes calls through, or an interface with one implementation and
  no second in sight. Depth beats layers.
- Do not fix by adding a third copy that "agrees" with the other two. Remove copies.
- Do not keep an old path "for compatibility" beside its replacement unless the operator asks.
- Do not change behaviour a person sees without saying so in the report.
- Do not widen the task: a finding outside the target goes in the report, not in this change,
  unless the operator asked for a sweep.

## Where faults hide in Comeni

- Lists of states, kinds and labels typed in both Python and `frontend/src`.
- `if`/`match`/dict-of-strings over a kind name in routes, services and React components.
- Code that reads `pipeline.yml`, a stored build or a request body as a dict.
- Two functions in different packages that answer the same question.
- Tests that fake the thing under test (a mocked API, a stubbed runner) and so cannot see the
  fault.
- Recent replacements: search for the old name, the old route, the old helper.
