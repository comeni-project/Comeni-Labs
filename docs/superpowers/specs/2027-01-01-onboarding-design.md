# Onboarding: a setup card and tours

Status: approved on the board, 2027-01-01. Board:
[Comeni Labs onboarding: setup card and tours](https://claude.ai/artifact/VAGaecw7dPhjukgvdp6RDh).

## Why

People should be able to install Comeni, use it, and understand how it works without reading the
docs first. That means two things: everything they need is set up, and they have seen how a
pipeline is built, why each choice was made, and how a run is read. A maintainer installs the same
product with the forge on, so their onboarding is the same plus the forge's own setup and tour.

## Research this design rests on

- **Swipe-through intro tutorials don't help.** In NN/g's study, people who read one did no better
  than people who skipped it, and rated the app harder to use. Help that appears where the person
  is working does help: NN/g calls this a pull revelation, and the guide layer is one.
- **A setup checklist, not a wizard.** Shopify's setup guide and VS Code's walkthroughs share one
  shape: 4–9 steps, a progress count, one action per step, skippable, dismissable and reopenable.
  A wizard only fits three or four steps that depend on each other; ours don't.
- **A step is done when its state is true**, never when someone clicks Next. VS Code walkthroughs
  complete a step on an event (a setting changed, a command ran). A card that opens partly done
  gives a head start.
- **A coach mark must look unlike the app under it** (NN/g). Adobe Spectrum and Elastic EUI, the
  two design systems that ship tours, share one anatomy: a pointer to the target, a step count, a
  quiet *Skip tour* that is gone on the last step, *Finish* instead of *Next* at the end, and a
  beacon where the person has to act.
- **No tour library.** Shepherd is the most accessible but AGPL; Joyride and driver.js would be a
  second highlighting mechanism beside `GuideLayer`. Kibana's guided onboarding registers each
  plugin's guide steps in one registry; we do the same with data.
- **Plain copy.** Wikipedia's *Signs of AI writing* and GOV.UK's interface guidance: one idea per
  sentence, verb first, *you*; no semicolon-joined clauses, no *X, not Y*, no three-item lists
  packed into a sentence, no stiff nouns. The board's copy is the copy to ship.

## What people get

### The setup card

On Home, top of the right column (above *Needs you*); on Welcome, under the start box. A tinted
header with a progress ring and *3 of 6 done*, then numbered lines. A line opens to a sentence, a
**Show me** button and *Done when …*. *Hide* hides the card; Settings › This install › *Setup card
on Home* brings it back. The card disappears by itself once every line is done.

| | Line | Show me | Done when |
|---|---|---|---|
| 1 | Check your data folder | guide: Settings › This install › Data folders | the data folder has at least one file |
| 2 | Connect an AI model (optional) | guide `set-up-a-model` | a connection answers (a model is configured) |
| 3 | Check where runs happen | guide: Settings › Running › Places to run | a worker is here to start runs |
| 4 | Registry up to date | guide: Registry › Versions | the version in use is the newest published |
| 5 | Take the tour | starts tour `how-comeni-works` | that tour is finished |
| 6 | Start your own analysis | New analysis | an analysis exists besides the example |

With `--maintainer` three lines follow under *For maintainers*:

| | Line | Show me | Done when |
|---|---|---|---|
| 7 | Add the forge's GitHub token | guide: Settings › Registry › Publishing | GitHub accepts it with write access |
| 8 | Set the registry repository | guide: Settings › Registry › Publishing | Comeni can reach the repository |
| 9 | Take the forge tour | starts tour `the-forge` | that tour is finished |

Line 3 ticks on a worker being here: the local place shows *Ready* today without a check, so the
worker is the real fact that steps can start on this computer. Its *Done when* reads *Done when
this computer can start runs*. Line 1's Show me opens a new Settings row, *Data folders*, under
This install: the board showed the Data page, which needs an analysis open.

### Guides and tours

A **guide** is one stop: a ring on a page element and a coach mark. A **tour** is an ordered list of
stops. Both are drawn by `GuideLayer`, which becomes the dark coach mark from the board: a pointer
on the side facing the target, step segments and *n of N* for a tour, *Skip tour* (left, quiet,
not on the last stop), *Back*, *Next* or *Finish*. A stop that asks for an action shows a beacon on
the target and a *Try it* line, and moves on when the action happens. The existing
`set-up-a-model` guide takes the same look, so every guide looks alike.

**Tour `how-comeni-works`**, on the example analysis:

1. Home: your analyses, and the bar of places.
2. New analysis: three ways to start. *Open the example* opens `examples/rnaseq.yml`.
3. Data: choose the data.
4. Build: the pipeline. *Try it: click Align reads.*
5. Build: one step (tool, inputs, settings; a change is recorded as yours).
6. Pipeline file: why each choice (who set it, a rule, you or the AI; AI values stay marked).
7. New run: before a run. *Run the example…* offers the download.
8. Run overview: reading a run. *Finish*.

**Run the example** (stop 7): a window says Comeni will download a small RNA-seq test dataset from
nf-core into its references folder, then run the pipeline on this computer, downloading each tool
the first time it is used. It shows the download size and a run time, both measured before
release. *Download and run* shows progress (test data, then the run); *Not now* leaves stop 7.
Without internet the tour goes on without the run.

The data folder is mounted read-only in the release, so the test data does not go there: the Mendel
worker, which already downloads standard references into the references folder (the one folder it
may write), downloads it into `<references>/comeni-example` with the same verified download. That
folder counts as a data folder while it exists; Wiener already reads the references folder. The
board's separate *Tools* line is dropped: the run pulls each container as its first steps start,
so there is nothing apart from the run to measure.

**Tour `the-forge`** (maintainers): 1. a Registry tool that is not in the registry: *Forge this*;
2. the forge's list of proposals; 3. Releases: *Cut a release*.

### `--maintainer`

`comeni start --maintainer` (and `install.sh … --maintainer`) runs the image built from the
Dockerfile's `forge` target with `COMENI_FORGE=on`, and the install remembers it. The release
workflow builds and pushes that image beside the runtime one. Settings › Registry gains a
*Publishing* section: **GitHub token for the forge** (a secret, with *Check*) and **Registry
repository** (`owner/repository`, with *Check*). Today both are environment only
(`COMENI_FORGE_GITHUB_TOKEN`, `MENDEL_REGISTRY_REPO`); the environment still wins where set.
Moving the token into Settings changes who holds it: this is a decision for the operator, set out
in Part 4's plan with its alternatives.

## How it is built

- **Facts have one owner: the server.** `GET /onboarding` answers what is true about this install,
  each fact a class with a key and a `check()` in one registry (`services/onboarding.py`), read the
  way `/attention` joins both halves. A fact that cannot be answered (Wiener away) is `null`, shown
  as not done, never as an error. It also answers whether the card is shown and which tours are
  finished, so the browser asks one question.
- **Steps, guides and tours are UI data in one registry in the browser** (`onboarding/steps.ts`,
  `ui/guides.ts`): a step names the fact that completes it by a key the generated client types;
  a tour is a list of guide stops. A new step, guide or stop is one entry. Nobody switches on a
  step's id.
- **What a person chose is kept as installation settings**, declared in the catalogue:
  `system.setup_card` (toggle, default on) and `system.tours_finished` (the finished tours' ids,
  under *Technical details*).
- **Every guide target exists.** A guard test fails when a guide names a `data-guide` target that
  no component renders.
- **The example analysis is marked as the example** when *Open the example* creates it, so fact 6
  can leave it out.

## Parts

Built in order, each its own plan, one PR at the end.

1. **The setup card** (user lines 1–4 and 6): the facts endpoint, the two settings, the card on
   Home and Welcome, three new guides, `GuideLayer` as a coach mark, the target guard.
2. **Tours**: the tour engine in `GuideLayer`, tour `how-comeni-works` stops 1–6 and 8, *Open the
   example*, line 5.
3. **Run the example**: the test-data download, its measured size and time, stop 7.
4. **`--maintainer`**: the forge image in the release, the launcher flag, the Publishing settings
   (decision first), maintainer lines 7–9, tour `the-forge`.

## Not in scope

- The step panel saying why its tool was chosen (the tour uses the Pipeline file, which does).
- Telemetry on onboarding: it is off by default; usability walks judge it.
- A per-person card: there are no accounts, so card state is per install.
