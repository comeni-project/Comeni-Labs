# Drop a folder or files to start an analysis

**Status:** approved in chat 2027-01-01 ("see exactly what each of those should take and implement the
warnings / relevant errors ... and the drag and drop"). Branch `feat/fresh-catalogue`.

## Why

The New analysis window has two ways that take things from the person's computer: *Start from your
data* and *Open a pipeline file*. Each should take exactly what it can use, say plainly when it is
handed something else, and accept a drag as well as a button.

## The constraint

Comeni reads files in place under the data roots and never copies them in (`CLAUDE.md`, boundaries).
A browser never tells a page where a dropped folder lives; it gives names, sizes and contents. So a
drop cannot be an upload. It is a **lookup**: the browser sends only names, sizes and relative paths,
and Mendel finds the matching folder under the data roots.

Approaches considered:

1. **Find it by name** (chosen). Nothing is copied or sent but names and sizes.
2. Upload copies. Breaks read-in-place and fills the disk. Rejected.

## What each way takes

| Way | Takes | Refuses, with |
|---|---|---|
| Start from your data | one or more folders, or files | `.yml`/`.yaml` only: "That looks like a pipeline file. Drop it on Open a pipeline file." |
| Open a pipeline file | exactly one `.yml` or `.yaml` file | a folder: "Drop a folder on Start from your data."; another type: "*x.pdf* is not a pipeline file. It should end in .yml."; several: "Drop one pipeline file at a time." |

The *Choose a file* button applies the same check as a drop.

## Finding a drop (`POST /api/data/locate`)

Body: the dropped items, each `{kind: folder|file, name, files: [{path, size}]}`; a folder sends up
to 50 of its files (relative paths), a file sends itself. Answer: each item with the absolute folders
that match it, sorted.

- A folder matches a folder of the same name under a data root whose sampled files all exist there
  with the same sizes.
- A file matches a file of the same name and size; its folder is the answer (Data reads folders).
- The walk skips hidden folders, goes at most 8 levels down, and stops after 100,000 folders or
  5 seconds; the answer says when it stopped early.

Then the window: no match says "Comeni cannot find *name* in its data folders. It reads files only
there."; one match per item creates the analysis, ticks those folders and opens Data; an item with
several matches lists them to choose from.

## The look

While a drag is over a card it takes the selected border and tint and says what letting go does
("Drop to find this in your data folders", "Drop to open this pipeline"). While looking it says
"Looking in your data folders…". A refusal shows in the card in the needs-you colour with
`role="alert"`, and clears on the next drag. The buttons stay for keyboard use.

## Left to the builder

Dropping on Data's own folder list, and dropping anywhere on Home, are later.
