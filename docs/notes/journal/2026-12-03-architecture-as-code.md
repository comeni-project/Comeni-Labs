# 2026-12-03: architecture as code (LikeC4)

[The plan](../../superpowers/plans/2026-12-03-architecture-as-code.md), from
[the design](../../superpowers/specs/2026-12-03-architecture-as-code-design.md). The Mermaid
protocol diagram was judged ugly; the operator wanted C4-style pictures that move with the code,
plus flowcharts of how data and choices move, for a PI and for new contributors. LikeC4 was
chosen over Structurizr, because a flow with choices mattered more than strict C4.

## Where things stand

- **One model** in `architecture/` (LikeC4 1.61.1, its own `package.json`). Each package
  describes itself in `packages/<name>/architecture.c4`, read through `include.paths`.
- **Generated and committed:** `architecture/generated/flows.c4` (each `comeni_flow` flow, by
  `to_likec4`) and `imports.c4` (grimp, direct imports between workspace packages).
  `tools/generate_architecture.py --check` runs in `make docs`.
- **`make architecture`** (in `make check`, and a CI job of its own): `likec4 validate`,
  `format --check`, `export json`, then `pytest -m architecture`: every package has a
  component, every Compose service is drawn or left out with a reason, exactly the pure packages
  carry `#pure`, and no pure package imports an impure one.
- **Views:** for anyone, *Comeni and its world*, *How a sentence becomes a pipeline* and *How a
  run is watched* (both sequences, with the tiers as `alt` branches), and *Forging a tool*
  (generated). For contributors, *What Comeni is made of*, *Inside Mendel* and *Inside Wiener*,
  and *The packages*. Published by `make wiki` into `docs/assets/architecture/` (gitignored);
  the page is `docs/explanation/architecture-diagrams.md`.
- **Retired:** `comeni_flow/diagram.py`, `tools/generate_protocol_doc.py`, the diagrams page.
  The old address forwards to the new page.

## Left

- At 390 px the viewer opens cut off at the right; pan and zoom work. It is LikeC4's own app.
- `alt` in dynamic views is experimental in LikeC4; the sequences render correctly in 1.61.1.
- Three conceptual Mermaid diagrams stay (the tier ladder, the product loop, inputs and data).
