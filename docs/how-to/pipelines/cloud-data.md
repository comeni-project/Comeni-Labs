# Use data in cloud storage

If your sequencing data already sits in an Amazon S3 bucket or an Azure Blob container, Comeni can
read it there: Data lists its folders and measures each file, and any place to run can read it.
Nothing is downloaded to keep.

What happens to your data, in full:

- **Comeni only reads it.** It lists folders and reads files; it never writes to, moves or deletes
  anything in the bucket or container.
- **Measuring reads the first 4 MB of each file**, the same as for a file on this machine, through
  the run service. Nothing more of a file is read to measure it.
- **On AWS Batch and Azure Batch, the steps read the bucket itself** where the runner can (see
  below). Elsewhere, on this machine or a cluster, **Nextflow downloads each file into the run's
  work folder** for the run, and it is deleted with the run's working files.
- **The keys stay sealed**, with `COMENI_SETTINGS_KEY`, in the run service. Mendel, the builder,
  any model, Nextflow and a cluster never see them. A run gets one **signed link** per file
  instead: it reads that one file, nothing else, and stops working after **7 days**.

## Add cloud data

1. Open **Settings → Running → Cloud data** and choose **Add cloud data**.
2. Choose **Amazon S3** or **Azure Blob**.
   - **S3**: the bucket's **Region** and name, a **Folder** to offer (empty for the whole bucket),
     and an access key that can list and read that bucket and nothing else.
   - **Azure Blob**: the **Storage account**, its **key**, the **Container**, and a **Folder**.
3. **Check before saving** lists the folder and reads one file's first byte.

## Use it on Data

On an analysis's **Data → Folders**, the **Cloud storage** panel lists each source. Open one,
browse to the folder that holds your samples, and tick it as you would a folder on this machine.
**Read these folders** measures them, and the samples appear on Data as usual.

## Run it

Every place to run reads cloud data. **Run on … ▾** and *What happens on …* say how, before the
run is sent:

| Place | S3 | Azure Blob |
|---|---|---|
| This machine | downloaded for the run through signed links | downloaded for the run through signed links |
| A cluster over SSH | downloaded for the run through signed links | downloaded for the run through signed links |
| AWS Batch | read from the bucket by the steps, with the runner's own key, which must be able to read it | signed links |
| Azure Batch | signed links | read from the container by the steps when it is the runner's own storage account; else signed links |

Each file is a link of its own, so one run may read sources with different keys. Before the run
starts, Comeni reads one byte of each source it names: a source whose keys no longer work stops the
run there, naming the source (`MW0106`), rather than minutes later inside Nextflow.

## References in cloud storage

A genome or an annotation in a cloud folder can be a reference. Put it in a folder named
`ref`, `refs`, `reference` or `references` and tick that folder: Data offers its files as
references, as it does on this machine, and measures the one chosen. Standard references are
downloaded to this machine.

## Pipelines saved before 0.0.3

A pipeline saved before 0.0.3 may read samples from one folder by file name rather than from a
sample sheet. Such a pattern cannot be a link, so it needs the files **named as they pair**, such
as `S1_R1.fq.gz` and `S1_R2.fq.gz`, in one folder with no other matching file (otherwise
`MW0108`), and a place that lists the bucket with keys: this machine, which gives the source's
keys to Nextflow through its environment, or a Batch runner that reads the bucket itself. A
cluster refuses it (`MW0106`). Rebuilding the pipeline gives it a sample sheet, which every place
reads through links.

## Limits

- A signed link lasts 7 days. A run that reaches a file after that fails on it.
