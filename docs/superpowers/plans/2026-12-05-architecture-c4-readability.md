# Architecture revision 3: readable C4 views — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make every C4 view readable: one visual language with a key, a sketch-inspired top view, a small containers overview, and organised level-3 views, without changing what the model says.

**Architecture:** Styling lives in `architecture/specification.c4` (custom part colours, shapes, relationship kind `queues`, tag `#planned`) and on hand-written elements. Generated elements get their part colour and type line from `part:` in each `architecture.yml` (`tools/archmodel/model.py`, `render.py`). The top view is hand-written in `architecture/glance.c4`. Level-3 views are re-arranged by `render.views()`, and `uses` arrows get labels from the import details (`uses.py`).

**Tech Stack:** LikeC4 1.61.1, Python 3.12, grimp, pydantic.

**Spec:** `docs/superpowers/specs/2026-12-05-architecture-c4-readability-design.md`

## Global Constraints

- The model's facts do not change. Every existing check stays green: freshness, via, purity, Compose coverage, `likec4 validate --max-warnings 0`, `likec4 format --check`.
- Icons only from `npx likec4 list-icons`. There is no `tech:fastapi`, Nextflow or Ollama icon, so `tech:python` and `tech:docker` stand in.
- Part colours: `mendel` #5b5fc7, `forge` #c27c0e, `wiener` #17905a, `shared` #52606d. Outside systems stay grey.
- Unbuilt parts are tagged `#planned`, drawn faded and dashed, and carry no `via`.
- Each step that changes a view is checked by screenshot at 1600×1000, using `make architecture-site` and headless Chrome on a free port.

## Review Focus

1. A component whose part differs from its package's (the forge inside mendel-api) must take the component's colour.
2. Labels on `uses` arrows from `import pkg` (whole-module imports): the label must still say something ("module x"), not be empty.
3. Level-3 views where the container runs only hidden plumbing (the app): the new arrangement must keep its `runs` arrow.
4. `#planned` arrows must be skipped by the via check, and only those.
5. Frontend imports (TypeScript) need labels too.

---

### Task 1 (prototype): the visual language

- [x] `specification.c4`: colours `mendel forge wiener shared`; `container` and `system` `size large`; relationship `queues` (amber, dotted); tag `#planned`; a notation for each.
- [x] `PackageFile.part` (required: `mendel|forge|wiener|shared`) and `Component.part` (optional override). Tests: missing part refused; override wins. Fill in every `architecture.yml`.
- [x] Generator: libraries, applications and components get `style { color <part> }`; a component's technology is "Component · Python" (frontend "Component · TypeScript, React"). Update the generated tests.
- [x] `containers.c4` and `context.c4`: part colours on containers and stores; shapes (web `browser` with `tech:react`, the queue `queue` with `tech:redis`, the folders `storage`, the databases `tech:postgresql`); technology lines "Container · …" and "Store · …"; arrows into the queue become `-[queues]->`.
- [x] Commit.

### Task 2 (prototype): "Comeni at a glance"

- [x] `architecture/glance.c4`. Planned elements: AI memory, a Wiener AI, and Kubernetes or AWS Batch, each tagged `#planned`. Hand-written relationships of kind `glance` between existing components, each with `via`; planned ones get `#planned` and no via. View `index`: groups Mendel, Forge, Wiener; about 15 capabilities `with { title, description }`; generated `uses` and `runs` arrows excluded; a "What you get" element.
- [x] Via check: cover kind `glance`; skip `#planned`. Ledger evidence.
- [x] Commit.

### Task 3 (prototype): the containers overview

- [x] `views.c4`: `containers` keeps the people, the app, the Mendel and Wiener containers that run as services, the databases and the queue, with outside systems as one group. No more than 16 elements; checked by a test on the exported model in the architecture tests.
- [x] Commit.

### Task 4 (prototype): organised level 3

- [x] `uses.py`: `uses()` returns `(user, used, label)`, where the label is up to three imported names, then "…", or "module x" for `import x`. Frontend names come from `import { a, b }`. The generator writes the labels; the tests are updated.
- [x] `render.views()`: the container is `rank source`; the own group comes first; other packages go into a `Libraries` group; comeni-core is `rank sink`; `autoLayout TopBottom` with spacing.
- [x] Screenshots before and after of the four prototype views. **Stop for the operator's review.**

### Task 5: the rest (after review)

- [x] Part views (`containers_mendel`, `containers_wiener`) with ranks; library views; "The packages"; deployment groups.
- [x] Re-score every view; update `docs/explanation/architecture-diagrams.md` and the changelog; guard ledger; `make check`; push.

## Deviations (recorded 2026-12-05)

- **Glance boxes are their own layer** (`glance.c4`, kind `capability`, `stands_for` metadata), not
  existing elements shown with `include … with { title }`: LikeC4 draws an element under its model
  parent, so view groups could not hold them. The backing check reads `stands_for` instead.
- **Level 3 has no container box** (operator, 2026-12-05: "the thing that most fits C4, and is more
  readable"). The container is the dashed boundary; a nested *What it starts* group replaces the
  `runs` arrows, which looped over the view. Pinning that group to the top row made the Mendel API
  one long strip, so it is not pinned.
- **Library views** put users above (`rank source`) and dependencies below (`rank sink`), and leave
  out arrows between those neighbours.
- **The Mendel part view** is laid out left to right. Grouping its stores and outside systems
  pulled the app into the outside group, so that was dropped.
- **Deployment zones** are a deployment node kind (`zone`), not view groups. The docs site's box is
  *The docs site*, not *development only*: production runs it behind the `wiki` profile.
- **Shipped as is, by the operator's choice:** views that still need work are listed in a
  follow-up issue rather than reworked here. The story views and the forging protocol were left
  alone; `world` was restyled and gained nf-core and the other agents.
- **#627 (after the push):** the stories are linked in sequence mode (`?dynamic=sequence`; the
  viewer ignores a view's `variant`); the Wiener part view puts its stores in a column on the right;
  telemetry instances are titled by their service; the flow `stage` swatch is neutral. Arrows across
  a level-3 or library view's boundary are dropped (operator's choice; spec non-goal amended), which
  also settles the dense comeni-core view. Layout trials for the Mendel part view (stores pinned,
  top to bottom, grouped) were no better than its column, which stays.
