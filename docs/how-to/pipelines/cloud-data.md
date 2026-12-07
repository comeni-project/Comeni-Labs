# Use data in cloud storage

If your sequencing data already sits in an Amazon S3 bucket or an Azure Blob container, Comeni can
read it there: Data lists its folders and measures each file, and a run reads the files in place.
Nothing is downloaded to keep.

What happens to your data, in full:

- **Comeni only reads it.** It lists folders and reads files; it never writes to, moves or deletes
  anything in the bucket or container.
- **Measuring reads the first 4 MB of each file**, the same as for a file on this machine, through
  the run service. Nothing more of a file is read to measure it.
- **A run reads the files where they are.** It is not offered a place that can't (see below).
- **The keys stay sealed**, with `COMENI_SETTINGS_KEY`, in the run service. Mendel, the builder and
  any model never see them. A run on this machine gives them to Nextflow through its environment,
  never through a file or a log.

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

Each place to run says whether it can read the data, on **Run on … ▾**:

| Place | S3 | Azure Blob |
|---|---|---|
| This machine | yes, with the source's keys | yes, with the source's keys |
| AWS Batch | yes, with the runner's own key, which must be able to read the bucket | no |
| Azure Batch | no | yes, when it is the runner's own storage account |
| A cluster over SSH | not yet | not yet |

A place that can't read the data is greyed out in the menu, with the reason.

Pipelines that read samples from a samplesheet name each file where it is. Pipelines that read
samples from one folder by file name need the files **named as they pair**, such as
`S1_R1.fq.gz` and `S1_R2.fq.gz`, in one folder with no other matching file: the run then reads
them in place by that pattern. Otherwise the run is refused with the reason (`MW0108`), because
renaming a cloud file would mean copying it.

## Limits

- References (a genome, an annotation) come from this machine for now, standard ones included.
- One set of keys per cloud in one run on this machine: two S3 sources with different keys can't
  be read by the same run there.
