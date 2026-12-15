# Audit: the forge against update bots

Step 3 of [the forge and agent rework](2026-12-08-forge-and-agent-rework-design.md). It maps what
the tools that keep dependencies current do, against what Comeni's forge does today, and says for
each behaviour whether the forge should **adopt**, **adapt** or **skip** it. Step 4 designs the
reworked forge from the operator's picks here.

- **Read:** the primary documentation of each tool, on 2026-12-09:
  - Renovate: the dashboard, pull request, merge confidence, scheduling, minimum release age and
    automerge pages
  - Dependabot: managing its pull requests, the comment commands, the options reference
  - conda-forge: updating packages, `conda-forge.yml`
  - Bioconda: updating recipes, the CI inventory, the contributor workflow
  - nf-core tools: `modules update` and `modules patch`

  Today's forge was read in its code: `packages/mendel-forge/`,
  `packages/mendel-api/src/mendel_api/services/{catalogue,forging,forge_*}.py`, `worker.py`'s
  crons and `frontend/src/forge/`.
- **Gaps, marked where they matter:**
  - conda-forge's rendered `bot` options page is empty: only `version_updates.exclude` is documented
    there.
  - Bioconda documents one bot command.
  - Dependabot's pages do not describe its pull request body or compatibility score.

  Nothing below is filled in from memory where a source was silent.
- **The filter this step applies:** Comeni is local first. The forge is switched on when Comeni
  starts and runs only while Comeni runs (spec, "Decisions already made"). Every change still needs
  a person's approval and a pull request. So anything that needs an always-on service, or merges
  without a person, is skipped or adapted.

## What matters most

1. **The forge already does half of what these bots do, and hides it.**
   - A nightly sync at 03:00 reads nf-core's catalogue (`worker.py`, `sync_catalogue_job`).
   - Each module has a state against the registry: imported, update available, gone upstream, in
     review, merged but not released (`mendel_forge/state.py`).
   - Re-forging starts from the registry's current contract, every value seeded as a proposal
     (`forging/rules.py`, `forging/values.py`).
   - Tests run as Wiener runs, and pull requests and releases are polled by crons.

   What a person sees of all that is one line on the forge's home ("N tools newer in nf-core") and a
   catalogue filter. Every bot here leads with the opposite: **a list of proposed changes, each one
   ready to review.**
2. **Every bot's proposal says what changed upstream, and ours does not.** Renovate puts the
   release notes and changelog in the pull request. Dependabot carries them too. nf-core's `update
   --preview` shows the diff of the module's files.

   Comeni already has what it needs: each registry module records its upstream repository, commit
   and path (`Upstream.repo`, `Upstream.sha`, `Upstream.path`), just as nf-core's `modules.json`
   records a `git_sha`. The diff between the held commit and upstream's latest, for that module's
   folder, is one `git diff` on the forge's clone.
3. **nf-core's patches are Comeni's contracts, and that is the hard case.** A patch is a local edit
   kept as a diff over an upstream module. An update re-applies it, and when upstream changed the
   same lines, the update still installs and the patch is kept aside.

   A Comeni contract is the same thing one level up: declared ports, settings and rules over a
   module. A re-forge seeds it again from the registry. What is missing is the conflict case: a port
   upstream renamed or dropped, a setting upstream removed. These must be surfaced as the items to
   decide, not silently re-seeded.
4. **Nobody merges a bioinformatics tool unattended here.**
   - Renovate and Dependabot can merge on green tests.
   - conda-forge's bot merges when a maintainer opts in.
   - Bioconda's Mergify merges an autobump whose tests passed and that has been open more than three
     days.

   Comeni's spec keeps a person's approval for every change, and a pull request to the registry. So
   the forge takes everything up to the merge, and leaves the merge to people.

## What each bot does, briefly

**Renovate.** Detects new versions per package datasource:
- *Dependency Dashboard:* one issue lists updates pending approval, those held by their minimum
  release age, open ones, and closed or ignored ones. Ticking an entry's box creates or recreates
  its pull request.
- *Approval:* `dependencyDashboardApproval` holds a pull request back until its box is ticked,
  for all updates or by rule (for example, every major update).
- *The pull request:* it embeds the release notes and changelog for exactly the versions crossed,
  and Merge Confidence badges: Age, Adoption, Passing and Confidence, from usage data across
  Renovate's users.
- *Pacing:* `schedule` (cron windows), `minimumReleaseAge` (wait until a release is old enough;
  security updates skip the wait), grouping by `groupName` in `packageRules`, and limits on open
  and hourly pull requests.
- *Closing:* a closed pull request for a grouped update is "immortal": recreated unless ignored on
  the dashboard.
- *Automerge:* waits for passing checks and an up-to-date branch, and never merges in the run that
  opened the pull request.

**Dependabot.** Version updates on a schedule (daily, weekly or monthly) per ecosystem:
- *Limits:* `open-pull-requests-limit` (default 5; 0 turns version updates off).
- *Groups:* `groups` by pattern, update type and dependency type; a dependency joins its first match.
- *Ignore and cooldown:* `ignore` by name, versions and update type. `cooldown` defaults to 3 days
  for version updates, settable per semver level.
- *Comment commands:* `rebase`, `recreate`, `ignore this dependency | major | minor | patch
  version`, `show … ignore conditions`, and `unignore`. Ignore choices are stored for the
  repository, and GitHub recommends moving them into the config file for a team.
- *Rebasing:* stops after 30 days unmerged, or once someone else pushes.

**conda-forge's autotick bot.** Loops over upstream sources:
- *Detection:* PyPI, GitHub releases and others, recording what it found in a data repository.
- *The pull request:* updates the recipe's source and version. Its dependency check is
  "experimental" and "should be reviewed".
- *Pacing:* it stops opening version pull requests for a feedstock with three or more open.
- *Fixing:* maintainers push fixes to the bot's own branch, not a new pull request.
- *Ignoring:* a wrong upstream tag is excluded with `bot.version_updates.exclude`.
- *Migrations:* separately, staggered changes across every feedstock (a new Python version).
- *Visibility:* pending versions are listed on a status page.

**Bioconda's autobump.** Runs hourly:
- *Detection:* per-host lookups (GitHub, PyPI, CRAN, Bioconductor and others) find a newer release.
  The bot rewrites the version, re-downloads the source to update the checksum, and opens a pull
  request labelled `autobump`.
- *Its limit:* it "does not yet know how to monitor changed dependencies", so a person checks them.
- *Merging:* a green build gets `please review & merge`; Mergify merges an autobump whose tests
  passed and that has been open for three days.

**nf-core tools.** `modules update` for one module or `--all`:
- *Preview:* `--preview` shows the diff before writing; `--save-diff` writes it to a file instead.
- *Pinning:* `--sha` pins a commit. `.nf-core.yml` excludes a module (`star/align: False`) or pins
  it to a commit, and wins over flags.
- *Patches:* a patch is re-applied after the update; if it no longer applies, the new version is
  installed and the patch file kept.

## Today's forge, by the same concerns

- **Detecting:**
  - *The sync:* a nightly catalogue sync, all or nothing (`services/catalogue.py`).
  - *Version:* a module's tool version is its conda package's (`mendel_forge/versions.py`), and
    "update available" means that version differs from the registry contract's (`state.py`).
  - *Commits:* **a module whose files changed upstream without a new tool version is not seen as
    changed**, although its held commit is known.
- **Proposing:**
  - *Starting:* a person opens a module in the catalogue and starts a forging.
  - *Re-forging:* it seeds every piece from the registry's contract, as proposals to accept or
    change, item by item (`forging/rules.py`).
  - *Upstream changes:* not shown anywhere.
- **Testing:** a forging's tests run as Wiener runs and are polled every 30 seconds
  (`poll_forge_tests`); a failed assembly reopens the piece it blames (`forging/protocol.py`).
- **Publishing:**
  - *The pull request:* goes to `comeni-registry`, with the GitHub token on the worker only.
    `publishing.py` places the draft, holds it to the registry's checks, and writes the record.
  - *After merging:* merges are polled each minute, and releases are followed hourly
    (`follow_registry_releases`).
- **Seeing it all:** the forge's home shows counts and calls ("N tools newer in nf-core"); the
  catalogue filters by state. There is no single list of what is proposed, open, waiting or
  ignored.
- **Ignoring or pinning:** nothing. A module the lab does not want to follow stays "update
  available" forever.

## The map

Each line: the behaviour, what Comeni does, and the verdict with a reason and a rough size.

### Finding what changed

- **Version detection on a loop.** Every bot has it; the forge runs a nightly sync. **Adapt: sync
  when the forge starts and then daily while Comeni runs** (S). A lab that starts Comeni on Monday
  morning should see Friday's releases without waiting for 03:00 on a machine that was off.
- **Changed module, same tool version.** nf-core tracks commits, and the forge tracks tool
  versions only. **Adopt: compare the held `Upstream.sha` with the module folder's latest commit**
  (S). A module whose `main.nf` changed (a new argument, a fixed output pattern) is a proposal
  even when the tool's version did not move. This splits "update available" into *new tool
  version* and *module changed*.
- **Gone upstream.** The forge lists it, never drops it. **Keep** as is: it becomes a proposal kind
  ("removed upstream: keep it, or retire it").
- **Minimum release age, or cooldown.** Renovate's `minimumReleaseAge`, Dependabot's 3-day default.
  **Adopt** (S): a proposal is held until the upstream change is a few days old (default 3 days,
  settable). An nf-core module fixed twice in a week then reaches the lab once.

### What a proposal says

- **What changed upstream.** **Adopt** (M), as the first thing a proposal shows:
  - the diff of the module's files between the held commit and the new one
  - the tool's version, old and new
  - nf-core's commit messages for that folder (the sync's `_last_changes` already walks that
    log, for each module's newest commit date)

  This is the step 1 audit's rendered diff applied to `main.nf` and `meta.yml`.
- **What it does to the contract.** No bot has this, and it is Comeni's real value. **Adapt nf-core's
  patch model** (M):
  - the re-forge seeds the contract from the registry, as today
  - **each port or setting upstream renamed, added or removed becomes an open item**, marked as
    such, beside the unchanged ones already accepted
  - the proposal reads "3 unchanged, 2 to decide", not a wall of items
- **Release notes and changelog.** **Adapt** (S): nf-core modules carry no per-module changelog, but
  the tool usually has releases. Link the tool's release notes when the conda package's homepage
  or repository gives them; do not try to summarise them.
- **Confidence badges** (Renovate's Age, Adoption, Passing). **Skip the crowd numbers**, which need
  usage data across many labs that Comeni does not collect (telemetry is opt-in and off). **Keep
  what we can know** (S):
  - how old the upstream change is
  - whether nf-core's own tests for the module passed at that commit, when the snapshot says
  - whether Comeni's forge tests passed

  These show as plain facts on the proposal, not a score.
- **Who proposed it.** **Adopt** (S): a proposal opened by the forge's check reads as the forge's;
  one asked for in the chat reads as the person's request. Every AI choice inside stays tier 4.

### Seeing everything at once

- **One dashboard.** Renovate's Dependency Dashboard. **Adopt as the forge's home** (M):
  - **waiting for you** (drafted and tested, needs review)
  - **in progress** (drafting or testing)
  - **in review** (pull request open)
  - **merged, next release**
  - **held** (younger than the cooldown)
  - **ignored**

  Each row opens its proposal. This is the "proposals queue" the spec names, and it replaces counts
  and calls.
- **Approval before work starts.** Renovate's `dependencyDashboardApproval`. **Adapt** (S): the
  forge drafts and tests automatically only for modules already in the registry (an update).
  A **new import** waits on the dashboard until someone asks for it, because drafting a new
  contract costs model calls and a person's attention.
- **Limits.** Renovate's open and hourly limits, Dependabot's 5 open, conda-forge's stop at 3.
  **Adopt** (S): at most N proposals drafted and tested at a time (default 3), the rest queued. On
  a laptop this also bounds the model calls and the test runs.
- **Grouping.** Dependabot's and Renovate's groups. **Adapt** (S): group by tool, so a tool's
  modules (`samtools/sort`, `samtools/index`) move together; one proposal can carry several
  modules of one tool. Do not group across tools: a lab reviews a tool at a time.

### Acting on a proposal

- **Commands in a comment.** Dependabot's `@dependabot ignore …`, `recreate`, `rebase`.
  **Adapt as the forge chat's commands** (S–M), on step 2's chat:
  - `/ignore` (this version, or this module)
  - `/recreate` (draft again from upstream)
  - `/import <module>`
  - plain words to the agent

  The chat is beside the queue, so the person never leaves the proposal.
- **Ignore and pin.** Dependabot's `ignore`, nf-core's `.nf-core.yml` excludes and pins,
  conda-forge's `version_updates.exclude`. **Adopt** (S):
  - *ignore a version* (a bad upstream tag)
  - *ignore a module* (the lab does not follow it)
  - *pin a module to a commit*

  These are stored in the installation's settings, shown on the dashboard's ignored tab, and
  undone there.
- **Fixing a proposal in place.** conda-forge maintainers push to the bot's branch rather than
  opening a new pull request. **Adopt** (S): a change in the chat or by hand amends the same
  proposal and its open pull request, never a second one.
- **Automerge.** **Skip.** A contract changes what pipelines are built from; a person approves each
  one, and the registry's pull request is reviewed there. The forge goes up to opening the pull
  request.
- **Immortal proposals.** Renovate recreates a closed grouped update. **Skip**: a closed proposal
  stays closed until upstream changes again, or the person reopens it from the dashboard.
  Recreating what a person closed would be the noise the bots' own users complain about.

### Running on a laptop

- **Hourly or continuous loops.** Bioconda hourly, conda-forge continuously. **Adapt:** check at
  start-up and once a day while running; draft and test only within the limit above; never wake
  a machine. Test runs go through Wiener as today, so a lab can point them at a cluster.
- **Migrations.** conda-forge's staggered, repository-wide changes. **Skip** for the forge: a
  change across every contract (a new schema version) is a registry release, made in the
  registry's own repository.
- **A status page.** conda-forge's version-updates page. **Fold into the dashboard**: the same
  list, inside Comeni.

## For step 4

- **The forge's home becomes the dashboard:** one list of proposals by status, with an ignored tab
  and a held tab. The catalogue stays the place to browse and import.
- **A proposal is a page:**
  - what changed upstream (the diff, the tool version, the commit messages)
  - what that does to the contract (unchanged items accepted, changed ones open, each AI choice
    marked)
  - its tests
  - its pull request

  The chat sits beside it with `/ignore`, `/recreate` and `/import`.
- **The forge's AI is step 2's agent**, with forge tools:
  - read the module's files at two commits, and the diff
  - read the registry's contract
  - set a contract item (a write, so *Ask first* applies)
  - run the tests
  - open or amend the pull request

  The fixed drafting flow (`forging/protocol.py`) becomes the agent's turns; the item model and its
  validation stay.
- **The automation is bounded:** check on start and daily, a cooldown, at most N in flight, updates
  drafted automatically, new imports only on request, nothing merged.
- **It is opt-in:** none of this runs unless the forge is switched on when Comeni starts.

## Questions for the operator

1. **Automatic drafting for updates.** When the check finds a module the registry already has is
   newer upstream, should the forge draft and test the update by itself (within the limit), so it
   waits on the dashboard ready to review? Or should it only list it until someone asks? The first
   is what the bots do. It spends model calls and test runs without anyone asking.
2. **A module changed with the same tool version.** Should it count as an update too, or only a new
   tool version?
3. **The cooldown and the limit:** 3 days and 3 proposals at a time to start with, both in
   Settings?
4. **Ignore and pin:** for the installation only (Settings), or written into the lab's registry
   layer so a team shares them?

### The operator's answers (2026-12-10)

1. Updates are drafted and tested automatically, within the limit.
2. Any upstream change to a held module counts, even with the same tool version.
3. A 3-day cooldown and 3 proposals in progress to start, both in Settings.
4. Ignore and pin are stored for this installation only.

Sources: [Renovate: Dependency Dashboard](https://docs.renovatebot.com/key-concepts/dashboard/),
[Renovate: Merge Confidence](https://docs.renovatebot.com/merge-confidence/),
[Renovate: automerge](https://docs.renovatebot.com/key-concepts/automerge/),
[Renovate: minimum release age](https://docs.renovatebot.com/key-concepts/minimum-release-age/),
[Dependabot: managing pull requests](https://docs.github.com/en/code-security/dependabot/working-with-dependabot/managing-pull-requests-for-dependency-updates),
[Dependabot: comment commands](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-pull-request-comment-commands),
[Dependabot: options reference](https://docs.github.com/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference),
[conda-forge: updating packages](https://conda-forge.org/docs/maintainer/updating_pkgs/),
[conda-forge: conda-forge.yml](https://conda-forge.org/docs/maintainer/conda_forge_yml/),
[Bioconda: updating recipes](https://bioconda.github.io/contributor/updating.html),
[Bioconda: CI inventory](https://bioconda.github.io/developer/ci-inventory.html),
[Bioconda: workflow](https://bioconda.github.io/contributor/workflow.html),
[nf-core: modules update](https://nf-co.re/docs/nf-core-tools/cli/modules/update),
[nf-core: modules patch](https://nf-co.re/docs/nf-core-tools/cli/modules/patch.html).
