# Usability Part 8: search finds tools and data types — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Ctrl K (board row 11) finds analyses, runs, tools and data types, grouped; two analyses with
one name are told apart; a footer hands the words to the Registry's search.

**Architecture:** `app/jump.ts`'s `jumpTargets` gains tools (catalogue rows the server matched,
`/forge/catalogue?q=&limit=5`) and data types (the authoring vocabulary's names), as two more groups;
`app/Jump.tsx` asks for them once a query is typed and shows the footer.

**Spec:** `docs/superpowers/specs/2027-01-01-usability-redesign-design.md`, Part 8.

## Global Constraints

- Nothing invented: a tool's version and source are the catalogue's; a type's name is the vocabulary's.
- The group once headed "Pipelines" says "Analyses" (the app's word).

### Task 1: Tools and data types in the search

- [ ] **Failing tests** (`app/jump.test.ts`): given catalogue rows, tools are targets labelled by path
  with `source · version` and `in your registry` / `not in your registry`, going to the Registry with
  that tool selected; given vocabulary names, a type matches by name or id (`gtf` finds
  `annotation.gtf`), going to Vocabulary; two analyses with one name carry their short ids.
  (`app/Jump.test.tsx`): typing `fastqc` shows a group `Tools`; the footer
  `Search the Registry for "fastqc"` goes to `/registry?q=fastqc`; the first group is headed `Analyses`.
- [ ] **Implement**; frontend suite, types; browser check of row 11.
- [ ] **Commit** `feat(search): Ctrl K finds tools and data types`
