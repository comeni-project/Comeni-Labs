---
title: Known limitations
description: Limits Comeni ships with on purpose, what each one costs, and what would lift it.
---

# Known limitations

These are limits Comeni ships with on purpose. Each was an operator's choice, recorded so the
cost stays visible and the choice is reopened when its premise changes. A defect that nobody
chose is a GitHub issue, not an entry here.

Each entry has one page, numbered in the order it was recorded, and never renumbered:

- **Status**: *Accepted* while the limit holds; *Lifted* once something removes it, with what
  did; *Superseded* when another entry replaces it.
- **Context**: what the feature is and why it was built this way.
- **Limitation**: what someone using Comeni cannot do, or what it exposes.
- **Consequences**: what follows, and what keeps it no worse than stated.
- **Revisit when**: the change in how Comeni is used that reopens the choice, and the options
  already known.

| Entry | Status | Revisit when |
|---|---|---|
| [L-0001: The Console's shell is host-level control](0001-console-shell-host-control.md) | Accepted | Comeni is hosted or shared |
