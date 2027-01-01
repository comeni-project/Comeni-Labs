# Onboarding Part 1: the setup card — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** A setup card on Home and Welcome whose lines tick from real state, each with a Show me
guide drawn as the board's coach mark.

**Architecture:** The server owns the facts: `GET /onboarding` answers each fact from one registry
of fact classes, plus whether the card is shown and which tours are finished. The browser owns the
card's lines as data (`onboarding/steps.ts`), each naming the fact that completes it and the guide
its Show me opens; `GuideLayer` draws every guide as a coach mark. What a person chose (hide the
card, finished tours) is kept as installation settings.

**Tech Stack:** FastAPI + Pydantic (mendel-api), comeni-core settings catalogue, React 19 +
TanStack Query + Vitest (frontend).

**Spec:** `docs/superpowers/specs/2027-01-01-onboarding-design.md`

## Global Constraints

- Copy is the board's, word for word (spec § Research, *Plain copy*), with two changes the facts
  force: line 3 says *Done when this computer can start runs* (its fact is the worker), and the
  data folder's Show me opens Settings › This install (a fixed page; the Data page needs an
  analysis). No semicolon-joined clauses, no *X, not Y*, one idea per sentence.
- A step is done when its state is true, never when clicked.
- A fact that cannot be answered is `null`: shown as not done, never as an error.
- One registry per kind: facts in `services/onboarding.py`, lines in `onboarding/steps.ts`,
  guides in `ui/guides.ts`. Nobody switches on an id.
- The card state is per install (no accounts): installation settings, not localStorage.
- Regenerate clients with `make client`; name new operations in
  `packages/mendel-api/tests/infrastructure/test_openapi.py`; refresh the served surface with
  `SERVED_SURFACE_WRITE=1 uv run pytest tests/repo/test_served_surface.py`.
- Tests run on `mendel_fresh`/`wiener_fresh` only. Record new guards in
  `tests/fixtures/guard-ledger.md`.
- Tokens only (`tokens.css`): the coach mark's dark surface is `--ink` on light and a token pair on
  dark; no raw colours in components.

## Review Focus

1. **Wiener away or slow**: `/onboarding` must still answer within its timeout, with the worker fact
   `null`. Test: Task 2, `test_a_fact_that_cannot_be_answered_is_null`.
2. **A data folder that holds only folders** (files one level down) counts as holding files; a
   folder of hidden files does not. Test: Task 2, `test_files_one_level_down_count_and_hidden_do_not`.
3. **No release ever checked** (fresh offline install): the registry fact is `null`, not `false`.
   Test: Task 2, `test_registry_never_checked_is_null`.
4. **Every line done**: the card disappears without the person hiding it, and a hidden card stays
   hidden after a reload. Test: Task 4, `the card leaves once every line is done` and
   `a hidden card stays hidden`.
5. **A guide whose target is missing** on its page must fail a test, not ship a ring around
   nothing. Test: Task 5, guard `guide targets exist`.

---

### Task 1: Three installation settings

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/settings/catalogue.py` (SYSTEM section)
- Modify: `packages/mendel-api/src/mendel_api/services/reports.py` (`REPORTERS`)
- Test: `packages/comeni-core/tests/test_settings_catalogue.py`,
  `packages/mendel-api/tests/settings/test_settings_reports.py`

**Interfaces:**
- Produces: `catalogue.SETUP_CARD` (key `system.setup_card`), `catalogue.TOURS_FINISHED`
  (key `system.tours_finished`), `catalogue.DATA_FOLDERS` (key `system.data_folders`).

- [x] **Step 1: Write the failing tests**

```python
def test_the_setup_card_and_finished_tours_are_kept_for_the_install():
    card = c.CATALOGUE.find("system.setup_card")
    assert card.kind == "toggle" and card.default is True
    assert card.label == "Setup card on Home"
    tours = c.CATALOGUE.find("system.tours_finished")
    assert tours.kind == "text" and tours.default == "" and tours.group == c.DETAILS

def test_the_data_folders_are_reported_in_this_install():
    folders = c.CATALOGUE.find("system.data_folders")
    assert folders.kind == "readonly"
```

```python
def test_data_folders_are_reported_as_paths(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "data_roots", [tmp_path])
    assert reports.REPORTERS["system.data_folders"]() == str(tmp_path)
```

(Use the catalogue's existing lookup; if it has no `find`, use the one the catalogue tests already
use.)

- [x] **Step 2: Run them to see them fail**

Run: `uv run pytest packages/comeni-core/tests/test_settings_catalogue.py packages/mendel-api/tests/settings/test_settings_reports.py -q`
Expected: FAIL, no setting `system.setup_card`.

- [x] **Step 3: Declare the settings and the reporter**

In SYSTEM, copy from the spec:
- `SETUP_CARD = Setting.toggle(key="system.setup_card", label="Setup card on Home", description="Show the setup card on Home until everything in it is done.", consequence="Only the card changes. Nothing you set up is undone.", default=True)`
- `TOURS_FINISHED = Setting.text(key="system.tours_finished", label="Tours finished", description="The tours finished on this install.", default="", group=DETAILS)`
- `DATA_FOLDERS = _reported("system.data_folders", "Data folders", "The folders Comeni reads your data from. They are set when Comeni is installed.", group=None)`

Reporter: `"system.data_folders": lambda: ", ".join(str(p) for p in settings.data_roots)`.

- [x] **Step 4: Run the tests to see them pass**

Run: the Step 2 command, then `uv run pytest packages/mendel-api/tests/settings -q`.
Expected: PASS (the every-read-only-has-a-reporter test included).

- [x] **Step 5: Commit**

`git commit -m "feat(settings): setup card, finished tours and data folders for the install"`

---

### Task 2: `GET /onboarding`, the facts

**Files:**
- Create: `packages/mendel-api/src/mendel_api/services/onboarding.py`
- Create: `packages/mendel-api/src/mendel_api/routes/onboarding.py` (register it where `attention` is)
- Test: `packages/mendel-api/tests/test_onboarding.py`

**Interfaces:**
- Consumes: Task 1's `SETUP_CARD`, `TOURS_FINISHED`.
- Produces:

```python
class FactKey(StrEnum):
    DATA_FILES = "data_files"; MODEL = "model"; WORKER = "worker"
    REGISTRY_NEWEST = "registry_newest"; OWN_ANALYSIS = "own_analysis"

class Fact(ABC):
    key: FactKey
    @abstractmethod
    def check(self) -> bool | None: ...

FACTS: tuple[Fact, ...]          # one instance per class, in FactKey order

class Onboarding(BaseModel):
    facts: dict[FactKey, bool | None]
    card_shown: bool
    tours_finished: list[str]

def onboarding() -> Onboarding
```

Route: `GET /onboarding`, `operation_id="readOnboarding"`, summary *"What is set up on this
install, for the setup card"*.

- [x] **Step 1: Write the failing tests**

```python
def test_each_fact_answers_from_the_install(monkeypatch, tmp_path): ...
    # data folder with a file, a configured model, a worker here, newest registry in use,
    # one analysis -> every fact True
def test_files_one_level_down_count_and_hidden_do_not(tmp_path):
    (tmp_path / "run1").mkdir(); (tmp_path / "run1" / "a.fastq.gz").write_bytes(b"x")
    assert DataFiles(roots=[tmp_path]).check() is True
    other = tmp_path / "hidden"; other.mkdir(); (other / ".DS_Store").write_bytes(b"x")
    assert DataFiles(roots=[other]).check() is False
def test_a_fact_that_cannot_be_answered_is_null(monkeypatch):
    # Wiener unreachable -> Worker().check() is None; onboarding() still answers
def test_registry_never_checked_is_null(follow_nothing): assert RegistryNewest().check() is None
def test_the_card_and_tours_come_from_the_settings():
    # put system.setup_card False and system.tours_finished "how-comeni-works"
    # -> card_shown False, tours_finished == ["how-comeni-works"]
def test_every_fact_key_has_one_fact():
    assert [f.key for f in FACTS] == list(FactKey)
```

- [x] **Step 2: Run them to see them fail**

Run: `make test TEST_MENDEL_URL=…_fresh TEST_WIENER_URL=…_fresh` scoped to
`packages/mendel-api/tests/test_onboarding.py` (use the same pytest invocation `make test` uses).
Expected: FAIL, no module `services.onboarding`.

- [x] **Step 3: Implement the facts**

- `DataFiles(roots)`: any non-hidden file under a root, walking at most 2 levels and stopping at
  the first file found.
- `Model`: `model_access() is not None`.
- `Worker`: Wiener's `GET /api/wiener/workers` `present`, through one small client beside
  `WienerSources` with a 2-second timeout; `None` when `wiener_url` is empty, on any HTTP error, or
  when Wiener answers `null`.
- `RegistryNewest`: from `registry_releases.versions()`: `None` when it lists no releases, else
  whether the newest is `in_use`.
- `OwnAnalysis`: `drafts.list_drafts(limit=1)` total above 0 (Part 2 leaves the example out).
- `onboarding()`: each fact's `check()`, with any exception logged and answered `None`;
  `card_shown` from `SETUP_CARD`; `tours_finished` split from `TOURS_FINISHED` on commas, blanks
  dropped.

- [x] **Step 4: Run the tests to see them pass**

Expected: PASS.

- [x] **Step 5: Name the route, refresh the surface and clients**

Add `("/api/onboarding", "get"): "readOnboarding"` to `test_openapi.py`; run
`SERVED_SURFACE_WRITE=1 uv run pytest tests/repo/test_served_surface.py`; `make client`;
`uv run python tools/generate_architecture.py`.

- [x] **Step 6: Commit**

`git commit -m "feat(onboarding): GET /onboarding answers what is set up, fact by fact"`

---

### Task 3: `GuideLayer` draws a coach mark, and three new guides

**Files:**
- Modify: `frontend/src/ui/guides.ts`, `frontend/src/ui/GuideLayer.tsx`, `frontend/src/main.css`,
  `frontend/src/tokens.css`
- Modify (targets): `frontend/src/registry/Versions.tsx` (`data-guide="registry.versions"` on the
  *New pipelines use* card); `system.data_folders` and `running.runners` are settings rows, which
  already carry `data-guide`.
- Test: `frontend/src/ui/GuideLayer.test.tsx`

**Interfaces:**
- Produces: `GUIDES["data-folder"]` (page `/settings`, target `system.data_folders`),
  `GUIDES["where-runs-happen"]` (`/settings`, `running.runners`),
  `GUIDES["registry-version"]` (`/registry/versions`, `registry.versions`); `guideAddress(id, from)`
  unchanged. `Guide` unchanged.

Copy (board, final):
- data-folder: *Your data folder* / "Comeni reads your files from here. It doesn't copy them. The
  folder is set when Comeni is installed, with the --data option."
- where-runs-happen: *Where runs happen* / "Ready means Comeni can reach Docker, so steps can run on
  this computer. To run them somewhere else, add a place."
- registry-version: *The tools new pipelines use* / "Comeni checks for a newer version each time it
  starts and when you open the Registry. Pipelines you've already built keep the version they were
  built with."
- set-up-a-model (reworded): *Add a connection here* / "Add an API key, a model running on this
  computer, or a subscription sign-in. AI help in Build and Data works once one connects."

- [x] **Step 1: Write the failing tests**

```tsx
it("draws the coach mark with a pointer facing its target", ...)
  // render a page with [data-guide="x"] and ?guide=…; expect role=dialog named by the title,
  // data-side="up" on the pointer when there is room below, and the two buttons
  // "Back to where you were" and "Close"
it("opens the three new guides on their pages", ...)
  // guideAddress("registry-version") === "/registry/versions?guide=registry-version#registry"
```

- [x] **Step 2: Run them to see them fail**

Run: `cd frontend && npx vitest run src/ui/GuideLayer.test.tsx`
Expected: FAIL (no pointer, no guide `registry-version`).

- [x] **Step 3: Implement**

- Tokens: add `--coach: #16181D; --coach-ink: #FFFFFF; --coach-ink-2: #D2D5DB; --coach-accent: #3FC1C9`
  to light, and a dark pair (`--coach: #26282E`, accent `#5FD9D9`) so the mark stands off the dark
  page too.
- `GuideLayer`: the callout uses `--coach`; place it below the ring when it fits, else above, else
  beside, and draw a 14px square turned 45° on the facing side (`data-side` = up|down|left|right);
  buttons in the board's style (*Back to where you were* outlined, *Close* quiet).
- The hash is the target's first segment, so `registry.versions` opens `#registry`: on
  `/registry/versions` add `id="registry"` to the page's main section only if the page has no
  such id; scroll is by target otherwise.

- [x] **Step 4: Run the tests and look at it**

Run: `npx vitest run src/ui && npx tsc -b`. Then open each guide in the browser at 1440×900 and
compare with the board's Show me frames.
Expected: PASS; the marks match the board.

- [x] **Step 5: Commit**

`git commit -m "feat(guides): a coach mark with a pointer, and guides to the data folder, places and registry version"`

---

### Task 4: The setup card

**Files:**
- Create: `frontend/src/onboarding/steps.ts`, `frontend/src/onboarding/useOnboarding.ts`,
  `frontend/src/onboarding/SetupCard.tsx`
- Modify: `frontend/src/home/Home.tsx` (the `needs` area: card above `NeedsYou`),
  `frontend/src/home/Welcome.tsx` (under the start box)
- Test: `frontend/src/onboarding/SetupCard.test.tsx`

**Interfaces:**
- Consumes: `readOnboarding` (generated `Onboarding` type, `FactKey`), `GUIDES`, `guideAddress`,
  `useWrite` from `preferences/usePreferences.ts`.
- Produces:

```ts
export type Step = { id: string; title: string; optional?: boolean; body: string; done: string;
                     fact: FactKey; show: { guide: GuideId } | { to: string } };
export const STEPS: Step[];               // user lines, in order
export function useOnboarding(): { steps: (Step & { isDone: boolean })[]; shown: boolean;
                                  count: { done: number; all: number }; hide(): void };
export function SetupCard({ width }: { width?: number }): JSX.Element | null;
```

Lines (board copy; *Take the tour* arrives in Part 2):

| id | title | body | done | fact | show |
|---|---|---|---|---|---|
| data | Check your data folder | Comeni reads your samples and references from this folder. It doesn't copy them. | Done when the folder has at least one file. | data_files | guide data-folder |
| model | Connect an AI model (optional) | Use an API key, a model running on this computer, or a subscription. Without one, you can still build pipelines by hand. | Done when a connection answers. | model | guide set-up-a-model |
| running | Check where runs happen | Steps run in containers on this computer. You can add other places to run them. | Done when this computer can start runs. | worker | guide where-runs-happen |
| registry | Registry up to date | The tools Comeni builds pipelines from. Comeni checks for a newer version each time it starts. | Done when you're on the newest version. | registry_newest | guide registry-version |
| own | Start your own analysis | Describe what you want to find out, start from a folder, or open a pipeline file. | Done when you have an analysis of your own. | own_analysis | to: the New analysis window |

- [x] **Step 1: Write the failing tests**

```tsx
it("ticks a line only when its fact is true", ...)        // facts {data_files: true, model: null, …}
  // data shows a tick and "done"; model shows its number; header "1 of 5 done"
it("opens one line at a time, with Show me and Done when", ...)
  // click "Check your data folder": its body, a link "Show me" to guideAddress("data-folder", "/"),
  // and "Done when the folder has at least one file."
it("the card leaves once every line is done", ...)        // all facts true -> null render
it("a hidden card stays hidden", ...)
  // click Hide -> useWrite called with {key: "system.setup_card", value: false};
  // a refetch answering card_shown false renders nothing
it("says nothing until the facts arrive", ...)            // pending -> null, no flash of zeros
```

- [x] **Step 2: Run them to see them fail**

Run: `npx vitest run src/onboarding`
Expected: FAIL, no module.

- [x] **Step 3: Implement**

- `useOnboarding`: one query `["onboarding"]` on `/onboarding`, refetched on window focus (a
  person sets something up in another tab and comes back); `hide()` writes `system.setup_card`
  false and invalidates `["onboarding"]` as well as `settings`.
- `SetupCard`: the board's card: tinted header (`--now-soft`, border `--now-line`), a 34px ring
  drawn from `count`, *Set up Comeni*, *n of N done*, *Hide*; a line is a button with
  `aria-expanded`, a numbered circle or a tick, the title, *optional* where set; the open line
  shows the body, **Show me** (a `Link`; `show.guide` through `guideAddress(id, here)`) and the
  *Done when* text. Renders `null` while pending, when `!shown`, or when every line is done.
- Home: the card at the top of the `needs` area, above `NeedsYou` (on phones it is first, as
  `needs` is). Welcome: under the start box, 560px wide.

- [x] **Step 4: Run the tests and look at it**

Run: `npx vitest run src/onboarding src/home && npx tsc -b`; then Home and Welcome in the
browser at 1440×900 and 390×844 against the board's *Home: setup card* and *Welcome* frames.
Expected: PASS; layout matches, no overflow on the phone.

- [x] **Step 5: Commit**

`git commit -m "feat(onboarding): the setup card on Home and Welcome"`

---

### Task 5: Guards

**Files:**
- Create: `frontend/src/ui/guideTargets.guard.test.ts` (exclude it in `frontend/tsconfig.app.json`
  like the other guards)
- Modify: `tests/fixtures/guard-ledger.md`

- [x] **Step 1: Write the guard**

For every `GUIDES[id].target`, assert one of two things holds: some `.tsx` under `frontend/src`
(tests excluded) renders `data-guide="<target>"` literally, or the target is a settings key,
found as `key="<target>"` in `packages/comeni-core/src/comeni_core/settings/catalogue.py`
(every settings row renders `data-guide={setting.key}`). Also assert every `STEPS[i].fact` is a
member of the generated `FactKey`.

- [x] **Step 2: Prove it fails against the fault**

Temporarily point `registry-version` at `registry.nowhere`; run
`npx vitest run src/ui/guideTargets.guard.test.ts`; expect FAIL naming the target; restore.

- [x] **Step 3: Record it**

Add the guard and its red evidence to `tests/fixtures/guard-ledger.md`.

- [x] **Step 4: Commit**

`git commit -m "test(guides): every guide's target exists"`

---

### Task 6: Check and document

- [x] Run the `code-health` skill on the branch diff (a new kind registry: facts).
- [x] `make check TEST_MENDEL_URL=…/mendel_fresh TEST_WIENER_URL=…/wiener_fresh` and
  `cd frontend && npx vitest run && npx tsc -b`; all green.
- [x] CHANGELOG `[Unreleased]`: `mendel-api` (`GET /onboarding`), `comeni-core` (three
  settings), `frontend` (setup card, coach-mark guides).
- [x] Tick this plan's steps, add a *Done* section with rulings and deferrals, update
  `docs/notes/now.md`.

## Done (2027-01-01)

Commits `31abc71`..`HEAD` on `feat/onboarding`. `make check` after Task 5: 5,369 passed, one
failure (the architecture files lacked the new modules), fixed in the next commit; lint fixed
before it.

Rulings:
- `system.tours_finished` carries a consequence line: the catalogue requires one for every
  changeable setting.
- The coach mark keeps the accessible name *Guide* (existing tests and callers); the title is its
  first text.
- `system.data_folders` is reported as one row per folder: a long path squeezed the row's label.
- `?new=1` is built here, not in Part 2: the card's own line needs it.
- The changelog and `docs/notes/now.md` are written once, when all four parts are done.
