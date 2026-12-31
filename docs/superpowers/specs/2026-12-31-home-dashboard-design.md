# Home dashboard redesign

Board: mix H on the design canvas (`DashH1` dark, `DashH2` light quiet day, `DashH3` phone).
Part of the settings and brand redesign branch (`feat/settings-redesign`), which lands as one PR.

## Why

The operator found four faults with Home once analyses exist:

- the Comeni Labs wordmark is nowhere on the page;
- the analysis cards say little (a Data / Build / Run strip) and do not scale or show the pipeline;
- *This machine* does not move live, looks bolted on, and ignores every other place a run can go;
- nothing on an analysis can be done from Home: no right-click, no menu.

## Goals

1. **The logo lives in the rail**, on every page. The collapsed rail shows the lens alone.
2. **One strip of places**, every place drawn alike: a dot, its name, its runs in words
   (*1 run*, *2 runs waiting*, *Idle*). The dot has one meaning per colour: filled cyan running,
   hollow cyan only waiting, grey idle, red can't reach. Amber is kept for *needs you*.
3. **A place's card** opens on hover, click or keyboard focus, closes on Esc. Same layout for
   every place: header, measures, graphs, its runs with *Watch*. This computer (a runner with
   `remote: false`) adds the machine's CPU, memory and disk as rings with a ten-minute graph,
   sampled every few seconds so it moves live. Every place shows what its live runs use, from
   the run's own series (Nextflow's `%cpu` and `peak_rss`), and *steps running now*.
   Place-wide totals on AWS or a cluster are not shown: Wiener does not ask for them.
4. **The list** replaces the cards: one row per analysis with its name, data line, one
   proportional bar (done, running, needs you, failed, still to come) and words under it, when it
   changed, and `⋯`. Words use *step* only, never *job* or *task*.
   Filters above it: All, Needs you, Running, Pinned. Pinned rows sit in their own group.
5. **A menu on every row**, from right-click, `⋯`, Shift+F10 or the menu key: Open, Open in Build,
   Run again (when it has run), Rename, Pin / Unpin, Download pipeline, Delete… (#705).
6. **The right column has two modes.** Nothing selected: the overview. A row selected: its preview,
   with the run's or the kept pipeline's map on Build's canvas, its facts and two actions.
   Esc goes back to the overview.
7. **The overview** stacks Needs you, New results, Updates, Activity. *Needs you* always shows; when
   empty it says *Nothing needs you*. The other three shrink to one line when empty, so the column
   never jumps. A new install with no analyses still gets the start page.
8. **Phone**: the places become a row of chips, Needs you moves under the bar, rows stack.

## Non-goals

- Duplicate: no server route copies a draft. Left out of the menu.
- A page of every run: `/runs` has none today. The strip's cards show the live runs.
- Place-wide totals from AWS Batch or Slurm.

## Approaches considered

- **Cards with a map each** (mix A): pictures of pipelines shrink to unreadable at 30+ steps.
- **A step strip per row** (mix D): smears past about 12 steps.
- **One proportional bar plus words, the map in the preview** (chosen): reads the same at 3 or 40
  steps; the map gets room where it can pan and zoom.

## Decisions

- **Reuse before adding.** The preview map is `RunCanvas` (a run) or `LivingCanvas` fed by
  `/pipeline/drawing` from the kept `pipeline.yml` (`/drafts/{id}/artifact`), the same path
  `useRunDrawing` takes for a run. The menu is the builder's `StepMenu`, moved to `ui/Menu.tsx`.
  Rows keep `progress.ts` (stages, `latestRuns`, `openChoices`, `when`). Needs you keeps its
  reasons from `Bands.tsx`. Places read `useRunners` and the board's runs grouped by `runner`.
- **Pins are kept by this browser** (localStorage), like the chosen runner. A server field can
  replace it if pins should follow a person between computers.
- **Step words come from the run graph** only for rows whose latest run is live or failed (few at
  a time). Other rows say *Done · 5 steps*, *Ready to run · 3 steps*, *Not built yet*.
- **Updates** shows the registry version's own sentence from the settings menu (the note
  `registry_releases.describe` writes, such as *Using v0.9.1. Newer versions are picked up as they
  come out.*), one line, linking to Settings. Mendel does not learn of a newer release while one is
  pinned, so the block never claims one is out. It grows only when that sentence names a problem.
- **New results** lists analyses whose latest run succeeded in the last seven days, newest first,
  each opening its run's outputs.
- **Activity** is derived: runs started and finished, analyses changed. Five lines, newest first.
- **Replaced code is deleted**: `ThisMachine`, `RunningNow`, the card grid.

## Left to the builder

Exact spacing, the order of graph colours, and how the card positions near the screen edge.
