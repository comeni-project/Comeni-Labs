# Cloud storage as a data source (#516)

Status: decided with the operator (2026-12-07):

- **Wiener holds the credentials.** A cloud source is configured beside *Places to run*.
- **S3 and Azure Blob first.**

This follows the safety audit (#640): D3 (sealed, scoped, never to a model or to Mendel) and D4
(objects listed and measured with the local limits; object keys treated like paths).

## What it is

A lab whose sequencing data already sits in a bucket can tick a folder there on Data, as it ticks
a local folder. Comeni lists the folder's objects, measures each sample from its first 4 MB
exactly as for a local file, and a run reads the objects **in place** wherever the place it runs
can: nothing is downloaded to keep.

## Where each part lives

| Part | Owner | Why |
|---|---|---|
| A source's config and keys | **Wiener**, `running.sources` (sealed with the shared codec) | One copy of the keys, beside the runners that use the same kinds of storage |
| Listing a folder, reading an object's head | **Wiener**, `GET /api/wiener/sources…`, `POST …/head` | The only service holding the keys. Reads are capped at 4 MB, the scan's own limit |
| Browsing sources on Data | **The browser**, which calls Wiener as it does for runs | Mendel's API never calls Wiener (only its worker does) |
| Ticking a cloud folder | **Mendel**, which stores the URI (`s3://bucket/prefix/`, `az://container/prefix/`) | It is a folder of the analysis like any other |
| Scanning it | **Mendel's worker**, through a Wiener client (as for forge tests) | The scan stays one code path |
| Reading it in a run | **The runner**, with the source's keys when it needs them | The run reads in place |

## The object model

**Mendel** (`services/data/files.py`):

- `DataFile`, an ABC with `uri`, `name`, `folder_name`, `size`, `version` (mtime and inode
  locally, ETag in the cloud: the reuse key, #570) and `head(n)`.
- `LocalFile` wraps today's `Path` code unchanged: `os.open` without following links, a regular
  file only.
- `CloudFile` asks Wiener for its head.
- `files_of(folder)` returns one or the other: a local folder through the data roots, as today;
  `s3://` or `az://` through the Wiener client. The scan is rewritten against `DataFile`, with no
  change for local folders.

**Wiener** (`runners/store.py` and `sources.py`):

- `ObjectStore` gains `list(prefix) -> Listing` (sub-folders, and files with size and ETag) and
  `head(key, n)`. `S3Store` and `AzureBlobStore` implement both, and the contract suite tests
  them on moto and Azurite.
- `DataSource`, an ABC with `name`, `label`, `kind`, `uri_root`, `store` and `owns(uri)`.
  `S3Source` and `AzureSource` take pydantic configs like the runners', registered in a
  `SOURCE_KINDS` table.
- `Runner.reads_source(source) -> bool` and `Runner.source_environment(sources) -> dict`. Each
  runner says whether it can read a source in place, and what keys Nextflow then needs:

  | Runner | S3 source | Azure source |
  |---|---|---|
  | `LocalRunner` | yes, the source's keys in Nextflow's environment | yes, likewise |
  | `AwsBatchRunner` | yes, with the runner's own key, which must be able to read the bucket (its check says so) | no |
  | `AzureBatchRunner` | no | yes, if it is the runner's own storage account |
  | `SshRunner` | not yet | not yet |

  A run naming a source its runner cannot read is refused at submit (`MW0106`), naming the
  source. The run sheet's menu shows that place greyed out with the same reason. On this
  machine, two sources of one cloud with different keys in one run are refused, because Nextflow
  takes one set of keys per cloud.

## Path checks

`paths_outside` today refuses every URL. It now accepts a URI that a configured source `owns`,
and still refuses any other URL, a relative path, or a path outside the data roots. Object keys
are paths in every rule: never in the pipeline, the goal or a log.

## Data page

The Data rail's *Cloud storage · later* becomes **Cloud storage**, listing the sources. Opening one
browses its folders through Wiener, and ticking a folder adds its URI, as a local folder does. A
source that cannot be reached says why. References from the cloud are left for later: they stay
local files, standard references included.

## Settings

`running.sources`, *Cloud data*, a collection in Wiener's *Running* section. It has its own editor,
sharing the runners editor's parts (kind cards, hidden secrets, check before saving):

- S3: name, label, region, bucket, prefix, access key id, secret access key.
- Azure: name, label, storage account, storage account key, container, prefix.

Each source's check lists its prefix and reads one object's first byte. A source is read-only to
Comeni: no route writes to it.

## Tests

- **Store contract**: `list` and `head` on Memory, moto and Azurite.
- **Wiener routes**: listing, a head capped at 4 MB, a source that cannot be built, a URI outside
  any source refused, and `paths_outside` accepting owned URIs only.
- **Runner reading matrix**: `reads_source` and `source_environment` per runner; a submit
  refused with `MW0106`; a guard that no source key reaches the run's folder.
- **Mendel**: the scan on `DataFile` with no change for local folders (every existing scan test
  passes), a cloud folder scanned through a stand-in Wiener client, and the reuse key from ETags.
- **Frontend**: the Cloud storage rail, browsing and ticking, and the menu's reason for a place
  that cannot read a source.
- A real bucket is not walked here (see #645).
