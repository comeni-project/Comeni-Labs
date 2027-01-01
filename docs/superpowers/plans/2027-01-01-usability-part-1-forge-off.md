# Usability Part 1: the forge off means no forge in the interface — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** With `COMENI_FORGE` off, no screen offers a forge action; with it on, every action stays.

**Architecture:** The switch has one owner, `frontend/src/forge/useForgeOn.ts`. It gains a
`<ForgeOnly>` wrapper; every forge door renders inside it and no other module reads `/health/forge`.
The server already refuses forge writes when off (`forge_on`, `MF0537`); this part is browser-only,
plus the catalogue row's source and a selection keyed by source and path.

**Tech Stack:** React 19, react-router, TanStack Query, Vitest + Testing Library.

**Spec:** `docs/superpowers/specs/2027-01-01-usability-redesign-design.md`, Part 1.

## Global Constraints

- Nothing invented on screen; plain wording; step and run, never task or job.
- One owner for each fact: only `useForgeOn.ts` reads `/health/forge`.
- Check each changed page in a browser at 1440×900 against board row 08 before the part is done.
- Frontend checks: `cd frontend && npx vitest run && npx tsc -b`.

## Review Focus

1. The switch still loading (no answer yet): doors stay hidden, never flash on then off. → Task 1 test.
2. `/health/forge` failing (server down): treated as off, doors hidden. → Task 1 test.
3. A deep link to `/forge/<id>` with the forge off: lands on the Registry, not a blank page. → Task 4 test.
4. Two catalogue rows with the same path from different sources: selecting one highlights only it and
   shows its own card. → Task 2 test.
5. With the forge on, every door still works (no regression for maintainers). → each task's "on" test.

---

### Task 1: `ForgeOnly`, the one reader of the switch

**Files:**
- Modify: `frontend/src/forge/useForgeOn.ts`
- Modify: `frontend/src/app/rail/Rail.tsx:9,27,61` (use `ForgeOnly` for the Forge place)
- Create: `frontend/src/forge/useForgeOn.test.tsx`
- Create: `frontend/src/forge/forgeSwitch.guard.test.ts`
- Modify: `tests/fixtures/guard-ledger.md`

**Interfaces:**
- Produces: `export function ForgeOnly({ children }: { children: ReactNode }): ReactNode` — renders
  `children` only when `useForgeOn().data?.on === true`; `null` while loading, on error, or off.
  `useForgeOn()` stays exported for `forge/Dashboard.tsx` and `forge/ProposalPage.tsx`.

- [x] **Step 1: Write the failing tests** in `useForgeOn.test.tsx`: render `<ForgeOnly><a>door</a></ForgeOnly>`
  inside `QueryClientProvider(makeClient())` with `fetch` stubbed:
  - `it("shows the door when the forge is on")`: `/health/forge` → `{ on: true }`; `await screen.findByText("door")`.
  - `it("hides the door when the forge is off")`: `{ on: false }`; after `await waitFor(() => expect(fetch).toHaveBeenCalled())`, `expect(screen.queryByText("door")).toBeNull()`.
  - `it("hides the door while the switch is unknown")`: fetch returns a never-resolving promise; `queryByText("door")` is null.
  - `it("hides the door when the switch cannot be read")`: fetch resolves `{ ok: false, status: 500 }`; door stays null after the call.
- [x] **Step 2: Write the guard** `forgeSwitch.guard.test.ts`: read every `.ts`/`.tsx` under `frontend/src`
  (skip `node_modules`, `api/schema.d.ts`, `*.test.*`) with `fs`; assert the only file containing the
  string `"/health/forge"` is `forge/useForgeOn.ts`. Follow the pattern of `format.guard.test.ts`.
- [x] **Step 3: Run both; expect FAIL** (`ForgeOnly` not exported).
  Run: `cd frontend && npx vitest run src/forge/useForgeOn.test.tsx src/forge/forgeSwitch.guard.test.ts`
- [x] **Step 4: Implement `ForgeOnly`** in `useForgeOn.ts`; switch `Rail.tsx` to
  `<ForgeOnly><Place to="/forge" .../></ForgeOnly>` and drop its own `useForgeOn` read.
- [x] **Step 5: Run; expect PASS**, then `npx vitest run src/app/rail` stays green.
- [x] **Step 6: Prove the guard** by adding `get("/health/forge")` to a scratch line in `registry/Selected.tsx`,
  running the guard (FAIL), removing it (PASS). Record it in `tests/fixtures/guard-ledger.md`
  (guard name, the fault injected, the failing output line).
- [x] **Step 7: Commit** `feat(forge): one owner for the forge switch, ForgeOnly`

### Task 2: Registry tools: no forge doors when off; rows told apart by source

**Files:**
- Modify: `frontend/src/registry/Selected.tsx:57-67`
- Modify: `frontend/src/registry/Tool.tsx:93-99`
- Modify: `frontend/src/registry/ModuleTable.tsx:24-37`
- Modify: `frontend/src/registry/Catalogue.tsx:30,65-66`
- Modify: `frontend/src/registry/Tool.test.tsx`, `frontend/src/registry/Catalogue.test.tsx`

**Interfaces:**
- Consumes: `ForgeOnly` (Task 1).
- Produces: `rowKey(row: { source: string; path: string }): string` returning `` `${source}/${path}` ``,
  exported from `registry/useCatalogue.ts`; `ModuleTable` props `selected` and `onSelect` carry that key.
  The URL filter `module` holds the key; a bare path (old links) still matches the first row with that path.

- [x] **Step 1: Update the test stubs** so existing tests answer `/health/forge` with `{ on: true }`
  (Tool.test `at()`, Catalogue.test `at()`); they must still pass unchanged otherwise.
- [x] **Step 2: Write the failing tests.**
  - Tool.test `it("with the forge off, the tool page offers no re-forge")`: forge `{ on: false }`;
    after the heading loads, `queryByRole("heading", { name: "Change it" })` and
    `queryByRole("button", { name: "Draft again" })` are null; the "From nf-core" region still shows
    `2.7.11c` and `2.7.11b`.
  - Catalogue.test `it("with the forge off, a tool not in the registry offers nothing")`: a
    `not_imported` row; the selected card has no `Forge this` button and still shows
    `Not in your registry`.
  - Catalogue.test `it("with the forge off, an update upstream is stated, not offered")`: an
    `update_available` row with `tool_version: "2.7.11c"`; no `Update to 2.7.11c` button; the text
    `Newer upstream: 2.7.11c` is shown.
  - Catalogue.test `it("two rows with one path are told apart by source")`: rows
    `{source: "nf-core", path: "fastqc"}` and `{source: "pegi3s", path: "fastqc"}`; both rows show
    their source text; clicking the pegi3s row gives exactly one `aria-selected="true"` row, and the
    card shows pegi3s's description.
- [x] **Step 3: Run; expect the four to FAIL.**
  Run: `cd frontend && npx vitest run src/registry/Tool.test.tsx src/registry/Catalogue.test.tsx`
- [x] **Step 4: Implement.**
  - `Selected.tsx`: wrap `Update to …`, `Forge this` and `Open forging` in `ForgeOnly`; outside it,
    an `update_available` row shows `Newer upstream: {tool_version}` (text, `text-[12.5px] text-ink-2`);
    `not_imported` and in-review rows show no action. `Use in a build` and the "ships a container
    image" sentence stay.
  - `Tool.tsx`: wrap the whole *Change it* box in `ForgeOnly`.
  - `ModuleTable.tsx`: after the version, `<span className="font-data text-[11px] text-ink-3">{row.source}</span>`;
    compare `rowKey(row) === selected`; call `onSelect(rowKey(row))`.
  - `Catalogue.tsx`: find the selected row by key, falling back to path.
- [x] **Step 5: Run; expect PASS**, and the whole `src/registry` folder green.
- [x] **Step 6: Commit** `feat(registry): no forge actions with the forge off; rows named by source`

### Task 3: Data, Measurers and Releases: forge doors inside `ForgeOnly`

**Files:**
- Modify: `frontend/src/analysis/data/Start.tsx:186`
- Modify: `frontend/src/registry/Measurers.tsx:144-148`
- Modify: `frontend/src/registry/Releases.tsx:61,94-107`
- Modify: `frontend/src/registry/RegistryTabs.tsx:35-48`
- Test: `frontend/src/analysis/data/Start.test.tsx`, `frontend/src/registry/Measurers.test.tsx`,
  `frontend/src/registry/Releases.test.tsx`, `frontend/src/app/rail/Rail.test.tsx`

**Interfaces:**
- Consumes: `ForgeOnly` (Task 1).

- [x] **Step 1: Point existing stubs' `/health/forge` at `{ on: true }`** in the four test files.
- [x] **Step 2: Write the failing tests** (forge `{ on: false }` in each):
  - Start.test `it("with the forge off, no link to add a reader")`: `queryByText(/Add a reader in the Forge/)` is null.
  - Measurers.test `it("with the forge off, no Add a measurement")`: `queryByRole("link", { name: "Add a measurement" })` is null.
  - Releases.test `it("with the forge off, no cutting and no learned rules")`: no heading `Cut a release`, no link `Review learned rules`.
  - Rail.test `it("with the forge off, Registry has no Releases page")`: on `/registry`, the
    `Registry pages` list has Tools, Vocabulary, Measurers and no `Releases` link; with the forge on
    it has `Releases`.
- [x] **Step 3: Run; expect FAIL.**
  Run: `cd frontend && npx vitest run src/analysis/data/Start.test.tsx src/registry/Measurers.test.tsx src/registry/Releases.test.tsx src/app/rail/Rail.test.tsx`
- [x] **Step 4: Implement:** wrap each door in `ForgeOnly`. In `RegistryTabs`, read `useForgeOn()`
  is not allowed (one reader); instead render the Releases `<li>` inside `ForgeOnly`, and fetch
  `/forge/releases` only from inside that branch (move the count into a small `ReleasesTab` component
  rendered within `ForgeOnly`).
- [x] **Step 5: Run; expect PASS.**
- [x] **Step 6: Commit** `feat: data, measurers and releases hide forge doors with the forge off`

### Task 4: `/forge` routes lead to the Registry when off

**Files:**
- Modify: `frontend/src/forge/Dashboard.tsx:34-36`, `frontend/src/forge/ProposalPage.tsx`
- Test: `frontend/src/forge/Forge.test.tsx`

**Interfaces:**
- Consumes: `useForgeOn()`.

- [x] **Step 1: Write the failing tests** in Forge.test (existing `at(path, forgeOn)`):
  - `it("the forge page with the forge off goes to the Registry")`: `at("/forge", false)`;
    `await screen.findByRole("heading", { level: 1, name: "Registry" })` (or the Tools list's
    accessible name as the Registry page renders it); no text `make dev`.
  - `it("a proposal link with the forge off goes to the Registry")`: `at("/forge/p1", false)`; same assertion.
  - Delete or rewrite the existing test that expects the `ForgeOff` message.
- [x] **Step 2: Run; expect FAIL.** Run: `cd frontend && npx vitest run src/forge/Forge.test.tsx`
- [x] **Step 3: Implement:** when `on.data && !on.data.on`, return `<Navigate to="/registry" replace />`
  in both pages; delete `ForgeOff` and its copy (a replacement deletes what it replaces).
- [x] **Step 4: Run; expect PASS**; then the full frontend suite and types:
  `cd frontend && npx vitest run && npx tsc -b` → all pass.
- [x] **Step 5: Browser check.** With the dev stack already running (do not run `make dev`), open
  `/registry`, a tool page, `/registry/measurers`, Data on an analysis, and `/forge` at 1440×900 with
  the forge off; screenshot each and compare with board row 08. Note any difference in the commit.
- [x] **Step 6: Commit** `feat(forge): the forge's pages lead to the Registry when it is off`

## Done (2027-01-01)

Commits `1536df32..3523f0ae`. Frontend suite 134 files, 860 tests green; types clean; browser check
with the forge off matched board row 08.

Deviations: *Unreleased* is wrapped with *Cut* (the maintainer's release queue). The review found the
tool page's empty Tests sentence pointing at the Forge; fixed in `3523f0ae`. Deferred: with the forge
on, an upstream update shows both the button and "Newer upstream"; `/registry/releases` stays
reachable by URL until Part 6 replaces it; `Start.test` prints connection noise from an unmocked fetch
(older than this part).
