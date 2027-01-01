# Usability Part 5: no model, one clear state, and guides — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Without a model, no live AI control is offered; every "set up a model" door leads to
Settings with a guide highlighting where (board row 07); the guide mechanism serves later guides.

**Architecture:** A guide is data in one registry (`frontend/src/ui/guides.ts`): a target, a title,
a body. `?guide=<id>` on any page opens it; `<GuideLayer>` in the app shell finds the target by
`data-guide`, scrolls it into view, dims around it, rings it, and shows a callout with *Back* (to the
page that sent you, `?from=`) and *Close*. Every settings row is a target by its key. One function,
`guideAddress(id, from)`, is the only way to link to a guide.

**Tech Stack:** React 19, react-router, Vitest.

**Spec:** `docs/superpowers/specs/2027-01-01-usability-redesign-design.md`, Part 5.

## Global Constraints

- Plain wording. A guide adds an entry to the registry, never a new mechanism.
- Model calls are unchanged; this is only what the interface offers without a model.
- Browser check at 1440×900 against board row 07.

## Review Focus

1. A guide whose target is not on the page (an older Settings): the callout still shows, centred,
   with no ring. → Task 1 test.
2. `?guide=` with an unknown id: nothing happens. → Task 1 test.
3. With a model set, every AI control stays. → Task 3 test.

---

### Task 1: Guides

**Files:** Create `frontend/src/ui/guides.ts`, `frontend/src/ui/GuideLayer.tsx`, `frontend/src/ui/GuideLayer.test.tsx`;
Modify `frontend/src/app/Shell.tsx`, `frontend/src/preferences/SettingRow.tsx` (root gets `data-guide={setting.key}`).

**Interfaces:**
- `type Guide = { page: string; target: string; title: string; body: string }`;
  `GUIDES: Record<string, Guide>` with `"set-up-a-model": { page: "/settings", target: "models.connections", title: "Add a connection here", body: "An API key, a model server on this computer, or a subscription sign-in. Once one answers, AI help in Build and Data works." }`.
- `guideAddress(id: keyof typeof GUIDES, from?: string): string` → `/settings?guide=set-up-a-model&from=<encoded>#models`
  (the hash is the target's section: `target.split(".")[0]`).
- `GuideLayer()`: no props; reads the location.

- [x] **Step 1: Failing tests:** a route rendering `<GuideLayer />` and a `<div data-guide="models.connections">`;
  at `/settings?guide=set-up-a-model&from=%2Fa%2Fd1%2Fbuild`: a dialog `Guide` with the title and body,
  an element with `data-testid="guide-ring"`; *Back to where you were* navigates to `/a/d1/build`;
  *Close* removes `guide` from the address; an unknown id renders nothing; a missing target shows the
  dialog and no ring; `guideAddress("set-up-a-model", "/a/d1/build")` equals
  `/settings?guide=set-up-a-model&from=%2Fa%2Fd1%2Fbuild#models`.
- [x] **Step 2: Run; expect FAIL.** `cd frontend && npx vitest run src/ui/GuideLayer.test.tsx`
- [x] **Step 3: Implement.** Position from the target's `getBoundingClientRect`, kept on scroll and
  resize; the ring is fixed, `box-shadow: 0 0 0 3px var(--now), 0 0 0 9999px rgb(22 24 29 / .42)`,
  pulsing twice (`@keyframes` in `main.css`, off with `prefers-reduced-motion`); the callout below the
  ring, or centred without one.
- [x] **Step 4: Run; expect PASS.**
- [x] **Step 5: Commit** `feat(ui): guides, one registry and one layer`

### Task 2: Every "set up a model" door opens the guide

**Files:** Modify `frontend/src/home/Ask.tsx`, `home/NewAnalysis.tsx`, `home/Welcome.tsx`, `analysis/Assistant.tsx`;
Test: their tests and a guard `frontend/src/ui/guides.guard.test.ts`.

- [x] **Step 1: Failing tests:** each door's link `href` starts `/settings?guide=set-up-a-model`; the
  guard finds no `"/settings#models"` in `frontend/src` outside tests.
- [x] **Step 2: Run; expect FAIL.**
- [x] **Step 3: Implement** with `guideAddress("set-up-a-model", location.pathname)`.
- [x] **Step 4: Run; expect PASS.** Prove the guard by putting one `"/settings#models"` back (FAIL),
  removing it (PASS); record in `tests/fixtures/guard-ledger.md`.
- [x] **Step 5: Commit** `feat: every set-up-a-model door opens the guide`

### Task 3: Build without a model

**Files:** Modify `frontend/src/build/living/LivingSurface.tsx`, `analysis/build/SidePanel.tsx`,
`analysis/build/ToolForm.tsx`, `ui/Tabs.tsx` (a tab may carry a `hint`), `analysis/Assistant.tsx`;
Test `frontend/src/analysis/build/SidePanel.test.tsx`, `ToolForm.test.tsx`.

- [x] **Step 1: Failing tests:** with no model, Build opens on the Step tab; the Assistant tab shows
  a hint `AI help needs a model. Building, editing and running work without one.` on hover and focus,
  and clicking it goes to the guide address; no `Ask AI about <setting>` button; the canvas menu has
  no `Ask about this step`; the floating Assistant button links to the guide. With a model, all of
  them are as today.
- [x] **Step 2: Run; expect FAIL.**
- [x] **Step 3: Implement** reading `useAiConfigured()` once in `LivingSurface` and passing
  `needsModel` down; `Tabs` tabs gain optional `hint?: string` (a tooltip bubble under the tab, on
  hover and focus).
- [x] **Step 4: Run; expect PASS**; frontend suite and types.
- [x] **Step 5: Browser check** of Build (no model) and the guide on Settings at 1440×900 against row 07.
- [x] **Step 6: Commit** `feat(build): without a model, AI controls rest and lead to the guide`

## Done (2027-01-01)

Commits `18488c06..` on `feat/usability-redesign`. Frontend 907 tests green, types clean; two guards
recorded in the ledger; browser check of row 07 (Build's hint, the guide on Settings).
Rulings: controls rest only on the server's explicit "no model" (`useAiConfigured().none`), not while
unknown — a slow or failed answer never hides working controls. The resting tabs are their own
component (`RestingTabs`), so the side panel needs the router only when it links to the guide.
The guide callout says "Back to where you were" (the page is not named).
