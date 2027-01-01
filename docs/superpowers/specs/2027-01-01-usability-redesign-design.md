# Usability redesign: the audit's board, built

**Status:** the board was approved in chat on 2027-01-01 ("yep i think we can go ahead and plan for
implement"), after four rounds. Board: <https://claude.ai/artifact/H84mB61JrhYCDXRLd76WSq> (12 rows,
before and after, interactive). Findings: [usability audit](../../notes/usability-audit-2027-01-01.md).
Branch `feat/usability-redesign`; the parts stack on it and land as one PR.

## Why

Six independent walks of the app as a first-time researcher agreed on ten problems. The worst is a
page that contradicts itself: a run marked Done that says "2 of 7 steps", a Console of two blank panes,
and forge controls on an install with the forge off. The board settles what each page should show.
This spec says how to build it in the code as it is.

## Rules that hold across every part

- **Nothing invented on screen.** Every figure comes from a server answer. Where there is none, the
  page says so in one plain sentence (for example "Run 4 published no files."), without an
  explanatory paragraph.
- **Scientists want the detail.** Keep tool versions, ports, attempts, exit codes, peak memory,
  paths. Simplify wording, never content.
- **Plain wording** ([memory: plain-wording]): step and run, never task or job in the UI; no page-top
  explanation sentences; no "nothing is uploaded"-style reassurance lines.
- **Charts follow the dataviz skill.** Data marks use `#009AA3` (the brand teal `#0B7F86` fails the
  chroma floor as a data colour; it stays the colour of controls). Context grey `#7D8483` (3.8:1).
  One scale per chart, 2px lines, a dashed reference line labelled with its name and number, a
  crosshair and tooltip on every chart.
- **One owner for each fact.** The browser reads facts from the API; it does not recompute a second
  version ([CLAUDE.md]: each piece of knowledge has one owner).
- **Check each page in a browser** at 1440×900 against its board row before calling a part done.

## Approaches considered

1. **Build each row on the existing page, changing only what the board changes** (chosen). Rows 03,
   04, 05, 07, 08 and 10 were drawn as overlays on today's screens, so the board itself says "keep
   the rest". Smallest diff, least risk to what works.
2. Rewrite the run and data pages from the board's markup. Faster to match pixels, but it would
   throw away tested behaviour (live updates, cancel, delete, retries) and the board's markup is
   inline-styled mock code. Rejected.
3. Ship only the wording fixes now and the charts later. Leaves the self-contradicting run page,
   the worst finding. Rejected.

## The parts

Each part is one plan, committed on this branch before its code. Order: 1, 2, 3, 5, 4, 6, 7, 8, 9.

### Part 1. The forge off means no forge in the interface (finding 3; row 08)

Today the server already refuses forge writes when `COMENI_FORGE` is off (`forge_on` dependency,
`MF0537`), but the browser still shows their doors.

- One owner: `useForgeOn()` (`frontend/src/forge/useForgeOn.ts`). Add a `<ForgeOnly>` wrapper there;
  every forge door renders inside it. No other component reads the switch.
- Doors to wrap: *Forge this* (`registry/Selected.tsx`), *Change it* / re-forge (`registry/Tool.tsx`),
  *Add a reader in the Forge* (`analysis/data/Start.tsx`), *Add a measurement*
  (`registry/Measurers.tsx`), *Review learned rules* and *Cut a release* (`registry/Releases.tsx`),
  the `/forge` and `/forge/:id` routes (off: redirect to `/registry`).
- With the forge off, a catalogue tool not in the registry keeps its state ("Not in your registry")
  and shows no action; an update upstream is stated, not offered. Each catalogue row names its source
  (`nf-core`, `pegi3s`) beside the version, and a row is selected by source and path, so the two
  `fastqc` rows are told apart (today both highlight together).
- The Releases tab goes (Part 6 replaces it with Versions for everyone).
- Guard: a test that renders each door with the switch off and asserts it is absent, and a static
  test that no file but `useForgeOn.ts` reads `/health/forge`.

### Part 2. Runs tell the truth (findings 1, 4, 7, 12, 19, 20; rows 01–04)

**First, check the demo seed.** Seed a real small run (`make static` example or a real run on this
computer) and compare findings 1, 2 and 12 against it. Anything that comes only from the seed is
fixed in the seed (it must write whole runs), not in the pages. The page must still never contradict
itself on a partial record.

**Overview (row 01).**
- Header: status chip, then "7 of 7 steps · no failures · 24 min 27 s on this computer", from one
  source (the run's graph nodes), shared with the sidebar and Home.
- The canvas gets the full width, fitted to the pipeline's height (no empty band).
- Hovering a step shows a card: tool, how many ran and were retried, time, peak memory of what it
  asked, cores used of asked, "Click to open in Steps". Figures from `/runs/{id}/overview` rows.
- **What it used**, one time axis:
  - four figures: peak cores used of the place's cores, peak memory used of its memory, core-hours
    used, the longest step;
  - a timeline from `/runs/{id}/timeline`: one row a step, one bar per sample, the queue wait pale
    then the run solid, labelled with time and peak memory;
  - Cores and Memory charts from `/runs/{id}/series`: used as a line over a light wash, reserved as a
    grey line, the place's limit dashed and labelled; reserved above the limit shaded;
  - a crosshair through all three; the steps running at that moment stay lit; a card gives the time,
    the steps, and cores and memory used and reserved.
- `wiener_core.series` has no *memory used* curve. Add one, `memory used`, `Kind.DERIVED`, from each
  attempt's peak RSS held over its run, and say so in its tooltip ("peak per step, over its run").
- Limits are the place's own (finding 12): an AWS run is never measured against this computer.
- **Results** column: "This run published no files." or the files; "This pipeline publishes" with
  its outputs; *Worth a look* keeps the failed and retried steps and adds reserved-over-limit and the
  largest asked-against-used memory gap, each from the same numbers the charts draw.

**Steps (row 02).** Clicking a step on the canvas selects it (today: graph or timeline tabs). Under
it: a summary strip (samples done, longest, cores used of asked, peak memory of asked, read and
written, from the overview row) and a trace-style table per sample: attempt, waited, ran for, cores
used, peak memory (RSS) with a bar against what it asked (one number on the bar; the asked in the
tooltip), exit, log. Opens on the failed step, else the last that ran.

**Outputs (row 03).** The Outputs card says "Run 4 published no files." when the run is over and
published nothing, "Nothing published yet." while it runs, and lists "This pipeline publishes" from
the pipeline's outputs. Files, when there are some, stay as today.

**Console (row 04).** The log panel stays. The shell is closed by default: one line, "Shell in
runs/… · full access to this computer · Open a shell"; it opens on click. Fix the xterm `dimensions`
error and the `terminal/commands` 404 (finding 4).

**Navigation (finding 7 and the loading ones).** The sidebar's Run entry opens the live run, else the
latest, else New run; its subtitle follows the run being viewed. A Home row of a running analysis
opens its live run. A failed read (`…/keep` 422) shows its message instead of "Reading the run…"
forever. Cancel is a visible button; Delete moves into the ⋯ menu.

### Part 3. New run lists problems once (finding 18; row 05)

- The right-hand card becomes **Problems**: "3 problems", each with its input, what is wrong, and its
  fix button. The header chip says "3 problems". Hovering a problem outlines its row in *What it
  reads*.
- Remove the *What happens on this computer* card.
- Checks with nothing to check wait ("checked once samples are chosen") instead of passing green.
- The split button's arrow is not bright while the button is off.

### Part 4. Data: tick, see, drop (finding 5; row 06)

- Folders table: a visible tick box per folder (a ticked folder's subfolders show as included), the
  data root's path above it, columns name, files, size, modified, what the files look like. Size and
  modified come from the tree listing; add them to `Listing` if it lacks them.
- Counts follow the ticks (files, samples by name, references) and the summary line above shows what
  the pipeline reads from them.
- A drop area below the table ("Drop a folder or files here"); it answers a drag-over (border, tint,
  arrow) and ticks the matching folder through the existing `POST /api/data/locate`.
- *What Comeni reads* becomes **Data types**: a search over the registry's types and extensions, six
  shown, "n more, narrow the search". It scales when imports add hundreds.
- Remove "Elsewhere · later" and the empty-root card's copy; when the root is empty, one line says so
  and names the path.

### Part 5. No model: one clear state, and guides (finding 13; row 07)

- With no model: *Ask AI* on a step is hidden; Build opens on the Step tab; the Assistant tab shows a
  small dot and, on hover, "AI help needs a model. Building, editing and running work without one.
  Click to set one up in Settings." Clicking goes to Settings with a guide on Models · Connections.
- **Guides**, the highlighting mechanism (new, `frontend/src/ui/Guide.tsx`): a target registers with
  `data-guide="<id>"`; a guide is `{id, target, title, body, back?}` in one registry
  (`frontend/src/ui/guides.ts`); a URL `?guide=<id>` opens it. It scrolls the target into view, dims
  the page around it, rings it (pulsing twice), and shows a callout with *Back* and *Close*. The first
  guide is `set-up-a-model`. Later guides add an entry, never a new mechanism.
- Build, Home's "Describing an analysis in words needs a model" and the Assistant all link to that
  guide; nothing else opens Settings for a model.

### Part 6. Versions, for everyone (finding 15; row 09)

- Registry tab **Versions** (replaces Releases): the version new pipelines use, as the existing
  `registry.release` setting's menu (newest, or stay on a version); installed version and signature;
  last checked and when it checks (at launch and when Registry opens); tool counts.
- The releases list: tag, date, commit count, "✓ signed" from v0.9.0; clicking one shows its notes
  and a compare link on GitHub.
- New `GET /api/registry/releases`: published releases (`mendel_forge.releases.Release`: tag, notes,
  published_at) with `in_use` and `signed`, read through the existing release source; cached with the
  release check, never a fresh GitHub call per page load. Commit counts only if the source has them;
  otherwise the list shows notes only.
- Cutting a release stays forge-only (Part 1).

### Part 7. Home and phone speak in steps and runs (findings 8, 17; rows 10, 12)

- Places strip: "This computer · 2 running", "AWS Batch · 2 queued"; a queued place's dot is grey.
  Clicking a place lists its runs with step and progress.
- Progress words: running rows name the step ("Index the genome · 5 of 7"); queued rows say "Queued on
  AWS Batch · next" or "· 1 ahead" (never 1st, 2nd). Hovering a queued row shows the place's queue in
  order; hovering a running bar shows done, running and waiting, and the step it is on.
- Analyses filters count running and queued apart. New results carry the run number. Activity says
  what happened.
- Phone: places as two rows, the model notice wraps, search and New share a row, segments with a 2px
  gap.

### Part 8. Search finds tools and data types (finding 6; row 11)

Ctrl K searches analyses, tools (the catalogue, with source and "in your registry") and data types,
grouped; identical analysis names show their run or date; the footer hands on to the Registry search.

### Part 9. One sample count (findings 2, 19)

One owner for "how many samples": the analysis data (`/data/{draft}`), read by Home, the sidebar,
Build, the run and the report. A run's own count is what its record kept; when it kept none, the run
page says so in one line. Part 2's seed check decides how much of finding 2 is real.

## Out of scope

The Registry detail pane polish (finding 10), Settings' "Not built" options (16), the report's title
and tab (11), and scroll-zoom on graphs. They stay in the audit note for a later pass.

## Left to the builder

Component names inside each part, the exact tooltip layout, and test structure, within the rules above.
