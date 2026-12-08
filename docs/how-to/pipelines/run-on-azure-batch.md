# Run on Azure Batch

Run a pipeline's steps on Azure Batch while Nextflow and the results stay on this machine. It
works like [Run on AWS Batch](run-on-aws-batch.md), with Azure's services in place of AWS's.

What happens to your data, in full:

- **Copied for that run only.** The files the run reads are copied to the blob container and
  prefix you name, under `runs/<run>/inputs/`. Nothing else in their folders is copied. The run
  sheet lists how many files and how much data before you start.
- **Cloud data in your own storage account is read there.** Data in a
  [cloud data source](cloud-data.md) in the runner's storage account is read by the steps where
  it is; other cloud data reaches them through signed links. Neither is copied.
- **Each step runs in Azure,** on a pool Nextflow creates for the run. Working files go to
  `runs/<run>/work/` in the same container. The pool and its jobs are deleted when the run ends,
  so an idle pool does not keep costing.
- **Results come back here,** into the run's own folder.
- **Deleted with the run.** When the run's working files are cleared (Settings → Data
  retention: runs), or the run is deleted, Comeni deletes `runs/<run>/` from the container.
- **Your keys stay sealed.** Both account keys are stored sealed with `COMENI_SETTINGS_KEY`.
  Only Wiener's worker opens them at launch, and they reach Nextflow through its environment
  (`AZURE_BATCH_ACCOUNT_KEY`, `AZURE_STORAGE_ACCOUNT_KEY`), never through a file or a log.

Comeni makes no claim about how Azure stores or handles the copies. That is between your lab and
Microsoft.

## Before you start

You need an Azure subscription, and someone who can create resources in it. Then:

1. **A storage account** with a **blob container**, for example `comeni-runs`. Add a lifecycle
   management rule that deletes blobs under your prefix after a few days. Comeni deletes each
   run's copies itself; the rule catches anything left behind if a deletion fails.
2. **A Batch account** in the same region, linked to that storage account, with enough
   **vCPU quota** for the VM sizes your steps need. Nextflow picks a size from each step's cpus
   and memory.
3. Note each account's **name** and one of its **access keys**.

Nextflow installs `azcopy` on the pools it creates, so the nodes need nothing installed. See
[Nextflow's Azure guide](https://www.nextflow.io/docs/latest/azure.html) for pool sizing and
quotas.

Account keys give full access to their account. If your organisation prefers narrower
credentials, use dedicated accounts for Comeni, as this page assumes.

`COMENI_SETTINGS_KEY` must be set in `.env` for Wiener as well as Mendel, or the keys cannot be
saved. `make dev` passes it to both.

## Add the runner

1. Open **Settings → Running → Places to run** and add one, with **Kind** *Azure Batch*.
2. Give it a **Name** (lowercase letters, digits and dashes, such as `lab-azure`) and a
   **Label**.
3. Fill in the fields marked *Azure*: **Location** (for example `westeurope`), **Batch
   account** and **Batch account key**, **Storage account** and **Storage account key**,
   **Container**, and a **Prefix** (never empty: Nextflow refuses a work directory at a
   container's root).

A runner whose settings cannot be used is not offered on the run sheet. Wiener's
`GET /api/wiener/runners` lists it under `unusable`, with the reason. To check one before the
first run, `POST /api/wiener/runners/<name>/check`. It writes, reads and deletes one blob under
the prefix, and asks the Batch account for its pools with your key.

## Run

On an analysis's **Run** page, open the menu on the run button (**Run on … ▾**) and choose your runner. The page says how many
files, and how much data, will be copied and where. **Run on <label>** starts it.

Run → Console shows Nextflow's output. It does not open a shell beside a remote run (`MW0105`).

## Check a first run

- the run's pool and job appear in the Batch account, and go away when the run ends;
- `runs/<run>/inputs/` and `runs/<run>/work/` appear in the container while it runs;
- the results arrive in the run's folder here, and Run shows each step's progress;
- after the run's working files are cleared (or the run is deleted), `runs/<run>/` is gone;
- nothing in the run's folder (`site.config`, `params.json`, `console.log`) contains a key.
