# Architecture as code, revision 3: readable C4 views

**Status:** approved 2026-12-05 (unbuilt parts drawn as planned). Follows the C4 audit of 2026-12-05 (published privately
to the operator: screenshots of every view against c4model.com's review checklist). Builds on
[the C4 levels](2026-12-03-architecture-c4-levels-design.md) (PR #626). The flowcharts are out of
scope: the operator will build them.

## Intent

The model is right; the pictures are not readable. The audit found:
- **Size.** C4's reference container diagram has 8 elements and 9 arrows. Ours has 36 and 55;
  the Mendel API's level-3 view has 22 and 80.
- **No visual meaning.** Almost everything is the same blue, and the types are not stated.
- **Unlabelled arrows.** Every generated import arrow lacks a label.
- **Poor layout.** The Mendel view collapses into one row of parallel lines.

The operator's decisions (2026-12-05):
1. **A top-level view after their sketch.** It is inspired by the sketch, not a copy: Mendel,
   the Forge and Wiener as the parts people talk about, each with its key capabilities in plain
   words, and what you get at the end.
2. **Low-level views may stay large, but organised.** Keep every component and arrow; fix
   grouping, layout, styling and labels.
3. **The top levels are fixed.** Split the containers view and give the whole model one visual
   language with a key.
4. **"The packages" stays**, restyled with the rest.

## Design

### 1. One visual language (all views)

- **Which part.** Every package file gains `part: mendel | forge | wiener | shared`, and every
  hand-written container and store gets a matching tag (`#mendel`, `#forge`, `#wiener`,
  `#shared`). Each part has one colour: Mendel indigo, the Forge amber, Wiener green, shared
  slate. Outside systems are grey. In a focused view, elements outside its scope are `muted`.
  A check fails if a package or container has no part.
- **Shapes by meaning.** The app is `browser`. The Redis queue is `queue`. Folders (drafts, run
  files, forge cache, registry) are `storage`. Only the two databases are `cylinder`. People
  are `person`.
- **Icons:** `tech:python`, `tech:fastapi`, `tech:postgresql`, `tech:redis`, `tech:react`,
  `tech:docker`, `tech:github`, and the nearest available for Nextflow. Use only icons that
  exist in LikeC4 1.61.1; check each by validating.
- **Type on each box.** The technology line names the C4 type first, as c4model.com does:
  "Container · Python, FastAPI", "Component · Python", "Store · PostgreSQL 17".
- **Arrows by meaning.** Each kind is in the key:

  | Kind | Line | Meaning |
  |---|---|---|
  | default | solid | A direct call |
  | `queues` (new) | dotted amber | Work handed over through Redis |
  | `runs` | solid primary | A container runs a component |
  | `uses` | thin dashed muted | An in-process import |
  | `imports` | thin dotted gray | A package import |

- **Size.** Containers and systems are `size lg`. Components stay `md` with a larger
  `textSize`. Every view must be legible at 1600×1000 after "fit".
- **Layout.** People are `rank source`; stores and outside systems are `rank sink`; routing is
  `ortho` where it reads better. The spacing is set on each `autoLayout`.

### 2. "Comeni at a glance" (new top view, hand-written: `architecture/glance.c4`)

- **Boundaries.** Mendel ("describe and build"), the Forge ("add and maintain tools") and Wiener
  ("run and watch"), as groups.
- **About 15 capability boxes, all existing model elements.** Each appears with
  `include … with { title, description }` in plain words:
  - Mendel: the app's pages, the builder agent, AI access, the rule system (resolver), data
    inspection, the compiler and MCP.
  - The Forge: the forge, the nf-core catalogue and the registry.
  - Wiener: the run engine (wiener-core and the worker), run events, and the app's run pages.
- **About 15 arrows, each a short verb.** They are hand-written relationships between those
  elements, of a new kind `glance`, and each carries `via 'module:function'`. The existing via
  check covers them.
- **The eye.** An arrow where data reaches a model carries a tag `#ai_sees`, drawn in a
  distinct colour with a key entry.
- **"What you get"** is one element listing the outputs that exist: the reproducible pipeline
  (`pipeline.yml`), its decisions and reasons, the run's results, and the tools' citations.
- **Unbuilt parts are drawn, marked planned** (operator, 2026-12-05): AI memory, a Wiener AI,
  and launching on Kubernetes or AWS Batch (whose profiles are emitted today but not launched).
  Each is an element or arrow tagged `#planned`, drawn dashed and faded, with a key entry. They
  carry no `via`, and the via check skips `#planned`.
- It becomes the first view (`index`), with the current landscape kept as `landscape`.

### 3. Level 2, split

- `containers` becomes an overview of no more than about 14 elements: the people, the app, the
  Mendel, Wiener and shared boundaries with their main containers, the two databases, the
  queue, and outside systems grouped as one boundary. The thin entries (inspection process,
  run console, command-line tools, each Nextflow run, the measuring step) and the folders move
  to the part views.
- `containers_mendel` and `containers_wiener` keep everything, laid out with rank constraints
  and the new styles. A `containers_forge` view is added if the forge's containers and stores
  read better on their own.

### 4. Levels 3 and the libraries: everything kept, organised

- **Arrangement.** The container sits at the top (`rank source`). Its own components are in its
  group, with what it runs in the first row. Other packages are in a `Libraries` group at the
  bottom, and `comeni-core` is `rank sink`.
- **Labels.** Each `uses` arrow is labelled with the names imported (up to three, then "…"),
  read from the import details the generator already loads. This meets the checklist's "every
  arrow is labelled". Arrows are styled as in section 1.
- **Optional grouping.** A package file may give components a `group:` (for example "Routes",
  "Agent", "Storage"). It becomes a nested group in level-3 views. It is used only where a
  container has more than about 12 components.
- **Library views** get the same arrangement and labels.

### 5. The packages and deployment

- **"The packages":** restyled by part, with `rank sink` for comeni-core.
- **Deployment:** the telemetry services sit in one "Telemetry (optional)" group, and the docs
  site is grouped as "Docs site (development only)". Labels are sized up. Every Compose service
  is still drawn (existing check).

## Checks

- All existing checks stay: freshness, via, purity, Compose coverage, `likec4 validate`.
- New:
  - Every package file and hand-written container or store has a part.
  - Every `glance` arrow has a `via` that resolves.
  - Every generated `uses` arrow has a label.
  - `containers` has no more than 16 elements in the exported model, so it cannot grow back.

## Delivery and review

1. **Prototype first:**
   - the visual language;
   - "Comeni at a glance";
   - the `containers` overview;
   - the Mendel API's level-3 view.

   Screenshots before and after, at 1600×1000. **The operator reviews them in the viewer before
   the rest.**
2. Then the part views, the other level-3 and library views, "The packages" and deployment.
3. Re-run the audit's scorecard on every view; update `docs/explanation/architecture-diagrams.md`.

## Non-goals

- Flowcharts (the operator's).
- Changing what the model says about the code.
- Removing components or arrows from level 3. **Amended 2026-12-05 (#627, operator's choice):**
  arrows across a level-3 or library view's boundary are dropped. About 40 real imports cross the
  Mendel API's boundary, and no layout kept them from sweeping over the view. The packages around a
  view stay as boxes, each opening its own view, where those arrows are drawn.

