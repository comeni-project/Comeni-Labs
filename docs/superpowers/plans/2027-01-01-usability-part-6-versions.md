# Usability Part 6: Versions, for everyone — record

**Spec:** `docs/superpowers/specs/2027-01-01-usability-redesign-design.md`, Part 6. Built test-first on
`feat/usability-redesign`, 2027-01-01 (plan kept short: two tasks, server then page).

## Task 1: `GET /api/registry/versions` — done (`368342fa`)

- [x] Tests (`packages/mendel-api/tests/forge/test_registry_releases.py`): newest first with notes and
  the one in use; the compare link against the release before; a signature once fetched, none
  before; the page asks GitHub nothing; empty before any check. Failed first, then passed.
- [x] Each check keeps `published` in `status.json`; `versions()` reads only that status.

## Task 2: the Versions page — done

- [x] Tests (`frontend/src/registry/Versions.test.tsx`): releases listed with in use and signed;
  notes and compare link, another on click; choosing a version writes `registry.release`; a
  Registry tab for everyone; Releases with the forge off leads here.
- [x] Browser check at 1440×900 against the real published releases.

## Rulings

- No commit counts: the release source gives notes and dates, not commits; the notes are the record.
- "Signed" is shown only for a release whose signature was checked (the one fetched), never assumed
  from its version.
- A status written before this change has no `published`; the list fills at the next check
  (launch or opening Registry).
