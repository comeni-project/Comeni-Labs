# One pipeline: audit and design

**Status:** proposed, 2026-12-19. Found while checking #671 against the yeast RNA-seq run.

## What is wrong

After the engine resolves the decisions, its result is stored twice:

| | Holds | Read by |
|---|---|---|
| **The build** (`PipelineAuthoringSession.blueprint`) | everything the engine decided | canvas, reviews, what the agent is told, the changes card |
| **The drawing** (`PipelineDraft.graph` + `provenance`) | steps, wires, values the AI set, a tier and a reason per step | preview, compile, save, gates, run, download, report, the drafts list, rule learning |

Saving does not write the build. `committed` copies it into the drawing, and `ir_of` resolves the
drawing again into a second pipeline. What the drawing cannot express is lost without a word. So the
screen shows one pipeline and the laboratory runs another.

```
decisions ─► engine ─► BUILD ─► canvas, reviews, agent
                         │
                         └─► drawing ─► engine again ─► FILE ─► run, download, report
```

## What is lost

Measured by sending 13 goals through both routes and comparing every field. The record differed in
all 13; what runs differed in two. Both were then seen in the app's own routes or a real run.

| Lost | Effect | Seen |
|---|---|---|
| **A value the person set** | the screen says 10; the file and the run use the default, 0 | app routes, test database |
| **The rule sending each sample to one tool** (`guard`, `mixed`) | every aligner runs on every sample and one result is thrown away | yeast run: a 50 bp sample counted from STAR, recorded as HISAT2 |
| **Open facts** (strandedness) | never asked, absent from the file | yeast run |
| **Alternatives at a tie, and the missing fact behind it** | a tie reads as a choice with one candidate | comparison |
| **The facts a rule rested on, and the layer it came from** | the reason cannot be checked | comparison |
| **The person's and the AI's values in `intent`** | opening the file again restores neither, and reports no difference | app routes |

Two more follow from using the drawing to represent the pipeline:

- **"Changed since saved" is computed from the drawing**, so a changed value reads as no change. Run
  and Download then use the old file.
- **Rule learning reads the saved files**, so it learns from answers that are missing.

Separately, **"what is still open" is worked out in at least five places** (the IR, the agent's
tools, the drafts list, the builder page, the run sheet), each by its own rule. None counts an open
fact, so the agent truthfully repeated "no unresolved settings".

### The run's canvas

The Run page has the same fault on the other side. Wiener holds the exact pipeline each run used, and
serves it. The page takes only the progress from it and draws **today's analysis** underneath, with
today's samples and references (`useBuildCanvas`, `useSamples`, `useReferences`). Change the
pipeline or the data after a run, and the old run is shown with steps, tools, samples and
references it never had; a new step reads as *waiting* on a run that finished.

### The drawing itself

Five places work out a pipeline's connections from its steps: the copy into the drawing, the build
canvas, Wiener's graph, the report's diagram and the layout. Only the code that writes Nextflow
knows about branches that join again (`mixed`). Every picture of the yeast pipeline therefore leaves
out the line from HISAT2 to the sort step, which is how a person could have noticed the fault.

The download, Wiener and the report do share one `pipeline.yml` and read it without changing it.

## Why nothing stopped it

- The drawing came first, when people built by hand. The engine's build was added beside it and
  copied into it, so the old save path kept working. Since #463 every analysis has a conversation
  and every canvas edit is read as a decision, so the drawing is no longer a source of anything.
- The invariant *`pipeline.yml` is the saved pipeline* is written down and not enforced. Two code
  paths may construct a `Pipeline`, and no test compares them.
- `_materialised` promises that preview and file agree. They do: both are wrong in the same way.
- Tests check that a person's change reaches the decisions, never that it reaches the file.

## The rule

> **The engine builds a pipeline once. Everything else reads that build.** A view may be made from a
> build. A build is never made from a view.

```
decisions + data facts + registry ─► engine ─► BUILD (immutable, named by its digest)
                                                 ├─► file ─► run, download, report
                                                 ├─► drawing (a view, never read back)
                                                 └─► open questions ─► agent, canvas, run sheet, report
canvas edit ─► decisions

run ─► its own copy of the file ─► the same drawing + progress
```

## Design

**`Build`**, a frozen value: the complete `Pipeline`, its layout and sites, and the digest of what it
was built from (the goal with the data's facts, the registry, the AI points).

**`BuildStore`**, the only way to reach one: `current(draft)`, `keep(draft)`, `kept(draft)`.

- *Keep* writes the current build's own text. Nothing is resolved.
- *Changed since saved* is `current.digest != kept.digest`.
- *Out of date* is a build whose inputs digest is not today's. It is built again or refused, as now.

**The drawing** becomes one pure view, `drawing_of(pipeline)`: steps, connections (joins included),
inputs and places. It lives in a shared package, so every picture is the same function of a
pipeline: Build's canvas, the Run page, the report's diagram and layout. No other code reads
connections out of steps. The browser has one canvas component, given a drawing.

**A run is drawn from its own pipeline.** Wiener serves the drawing of the file the run used, with
the run's progress, samples and references, which it already keeps with the run. The Run page asks
Mendel for nothing about a run. Past runs then never change, whatever happens to the analysis.

**Open questions** are one abstraction. Each kind is a class that finds itself in a `Pipeline`, says
what is open, why, and what would answer it, listed in one registry: a setting nobody decided, a
fact a tool reads, a tie between tools, a stated value the data contradicts, a run-time fallback.
The server lists them; the agent, canvas, run sheet, drafts list and report show that list and
compute none. #671's table reads the same list.

**Removed:** `committed`, `DraftProvenance`, `_restamped`, `_materialised`, saving a drawn graph, and
the draw and compare routes the app no longer calls.

## What makes it impossible to repeat

1. **One constructor.** A guard fails if anything but the engine's build calls `Pipeline.of`, or if a
   function takes a drawing and returns a pipeline. Forge tool tests are the one named exception.
2. **Every choice lands, checked at build time.** Each value, tool, exclusion and source a person or
   the AI chose must appear in the build, or the build says which did not and why. It is never
   silent. This alone would have caught the lost value.
3. **The same bytes everywhere.** One test walks varied goals through the app and requires the file,
   the preview, the compiled Nextflow, the download and the run's copy to come from one build.
4. **One drawing.** A guard fails if anything but `drawing_of` derives connections from steps. A test
   changes an analysis after a run and requires the run's page data to stay the same.
5. **Every kind of decision is shown.** A new kind of decision or question fails a test until the
   agent's view, the canvas and the report handle it.

## Alternatives

| | For | Against |
|---|---|---|
| **One build, read by all (proposed)** | nothing can be dropped, including what is added later; removes code | touches storage and every reader once |
| Extend the drawing to hold the missing fields | smallest change today | two sources remain; the next field is lost the same way |
| Keep only decisions and build on every read | one source | saving could differ from what was seen if the registry moved in between; slower |

## Order of work

1. **Stop the harm.** Keep, preview and compile use the stored build; *changed since saved* compares
   builds. Guards 2 and 3 first, failing. Release as 0.0.5.
2. **One store.** `BuildStore`, the one-way drawing, and the old path deleted. Guard 1.
3. **One drawing.** `drawing_of` for Build, Run, report and layout; runs drawn from their own file.
   Guard 4.
4. **Open questions.** The shared list, and the agent raising what is on it. Guard 5.
5. **Prove it.** Run the yeast analysis again: each sample through one aligner, strandedness asked,
   a hand-set value in the output.

## Pipelines already saved

The saved format does not change. On upgrade a saved pipeline whose build differs is shown as
changed, and saving it again corrects it. Runs already made cannot be corrected: the changelog and
the run page say that runs from 0.0.4 and earlier may have ignored a hand-set value or run every
aligner.

## Known risks

- **The yeast run may stop** once per-sample routing works. Read length is measured in the run after
  trimming, where lengths vary and the measurer answers "undetermined". The app measures it on the
  raw reads, so the samplesheet should carry that value. Step 5 checks it.
- **Test fixtures** build pipelines from drawings in about ten files, some with per-sample inputs a
  goal cannot state. They need a test-only builder, or the goal needs to state it.

## Not audited

The forge's own flow from draft to registry, and Wiener's fold from events to run state.
