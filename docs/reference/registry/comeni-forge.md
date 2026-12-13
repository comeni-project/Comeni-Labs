---
title: comeni-forge
description: Draft a codec, format or code measurer from a spec and real files, then check and prove it.
---

# comeni-forge

`comeni-forge` drafts a registry piece that reads data, from what it declares and from real files,
then holds it to the registry's rules and proves it on those files. The forge's assistant uses the
same steps, so a piece drafted by hand and one drafted by the assistant pass the same checks.

It drafts three kinds of piece today:

| Kind | Declared in | Its code |
|---|---|---|
| `codec` | `codec.yml` | `open(stream)`: unwraps bytes, such as gzip |
| `format` | `format.yml` | `confirms(first)` and `records(stream)`: confirms a file by its content and reads its records |
| `code_measurer` | `measurer.yml` with `by: code` | an `Accumulator` that folds records into one measurement |

The fields of each declaration are in the [measurer schema](measurer-schema.md).

## `comeni-forge new`

```bash
comeni-forge new format --id bed --reads regions.bed --extensions .bed --record contig \
  --sample a.bed
```

This writes `./bed/`:

- `format.yml`, the declaration, generated from the options
- `piece/bed.py`, with numbered slots, `# TODO(1):`, where the code is written. Each slot raises
  until it is written.
- `piece/test_bed.py`
- `piece/fixtures/a/a.bed`, the sample

A code measurer also gets `piece/golden.yml`, where you list the values it must give.

| Option | Meaning |
|---|---|
| `--id`, `--version` | The piece's id (its folder) and version, `0.1.0` by default |
| `--extensions`, `--magic` | A codec's file endings and the hex prefixes its files start with |
| `--reads`, `--extensions`, `--record` | A format's type ids, file endings and record shape (`sequence` or `contig`) |
| `--measures`, `--record` | A code measurer's measurement id and the record shape it reads |
| `--sample FILE` | A public file to draft from and prove on; repeat for more. It becomes a fixture in the piece, so use a test dataset, not your own data |
| `--dest DIR` | Where to write, inside the current folder; the id by default |
| `--diff` | When the folder already holds files, show what would change |

**Nothing is overwritten.** If the folder already holds files, `new` writes nothing. With
`--diff` it shows what would change instead. A folder outside the current one, or one reached
through a symbolic link, is refused (`MF0541`).

## `comeni-forge verify`

```bash
comeni-forge verify bed --registry path/to/registry [--strict] [--record]
```

`verify` checks the piece the way the registry's lint does (`MF0539`):

- the declaration loads, and its id is its folder's name
- the entry file is there
- the code imports only the allowed modules
- there is a test

It lists the slots still to write. With `--strict`, a slot still to write counts as a problem.

When the checks pass and every slot is written, `verify` proves the piece on real files in a
memory-capped process (`MF0540`):

- **A format** must give exactly each fixture case's `expected.json`, and must refuse the files of
  every other format in the registry.
- **A code measurer** must give each value in `piece/golden.yml`. Each entry names a registry
  format's fixture case, as in `- {format: fasta, case: multiline, value: 30}`.
- **A codec**'s samples must start with its magic, and must open into a file a registry format
  reads.

A new format's fixture case has no `expected.json` yet. `--record` writes one from a run, for each
case that lacks one, and lists it as something to read: it becomes the golden example only once
you have checked it says what the file holds. A report that is there is never overwritten.

## `comeni-forge chains`

```bash
comeni-forge chains bed --registry path/to/registry
```

`chains` lists the registry's pieces this one connects to:

- a format's records feed the code measurers of the same shape
- a code measurer reads the formats of its shape
- a codec opens files for every format

## `comeni-forge propose`

```bash
comeni-forge propose bed --to http://localhost:8000
```

`propose` opens a forge proposal from the piece's folder, its files as its items, each written by
you. Review, assemble, test and publish it in the forge, with the forge switched on. The piece's
fixture samples are not sent: add them on the proposal's page, where a public file becomes a
fixture and a file of your own is read where it lies, never copied, and never published.

## Other commands and output

`comeni-forge kinds` lists the kinds and their spec fields. Every command takes `--json`.

The exit status is 0 when the piece is clean, 1 when it has problems, and 2 when the command is
refused. **Exit 0 is not proven**: a piece with slots still to write exits 0 with `proven: false`.
Check `proven`, or use `--strict`. Each problem carries its code and its fix, as in the
[diagnostics](../pipelines/diagnostics.md).
