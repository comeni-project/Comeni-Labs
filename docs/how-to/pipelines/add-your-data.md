# Add your data

An analysis's data is the folders you tick on its **Data** page. Comeni reads the files where they
are and does not copy them; only a
[download you ask for](build.md#download-the-pipeline) can include them. It pairs them into samples and measures each one. The facts it
measures are what the pipeline is built from, and the same files are what a run reads. When the
agent asks for your data, its question links to Data.

The Data pages are being rebuilt (#511). Until they land, ticking folders is available through
the API (`PUT /api/data/{analysis}/folders`).

## Before you start

Your files must be under the folder this installation reads, `COMENI_DATA_ROOT` (see
[Install](../install.md#point-it-at-your-data)). A folder outside it is refused with `MI0221`.

## Tick the folders

1. Open the analysis's **Data** page.
2. In the rail's **Folders**, tick each folder that holds your files. A folder's own files are
   read, not its subfolders'. Tick those separately.
3. Wait for the scan. It reads the first 4 MB of each file, one sample at a time.

Files are paired by name (`_R1` and `_R2`, or `_1` and `_2`, any case, with Illumina's `_001`).
Any other file is a sample of its own, and a sample name met twice is numbered (`S1`, `S1#2`). A
link that leads outside the data folder is skipped, never followed.

Data already in an S3 bucket or an Azure Blob container is read where it is: see
[Use data in cloud storage](cloud-data.md).

## Add conditions and batches

**+ Add column** on the samples table adds a column you type into, one sample at a time. Use it
for a condition, a batch, or a fact nothing measured, such as strandedness. The run's samplesheet
reads these columns.

If your lab already keeps them in a spreadsheet, save it as CSV or TSV. Then choose **Add a
sample sheet**, or drop the file onto the samples. The first row must be a header:

- **Sample names** are read from the column headed `sample`, `sample_id`, `sample_name`, `name`
  or `id`, or else from the first column. A row matches a sample by name, ignoring case.
- **Every other column** joins the table. A column that already exists takes the sheet's values
  for the samples it lists, and keeps the rest.
- **Nothing is dropped quietly.** A report lists the samples with no row, the rows that match no
  sample, and any column skipped and why. A column is skipped when it is named after a fact the
  data measured, when it repeats a header, or when it has no value for any matched sample.

A sheet that matches no sample changes nothing, and is refused with the column it read the names
from (`MI0229`). The joined values are then ordinary cells, which you can edit one by one.

## Choose references

A pipeline that aligns or counts reads needs a reference genome and its gene annotation, once for
the whole analysis. On **Data → References**, each one the pipeline asks for has a slot: choose a
file from your ticked folders, or find any other file by name.

Or use a **standard reference**, such as *Human GRCh38 · Ensembl 116*. It is downloaded once for
every analysis on this machine:

1. Switch on **Settings → Registry → Download standard references**. It is off until someone does;
   off, Comeni makes no such request.
2. On References, choose **Download** beside the set. Its genome and annotation come from one
   release, so they agree.
3. When it reads ready, choose **Use in this analysis**. Both files become this analysis's
   references and are measured like any other.

Each file comes from the address the registry pins and is used only if its sha256 matches; a file
that does not match is deleted, and the set says why. Nothing about your data is sent. The files
live in the reference folder (`COMENI_REFERENCE_ROOT`), which is never offered as a folder of
samples. Deleting a set there by hand is safe: it reads as not downloaded.

## What the facts say

- **Where every sample agrees**, the value is the analysis's fact, marked *measured*.
- **Where they differ**, the fact *varies*. Each sample keeps its own value, for the run to use.
- **Where a sample did not measure it**, the fact stays open, and the agent asks you.
- **Your word stands over a measurement.** A fact you stated is not replaced by new data.
- **Facts follow the data.** Untick a folder, or tick another, and the facts change with it.
  Nothing has to be withdrawn.
- **A measured fact is a premise you check.** The steps that rest on it say so before you build.

FASTQ, plain or gzipped, is measured for read length, pairing and quality encoding. A file
nothing here reads is listed, and is not measured.

## What is kept

The analysis keeps the folders you ticked, each file's path, the samples by name and what was
measured on each, and deletes them with the analysis. Paths and sample names never enter the
pipeline file or a log. The agent's model may see sample names, so it can talk about your
samples. It never sees a path or a file's contents.
