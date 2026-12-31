# Brand, Settings and the start page: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this
> plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Land the agreed logo, the Graphite/Paper palettes, the new start page and the Settings
redesign, so the operator can use the app and adjust it as they go.

**Architecture:** The palettes are new values for the existing tokens; the logo is one React
module whose numbers also produce the favicon; the start page is rebuilt from WelcomeC; Settings
moves section placement, wording and control kinds into the `comeni-core` catalogue so the page
draws what it is served through one control registry.

**Tech Stack:** React + Tailwind (frontend), Pydantic settings catalogue (`comeni-core`), FastAPI
menu endpoints (`mendel-api`, `wiener-api`), Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-12-31-brand-and-settings-design.md`

## Global Constraints

- One owner per piece of knowledge: colours in `tokens.css`; setting text, kinds and placement in
  the catalogue; the frontend switches on no setting key or section key.
- Plain wording: concrete consequences, no AI-style phrasing (operator, 2026-12-30).
- Motion stops under `prefers-reduced-motion`.
- The side menu and the analysis cards keep their structure (operator, 2026-12-30).
- Text contrast 4.5:1 in both palettes.
- Lands as one PR at the end; parts are commits on `feat/settings-redesign`.

## Review Focus

1. Text that wore `--now` or `--action` colours now sits on new grounds: every `-ink` shade must
   still reach 4.5:1 on Graphite and on Paper.
2. Places that relied on `--now` as "link blue" (links, inputs, selection) must stay legible when
   the accent is reserved for the main action.
3. The start page under reduced motion: no typing placeholder, no moving dots, a static example.
4. A setting the catalogue adds later still renders (unknown control kind falls back to its
   generic control, never to nothing).
5. Narrow widths: the start page's background pipeline must never sit under the question box.

## Order, and why it differs from #693's list

Brand first (every screen depends on it), then the start page (frontend only, so the operator can
see it against their running install), then Settings, whose tasks change the API.

---

### Task 1: Graphite and Paper in the tokens (#704)

**Files:** Modify `frontend/src/tokens.css`, `docs/explanation/visual-identity.md`; test
`frontend/src/tokens.test.ts`.

- [x] Add a guard test to `tokens.test.ts`: the light block sets `--paper: #F5F2EA`, `--action:
  #0B7F86`; both dark blocks set `--paper: #111111`, `--action: #5FD9D9`, `--on-action: #111111`;
  and the two dark blocks are identical (they are written twice today and can drift). Watch it
  fail.
- [x] Set the neutrals and accent per the spec; retune `--now` (light: teal family; dark: neutral
  selection greys with `--now-ink` light ink), `--regions` off cyan so files' colour does not read
  as the action, the grid and shadow values; keep done/measured/needs-you/ai hues.
- [x] Check every `-ink` against its grounds (already guarded: "keeps every text colour readable").
- [x] Rewrite the colour table and "Light first, dark kept" in `visual-identity.md` (also corrected the faces: Inter and JetBrains Mono, not Lexend and Geist Mono).
- [x] `npx vitest run` (760 passed) and `npx tsc -b`; looked at Home in both palettes; commit.

### Task 2: The logo

**Files:** Create `frontend/src/app/brand/Logo.tsx` (+ test); modify `frontend/public/favicon.svg`,
`frontend/index.html` (title `Comeni Labs`).

- [x] Test: `<Wordmark />` renders an `svg` with `aria-label="comeni"`; `<Wordmark suffix="labs" />`
  labels `comeni/labs`; `<Lens size={16} />` has no glint path, `size={32}` has one.
- [x] Implement from the Round-five geometry (x-height 100, stroke 20; c and e cut from the lens
  circle; i at x 600; glint arc `M141 41 A20 20 0 0 1 151 31`), colours from tokens
  (`--action` for `co`, `--ink` for `meni`).
- [x] Favicon: the lens in `#5FD9D9` on `#111111`, no glint (16 px). Commit.
  Deviation: the glint's colour became a token, `--glint` (white on Graphite, pale teal on Paper), since no colour may live outside `tokens.css`.

### Task 3: The start page (#702, revised)

**Files:** Modify `frontend/src/home/Welcome.tsx`, `Ask.tsx`, `main.css` (`.welcome-*`); tests in
`Home.test.tsx`.

- [x] Tests: the top bar has the `comeni/labs` logo, Settings link, theme switch and Help; the
  question box's start button is disabled and labelled while empty; "See examples" is collapsed by
  default and "Use this question" fills the box; the background is `aria-hidden`.
- [x] Rebuild Welcome as WelcomeC; the lens button; the typed placeholder (static under reduced
  motion); the background pipeline that follows the current example and lights up while typing.
- [x] Home with analyses: the bar's words and the glow on New analysis.
- [x] Look at it in a browser at 1440 px and 390 px, dark and light, against the boards. Commit.
  Rulings: the moving dots are a sixth movement, `travel`, added to the closed list and the
  identity page with the operator's approval (Backgrounds board), never drawn under reduced motion.
  The glow on New analysis is the bar's focus ring, not a new animation. New analysis no longer
  creates an empty analysis; it brings the person to the bar (#702). The backdrop's tools are
  illustrative (registry names where the registry has them).

### Tasks 4–11: Settings (#694–#701), refined before each starts

Each task opens by reading its issue, the V3 board region and the code it touches, then writes its
steps here (test names, files, signatures) before any code, and ticks them as they land.

- [x] Task 4 (#694): catalogue `description` and `consequence` per setting; plain wording; served.
  **Files:** `packages/comeni-core/src/comeni_core/settings/declare.py` (`Setting`), `catalogue.py`,
  tests `packages/comeni-core/tests/test_settings_catalogue.py` and its golden
  `golden/settings-menu.json`, the other comeni-core settings tests, `mendel-api` settings route
  tests, `tests/guards/test_settings_secrets.py`; `make client`; frontend `SettingRow.tsx`,
  `Help.tsx`, `Runners.tsx`, `ConnectionSetup.tsx` and their tests.
  **Interfaces:** `Setting.help` is replaced by `Setting.description: str` (one plain line, 20–200
  characters, no line breaks) and `Setting.consequence: str | None` (what changing it does, the
  hover card's *If you change it*). Served as `description` and `consequence`.
  - [x] Test `test_every_changeable_setting_says_what_changing_it_does`: every top-level setting
    that is not read-only declares a consequence; `test_descriptions_are_one_plain_line`: every
    description, fields included, is 20–200 characters with no newline. Watch both fail.
  - [x] Rename the field (a replacement deletes what it replaces); rewrite every label,
    description and consequence in plain words, from board V3 where it has them.
  - [x] Regenerate the golden menu; read its diff as the wording review.
  - [x] `make client`; the page shows `description` under the label and passes `consequence` to
    `Help` (the hover card itself is Task 7).
  - [x] comeni-core (747) and the settings route tests; `npx vitest run` (767), `npx tsc -b`; commit.
    The secrets guard needs the test database: it runs with the batch's full `make check`.
- [x] Task 5 (#695): a declared control kind per setting; one frontend registry; status only when
  changed or locked.
  **Files:** `comeni_core/settings/declare.py` (`Control`, `Setting.control`), `catalogue.py`,
  catalogue tests + golden; `make client`; frontend `preferences/controls.tsx` (new: the
  registry), `SettingRow.tsx` (its `switch` on kind and key checks go), new small controls in
  `preferences/controls/`; tests.
  **Interfaces:** `Control` closed set: `segmented`, `cards`, `previews`, `sentence`, `timeline`,
  `toggle`, `text`, `number`, `secret`, `model`, `report`, `collection`, `connections`,
  `runners`, `sources`. `Setting.control` is declared or derived from the kind (choice →
  segmented, collection → collection, readonly → report, else the kind's name); a control that
  does not suit its kind is refused. Frontend: `CONTROLS: Record<Control, { draw, inline }>`;
  an unknown control draws as `report`. Status: nothing for a default value; *Changed · Reset*
  when the value differs from the default (Reset writes the default); a lock when fixed at setup.
  - [x] Tests (comeni-core): every setting serves a control; pacing is `cards`, theme `previews`,
    lost-after `sentence`, each retention limit `timeline`, the three collections their own;
    `Setting.choice(..., control="runners")` is refused. Watch them fail.
  - [x] Declare and derive `control`; regenerate the golden; `make client`.
  - [x] Tests (frontend): the row draws from the registry (no `switch` on kind, no setting key in
    `SettingRow.tsx`, guarded by a source test); an unknown control falls back to text; a changed
    value shows *Changed* and *Reset*, and Reset writes the default; a default value shows no badge.
  - [x] The registry and the cards, previews and sentence controls (timeline draws as segmented
    until Task 10).
  - [x] Tests; commit. Additions: `ChoiceOption.description` (a line under each card); the
    theme previews read two theme-independent tokens; the guard is in `controls.guard.test.ts`.
- [x] Task 6 (#696): sections own title, intro, icon and order in the catalogue (the frontend's
  `BOARD`/`placesOf` goes); summary tiles; search; Saved notice; motion.
  **Files:** `comeni_core/settings/sections.py` (`Page`, `Section.page`, `Catalogue.pages`),
  `installation.py` (`Menu.pages`, `MenuSection.page`), `catalogue.py`; golden; `make client`;
  frontend `SettingsPage.tsx` (`BOARD` and its key tests go), `controls.tsx` (`summary` per
  control), `app/rail/icons.tsx` (`spark`, `info`), `main.css`; tests.
  **Interfaces:** `Page(key, title, lede, icon, tone, order, tile: str | None, tile_label: str)`;
  `tone` is a meaning family from the tokens (`ai`, `done`, `measured`, `now`, `regions`, `ink`);
  `tile` names the setting whose value the page's summary tile shows. Pages, in V3's order:
  models, running, data, building, appearance, registry, install. `Menu.pages` lists them (both
  servers serve the same list); each `MenuSection` carries `page`. Frontend: `placesOf(pages,
  sections)` groups by page, in page order; a section naming an unknown page keeps its own title
  after them. `CONTROLS[c].summary?(entry) => string` words a tile.
  - [x] Tests (comeni-core): every section names a declared page; pages are in V3's order; each
    tile names a setting in that page. Watch them fail. Declare; golden; client.
  - [x] Tests (frontend): sections appear under their page in page order with its icon in the side
    menu; three tiles (AI model, where pipelines run, temporary files) link to their pages; search
    narrows rows and says when nothing matches; a saved change shows *Saved*.
  - [x] Implement; look at it at 1440 and 390; commit.
- [x] Task 7 (#697): (?) hover cards. `Help` opens on hover, focus and tap, is a tooltip the
  button is described by, closes on Escape, leave or blur; it shows the description, *If you
  change it* and *Default:*, worded by the control's `summary` (`Help.test.tsx`).
- [x] Task 8 (#698): Models.
  **Files:** comeni-core `installation.py` (`Shown.note`, `Installation.notes`), `declare.py`
  (`Setting.group`), `catalogue.py` (the purposes in a group; `privacy.where` and its section
  go); mendel-api `services/models.py` (`where_purposes` becomes `goes_for(inst, setting)`),
  `services/installation.py` (notes for each task); tests incl. `test_models_per_purpose.py`;
  client; frontend `SettingRow.tsx` (note), `SettingsPage.tsx` (a group as a disclosure),
  `ModelConnections.tsx` (each connection's models, Default / Make default; local servers found
  running but not added).
  **Interfaces:** `Shown.note: str | None` (a short line under a control, served for any setting
  that registers one); `Setting.group: str | None` (consecutive rows sharing it open under one
  disclosure titled by it). Deviations: no model sizes (an OpenAI-style `/models` list has none);
  "found but not running" is not detectable from the container, so only running servers not yet
  added are offered.
  - [x] Tests: a task's shown state notes where its text goes (the five setups of
    `test_models_per_purpose` move to notes); the catalogue has no `privacy.where`; the purposes
    share the group "Pick a model per task". Frontend: a note shows under its row; a group opens
    on request and says how many in it are changed; a connection lists its models and Make
    default writes `models.default`; a running local server not yet added is offered.
  - [x] Implement; look at it; commit. Also: setup takes a `preset` (provider and address) so
    Add on a found server starts a new connection rather than editing one.
- [x] Task 9 (#699): Running. The kinds of place a run can go are cards from Wiener's runner
  registry, each with Set up, which opens the form on that kind (`Runners.test.tsx`); This computer;
  the runner kinds' lines and the reported rows reworded plainly (no setup variable names); the
  recorded kinds re-recorded from the route.
- [x] Task 10 (#700): Data storage timeline. Every limit lies on one axis in time order
  (`retention.AXIS`: End of run … Forever), each point named short and said as a sentence; *End of
  run* is unavailable, with why, for what is not a run's. The timeline control draws a bar to the
  point picked; the axis is named once per group. Also: the segmented control's styles were scoped
  to it (they had styled every radio group: cards, previews), and the model tile drops the prefix.
- [x] Task 11 (#701): Building, Appearance, Registry, This install.
  **Interfaces:** `Shown.offers: list[Offer(label, value)]` (values the server suggests writing,
  e.g. *Stop updating* → the release in use), registered like notes (`Installation.offers`);
  control `release` (text) draws the server's note as a sentence with the offers as buttons;
  `Section.requires: str | None` names an environment switch (`COMENI_FORGE`) without which the
  menu leaves the section out. The registry's folder, layers and GitHub token, and This install's
  versions and health rows, open under *Technical details*. Status pills deferred (they need the
  server to say which reports are health checks); the operator judges the folded version first.
  - [x] Tests: offers are served under their setting only; `registry.release` is a `release`
    control with a note and the right offer for latest and for a pinned version; the release-in-use
    row is gone (it is the note); the forge and developer sections are absent without
    `COMENI_FORGE=on` and present with it; technical rows share the group. Frontend: the release
    control says the note and writes an offer.
  - [x] Implement; look at it; commit. The Running page's reported rows fold under Technical
    details too (board V3 does not show them).

### Task 12: Check against the boards (#703)

- [x] Screenshots at 1440 px and narrow, both palettes, against V3, SettingsLight, WelcomeC,
  WelcomeLight; fix differences; the operator reviews the wording. Fixed here: Running's reported
  rows split into two folds (now together, guarded); the timeline's axis names crowd a phone (hidden
  under 560 px). Left for the operator: the wording review, status pills on This install.
