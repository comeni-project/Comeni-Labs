# Data safety for the release install (0.1.3)

*Approved by the operator 2026-12-30: fix every finding of the data audit for 0.1.3, treating
Comeni as a tool on one machine, not a platform; nobody edits a `.env`. Then a second
independent review of the same topic with that rule added.*

The findings come from an independent audit (2026-12-30) of `ops/release/comeni.in`,
`ops/release/launch.sh`, `tools/release_bundle.py` and the docs. Each fix gets a test that fails
against the defect. All in `ops/release/comeni.in` unless named.

| # | Finding | Fix |
|---|---|---|
| 1 | The secrets key (`COMENI_SETTINGS_KEY`) is never generated, so saving a model key asks for a `.env` edit | Generated as a Fernet key with the passwords; kept in every backup |
| 2 | Every release install shares project `comeni`: a second folder takes over, and can delete, the first one's database | A project name per install in `settings.env`: `comeni` when that database volume is free, else `comeni-<hash of the folder>`; existing installs keep `comeni` |
| 3 | `--delete-data` erases the default data folder; the guard refuses only `/` and `$HOME` | `data/` and `references/` are kept unless empty; anything Comeni did not make stops the deletion; the prompt names what goes |
| 4 | After moving the folder, the next start uses the old path | `compose()` passes the folder; `settings.env` follows it; the `comeni` command finds its release next to itself |
| 5 | A failed backup is reported as done and rotates out a good one; dumps readable by all; manual backups push out the pre-upgrade one | `umask 077`; each step's status checked and the archive verified before rotation; pre-upgrade backups kept apart |
| 6 | `stop` removes the containers, leaving the database prunable; `stop --volumes` deletes it | `stop` stops; it takes no options |
| 7 | A backup holds only the database; no restore; backups only in the folder | One archive: a `pg_dump` per database with a manifest (the development backup's format), `settings.env`, kept pipelines, run pipelines, learned rules, registries, sign-in; `--with-results` adds results; `--to DIR`; `comeni restore FILE` |
| 8 | The fallback registry volume is filled on first start only and goes stale | No volume: the image's registry is used as it is |
| 9 | No path when PostgreSQL's major version moves | Start refuses a database from another major version and says to back up and restore |
| 10 | Docs promise "everything in one folder" | Say where the database is and what a backup holds |
| 11 | The launcher docs offer `--data`, which cannot work: the path is not mounted | Mount it read-only in the documented line; the launcher's message says so |

Out of scope: the development stack's project name (a checkout folder named `comeni` is the only
collision, and #2 avoids it); results are optional in a backup because they can be large.

Verification: the release tests (`tests/repo/test_release_bundle.py`), the slow launcher image
tests, `make check`, and a launcher smoke run; then the second review.
