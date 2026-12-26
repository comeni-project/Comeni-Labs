# Smells, the principle they break, and the fix

Each entry: what it looks like, how to find it, the principle, the named refactoring, and an
example from Comeni (audit 4, `docs/notes/audits.md`). The names follow Fowler's Refactoring and
Ousterhout's A Philosophy of Software Design; the wording is ours.

## Duplicated knowledge (shotgun surgery)

- **Looks like:** the same list, label, number, path or rule written in two or more places, kept in
  step by hand. A change means editing all of them.
- **Find:** grep for the literal values (`"succeeded", "failed"`, `"main.nf"`, `"s3://"`); grep the
  browser for words the server also defines.
- **Principle:** information hiding; one owner per piece of knowledge (GRASP information expert).
- **Fix:** move the data to its owner; everyone else imports it or, in the browser, reads it from
  the API. Delete the copies.
- **Comeni:** the set of ended run phases was written about 13 times; Wiener's path prefixes in
  nginx, Vite and the routers.

## Switch on a kind (repeated switches)

- **Looks like:** `if kind == "ssh"`, `match source.kind`, a dict from kind names to behaviour, an
  `isinstance` ladder, in more than one place.
- **Find:** grep for comparisons with `.kind`, `.phase`, `.provider`, `KindName.`, and string
  literals of kind names.
- **Principle:** open to a new kind without editing callers (SOLID open/closed); polymorphism
  (GRASP).
- **Fix:** replace the conditional with polymorphism: one class per kind behind one interface,
  listed in one registry; callers ask the object. Recognising a kind from data is one `claims()`
  per class, with exactly one claimant.
- **Comeni:** 17 change kinds dispatched by four if-chains in `changes.py`; credentials chosen by
  `source.kind` inside each runner.

## Two ways to do one thing (alternative classes, dead path)

- **Looks like:** an old function, route or helper still reachable beside its replacement; two
  functions in different packages that answer the same question and can disagree.
- **Find:** for each recent replacement, grep the old name; for each question ("is this a file",
  "is this a Claude model"), grep every answer.
- **Principle:** one way to do it; different layers, different abstractions.
- **Fix:** substitute the algorithm, keep the better one, delete the other in the same change.
- **Comeni:** the drawn-draft path beside the engine's build; two rules for "is this a file".

## Shallow module, pass-through layer

- **Looks like:** a class or function whose interface is as complex as its body; a method that
  only forwards to another with the same signature; a wrapper that adds a name and nothing else.
- **Find:** small functions whose body is one call with the same arguments; classes with one
  method that delegates.
- **Principle:** deep modules: a simple interface over a lot of hidden work; each layer a
  different abstraction.
- **Fix:** inline the pass-through (inline function, remove middle man), or give the module the
  decision its callers are making.
- **Comeni:** callers pairing `emit` with `emit_config` and naming the files themselves, nine
  times: one `emitted(pipeline)` hides that.

## Raw data beside its owner (primitive obsession, data clumps)

- **Looks like:** a dict, JSON or string read by key where a typed object exists; the same few
  fields passed around together.
- **Find:** `.get("steps")`, `["pipeline"]`, `json.loads` outside a loader, regexes over files
  Comeni itself wrote.
- **Principle:** information hiding; the owner parses once.
- **Fix:** replace the primitive with an object; introduce a parameter object; read through the
  owner's typed accessor.
- **Comeni:** the agent reading the stored build as a dict; holes read by regex over
  `nextflow.config`.

## A job in the wrong place (feature envy, divergent change)

- **Looks like:** a function that mostly uses another object's data; a class that changes for two
  unrelated reasons; a route doing a service's checks; a pure package doing I/O; Mendel deciding
  about runs.
- **Find:** routes longer than a parse-call-answer; services reaching into another package's
  internals; imports that cross the boundaries in CLAUDE.md.
- **Principle:** one responsibility (SOLID); high cohesion, low coupling (GRASP).
- **Fix:** move the function to the data's owner; extract a class for the second reason to change.
- **Comeni:** the submit route checking admission itself while preview and launch check other
  subsets.

## Errors pushed onto callers

- **Looks like:** every caller checks the same special case; a value accepted at load that fails
  later; an exception that escapes as a crash.
- **Find:** the same guard clause at several call sites; validation at use, not at entry.
- **Principle:** define errors out of existence; validate at the boundary, once.
- **Fix:** parse into a type that cannot hold the bad value; refuse at load with a coded
  diagnostic (`diagnostics.yml`, `coded()`).
- **Comeni:** a rule condition `">= 70.0"` accepted by the validator and crashing the build.

## Tests that cannot fail

- **Looks like:** a test that fakes the thing it claims to test; a loop over a collection that may
  be empty; an assertion that holds for any input; a guard never seen failing.
- **Find:** mocks of the code under test; `for x in items: assert` without `assert items`; guards
  with no row in `tests/fixtures/guard-ledger.md`.
- **Principle:** a test proves something only if it can fail.
- **Fix:** test against the real other side (the real routes, the real parser); assert the
  collection is nonempty; break the code on purpose and watch the test fail.
- **Comeni:** `make demo-seed`'s test faked the API, so it passed while the command was broken.
