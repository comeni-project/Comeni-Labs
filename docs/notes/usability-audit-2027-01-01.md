# Usability audit, 2027-01-01

Six independent walks of the app as a first-time researcher, in a real browser (Playwright, 1440×900,
1920×1200, a 390×844 phone, light and dark): one by the session lead, then five agents with the same
brief and none of the lead's findings. Demo data seeded, no AI model, the forge off. Nothing was
changed during the walks. Screenshots were kept in the session scratch folders (`audit/`, `ux1`–`ux5`);
the before/after board is the durable record.

**Caution:** findings 1, 2 and 12 may partly come from the demo seed, which wrote runs with only some of
their steps, no samples, invented memory figures and no console logs. Check each against a real run
before fixing; the page must still never contradict itself.

**Next:** the operator asked for a before/after board of the visual findings, iterated to 10/10, then
fixes for the visual and non-visual findings. Proposed batches are at the end.

## Found by all five

| # | Finding | Pages |
|---|---|---|
| 1 | A run marked **Done** says "2 of 7 steps finished · 5 to go"; Results says "did not run"; Outputs is empty; Home lists it under New results | run overview, outputs, Home |
| 2 | **Sample counts disagree**: "No data yet" on every Home row and in the sidebar, Build 12 samples, run 0, report 12 | Home, Data, Build, run, report |
| 3 | **Forge and maintainer controls on a normal install**: Forge this, Add a reader in the Forge, Add a measurement, Change it / Re-forging, Update to x, Cut a release with raw `MF0516 … COMENI_FORGE_GITHUB_TOKEN`, Review learned rules, the Forge page's `make dev FORGE=on` (also found by the lead) | Registry, tool page, Data, Measurers, Releases, /forge |
| 4 | **Console is two blank panes**: no "no log was kept" message, an empty shell labelled "full access to this machine", the Assistant opening itself with no model; an xterm `dimensions` error and 404s on `terminal/commands` (lead) | run console |
| 5 | **Data page dead end**: "Tick the folders…" with no checkbox, no way to add a folder, a disabled Read these folders; "Elsewhere: later" advertises an unbuilt feature (lead too) | Data |
| 6 | **Ctrl K finds only analyses** ("fastqc", "star" return nothing), headed "Pipelines", two identical "rnaseq" rows | search |
| 7 | **The sidebar Run entry** opens a blocked New run form rather than the latest or live run; its subtitle stays on Run 4 while viewing Run 1 | analysis sidebar, run |
| 8 | **Home status wording**: raw "SAMTOOLS_FAIDX · 5 of 7 …" cut off; "Running 4" counts queued; New results lists one analysis twice without a run number; Activity says only "X changed"; queued bars look like Ready bars | Home |
| 9 | **Graphs not fitted**: the run overview graph unreadably small; Build opens clipped on the right; hover cards cover neighbours | run overview, Build, Home preview |
| 10 | **Registry detail pane**: "Newer version upstream" badge wraps to three lines, description squeezed; two "fastqc 0.13.0" rows indistinguishable; list version differs from the installed one; "View tests (0)" leads nowhere (lead too) | Registry |

## Found by three or four

| # | Finding |
|---|---|
| 11 | The report is titled with a hex id; Heads-ups is styled as a warning while saying nothing needs checking; Report replaces the app in the same tab |
| 12 | Resource figures over capacity ("peak 40 GB of 32 GB", "64 GB now of 32 GB", "30 reserved of 20"); an AWS run measured against this computer; the caption "Measure a fact, of 32 GB asked" |
| 13 | Assistant controls live without a model: Build opens on the chat tab, an enabled "Ask anything" box, "Ask AI" on a step, the floating Assistant button (lead too) |
| 14 | "A tool test" runs listed in the AWS Batch menu |
| 15 | "Updates: Using the tool folder this install was set up with" never gives a version; "Use another version" does not look like a link |
| 16 | Settings shows "Not built" options; "Changed · Reset" unexplained; "Places to run: Run steps somewhere other than this computer" with This computer listed first |
| 17 | Phone: the places strip and the model banner are cut off; the run graph unreadable |
| 18 | New run lists the same three problems three times; empty checks pass green ("All 0 files are there", "Samples agree: 0 read alike", "0 files"); the split button's arrow is bright while the button is disabled |
| 19 | "This run kept no record of its data. The samples shown are the analysis's now." confuses |
| 20 | Cancel on a running run is small grey lowercase text; Delete weighs as much as Report |
| 21 | Internal words leak: "no kept sample is fastq.reads", "mendel emit", "Measure a fact", "On AWS Batch · AWS Batch", "Run 1 Queued —" |

## Found by one or two

- The Run page of an analysis with nothing built hangs on "Reading the run…" (a 422 from `…/keep` is never shown). Two agents and the lead.
- Clicking a running analysis on Home opens its empty Data page instead of the live run.
- Jumping to a Settings section scrolls the whole window and hides the sidebar; the index does not follow the scroll.
- Scrolling over a graph zooms it instead of scrolling the page.
- New analysis has no "start empty, add steps yourself" way.
- Analysis pages have no tab title (lead); the tool page's container digest runs 200 characters down the panel (lead).

## What every walk would keep

The New analysis window; the failed run's "Worth a look" card and its drill-down to the task log; Settings
(summary cards, search, hover help stating consequences); the Registry's formats chart, Vocabulary and
Measurers; the dark theme.

## Proposed batches

1. Forge off means no forge in the interface: one rule, one owner (3).
2. Runs tell the truth and show results: one source for status, steps and outputs; outputs on the
   overview; empty states that explain on Outputs and Console; the Run entry opens the latest run and a
   Home row opens the live run; no endless "Reading the run…" (1, 4, 7, 20, the one-or-two loading ones).
3. Data: a visible tick box, guidance when the root is empty, drop files there (5).
4. One owner for the sample count, shown the same everywhere (2, 19).
5. The no-model state everywhere: the Assistant becomes one "Set up a model" line (13).
6. Search covers tools and settings (6).
7. Polish: wording and names (8, 11, 15, 18, 21), fitted graphs (9), the Registry pane (10), phone, Settings.
