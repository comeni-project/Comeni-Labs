# Standard references, downloaded once per machine (#514)

Status: approved shape (operator, 2026-12-06). The catalogue goes on the vocabulary type, not in
a new registry kind. Downloads are optional and off by default, and may be switched on even on
an installation marked offline. The safety rules are D4 in
[the 0.0.2 safety audit](2026-12-06-data-leaves-the-machine-audit.md). Milestone 0.0.2.

## Problem

References shows *Standard references · later*. Today a person must fetch a genome and its
annotation themselves, put both under a data root, and pick each file by hand. They must also
keep the genome and the annotation from the same release, or the two disagree silently.

## Design

### The catalogue: a `standard:` list on the vocabulary type

`TypeDeclaration` (`comeni_core/declared/vocabulary.py`) gains `standard: list[StandardFile]`:

```yaml
# registry/vocabulary/types/genome.fasta.yml
standard:
  - set: grch38-ensembl-116
    label: Human GRCh38 · Ensembl 116
    url: https://ftp.ensembl.org/pub/release-116/fasta/homo_sapiens/dna/Homo_sapiens.GRCh38.dna.primary_assembly.fa.gz
    sha256: <64 hex>
    size: 881211416          # bytes, as served
    unpack: gzip             # gzip | none
    licence: Ensembl data, no restrictions on use (https://www.ensembl.org/info/about/legal/)
```

- **A set** names the files that belong together: the genome and annotation of one release.
  `Vocabulary.standards` collects every type's entries by set. A set's label must be the same
  on every type, which is checked at load time.
- **`url` must be `https`.** `sha256` is 64 hex characters, and `size` is a positive integer.
  An unknown field is refused (`extra="forbid"`, as on the rest of the type).
- The first sets are yeast R64-1-1 (Ensembl 115), human GRCh38 (Ensembl 116) and mouse GRCm39
  (Ensembl 116). Their checksums were computed by streaming each file, never copied from
  elsewhere.

**Landing order.** This repository accepts the field first. A registry PR then pins
`ENGINE_REF` to that commit and adds the entries, and is released. Finally the submodule moves
to that release. Until then the catalogue is empty and References says so.

### Where files go

`COMENI_REFERENCE_ROOT` (default `./.run/references`) is mounted **read-write only in Mendel's
worker**, which downloads, and read-only everywhere else. It is added to `MENDEL_DATA_ROOTS` and
`WIENER_DATA_ROOTS`, so a downloaded file is read and run like any file under a data root
(`MI0221` still checks every path).

Layout: `<root>/<set>/<file>`, where `<file>` is the URL's basename minus `.gz` when unpacked.
Each set directory carries a `manifest.json` recording each file's URL, its verified sha256 and
when it was downloaded. A set is ready when the manifest lists every file of the set and each
of those files exists.

### The download job

`download_standard(set)` is an arq job on the Mendel worker, one try:

1. **Refused unless downloads are switched on** (`registry.reference_downloads`). A switched-off
   installation makes no request.
2. **Disk check first**: the root's free space must be at least five times the set's size,
   which leaves room for gzip expansion.
3. For each file: stream it over HTTPS (`httpx`, no redirects to another scheme) into `.part`,
   hashing as it goes. More bytes than the declared `size` stop the download.
4. **The sha256 must match before anything else happens.** On a mismatch the file is deleted
   and the set is marked failed with both digests.
5. Unpack gzip into a second `.part`, then rename both into place. Write the manifest last.
6. A failure writes `<set>/failed.json` (why, when). Starting again clears it.

Progress, as bytes done of bytes total, is kept in Redis under the job, for the panel to poll.
Nothing about a person's data is sent: the request is a fixed public URL.

### The setting

`registry.reference_downloads`, *Download standard references*, a toggle in *Registry*, off
by default (`COMENI_REFERENCE_DOWNLOADS`). Its help text names the sources, what is fetched, and
that nothing about your data is sent.

### API

- `GET /api/data/standards`: each set with its label, its files (type, name, size, licence) and
  its state (`absent | downloading (done/total) | ready | failed (why)`), plus whether
  downloads are on.
- `POST /api/data/standards/{set}/download`: queues the job. It answers 409 when downloads are
  off (`MI0230`) and 404 for an unknown set.
- `POST /api/data/{draft_id}/standards/{set}`: uses a ready set in this analysis. It adds each
  file as a reference of its type through the existing `addReference` path, so each is measured
  like any reference. It refuses a set that is not ready (`MI0231`).

### Frontend

The *Standard references* panel on References lists the sets. Each row shows its label, total
size and licence, and one action: **Download**, a progress bar, **Use in this analysis**,
**Retry** (with the reason), or, when downloads are off, a line linking to the setting. A set
already used in this analysis says *In use*.

## Not in scope

- Indexes such as STAR or HISAT2. The pipeline builds them, and the build is the provenance.
- Removing a downloaded set. It is a folder under the reference root, and deleting it by hand is
  safe, because a set whose files are missing reads as absent.
- Mirrors and resuming a half-finished download. A failed download starts again from the
  beginning.

## Tests

- Pure (core): `StandardFile` validation (https only, sha256 shape, size), labels agreeing
  across types, `Vocabulary.standards` grouping.
- The download job through an `httpx.MockTransport` the tests inject, with no network: success, a checksum mismatch (the file deleted and the set failed), too many bytes,
  too little disk, and downloads switched off (no request at all).
- Routes, on the database: list states, queue, refuse when off, use a ready set (references
  added), refuse a set that is not ready.
- Frontend: each state's row. Then a browser check with the yeast set, downloaded for real.
