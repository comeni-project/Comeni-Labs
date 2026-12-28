#!/usr/bin/env python3
"""Back up Comeni's databases before migrating them, and restore one (audit 5).

Every start of the stack runs `alembic upgrade head`, and many migrations cannot be undone, so
`make dev` and `make prod` call `before-upgrade` first: when a database holds data at a migration
the code has moved past, it stops the app's writers and backs up. Otherwise it does nothing, so a
restart for anything else leaves running pipelines alone and does not push out older backups.
A backup is a directory holding a `pg_dump` archive per database and a manifest with each
archive's digest and the migration it was taken at. Archives hold the application's data,
sample-derived facts among it: the directory is private (0700, files 0600) and is kept outside
the repository's tracked tree.

    python3 tools/backup.py backup  [--container comeni-db] [--into DIR] [--keep 3]
    python3 tools/backup.py restore DIR [--container comeni-db]

Restore refuses a database that already has tables: stop the stack, recreate the database
empty (see docs/how-to/install.md, Upgrade), then restore. Afterwards every table and sequence
is fingerprinted and must match the fingerprint taken from the restored archive's source.

The `docker exec`, fingerprint and private-file helpers are the consolidation tool's; this
imports them rather than keeping a second copy.
"""

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATABASES = ("mendel", "wiener")
DEFAULT_INTO = ROOT / ".run" / "backups"


def _helpers():
    spec = importlib.util.spec_from_file_location(
        "consolidate_postgres", ROOT / "tools" / "consolidate_postgres.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pg = _helpers()


def running(container: str) -> bool:
    found = subprocess.run(["docker", "inspect", "-f", "{{.State.Running}}", container],
                           capture_output=True, text=True, check=False)
    return found.returncode == 0 and found.stdout.strip() == "true"


def _head(container: str, database: str) -> str | None:
    """The migration this database is at, or `None` before the first."""
    out = pg.sql(container, database, database,
                 "SELECT to_regclass('alembic_version') IS NOT NULL;").strip()
    if out != b"t":
        return None
    return pg.sql(container, database, database,
                  "SELECT version_num FROM alembic_version;").decode().strip() or None


def _tables(container: str, database: str) -> int:
    return int(pg.sql(container, database, database, """
        SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p');""").strip())


NAMED = re.compile(r"\d{8}T\d{12}Z")
"""How this tool names a backup; retention touches nothing else in the folder."""


def _dumped(container: str, database: str, archive: Path, tries: int = 3) -> dict:
    """Dump one database, and its fingerprint as the dump holds it: taken before and after, and
    equal, or the app wrote meanwhile and the dump is taken again."""
    for _ in range(tries):
        before = pg.fingerprint(container, database, database)
        with archive.open("wb") as output:
            archive.chmod(0o600)
            pg.command(["docker", "exec", container, "pg_dump", "-Fc", "--no-owner", "--no-acl",
                        "-U", database, "-d", database], stdout=output, timeout=3600)
        if pg.fingerprint(container, database, database) == before:
            return before
    raise RuntimeError(f"{database} kept changing while it was backed up; stop the app "
                       f"(make dev-down) and back up again")


MIGRATIONS = {database: ROOT / "packages" / f"{database}-api" / "migrations" / "versions"
              for database in DATABASES}
_ASSIGNED = re.compile(r"^(revision|down_revision)\b[^=]*=\s*(.+)$", re.M)


DATABASE_SERVICE = "postgres"
"""The Compose service that holds the databases: the one left running for the backup."""


def stop_writers(compose: list[str], run=subprocess.run) -> None:
    """Stop every service Compose runs but the database, read from Compose itself."""
    listed = run([*compose, "config", "--services"], capture_output=True, text=True, check=True)
    services = [s for s in listed.stdout.split() if s != DATABASE_SERVICE]
    run([*compose, "stop", *services], check=True)


def code_heads(versions: Path) -> set[str]:
    """The newest migrations in the code: revisions no other revision comes after. Read from
    the files, so this needs no installed application."""
    made, after = set(), set()
    for script in versions.glob("*.py"):
        for name, value in _ASSIGNED.findall(script.read_text()):
            ids = set(re.findall(r"['\"]([0-9a-z_]+)['\"]", value))
            (made if name == "revision" else after).update(ids)
    return made - after


def pending(container: str) -> bool:
    """Whether starting this code would migrate a database that has data: a database at a
    migration the code has moved past. A fresh database has nothing to lose."""
    for database in DATABASES:
        head = _head(container, database)
        if head is not None and head not in code_heads(MIGRATIONS[database]):
            return True
    return False


def backup(container: str, into: Path, keep: int = 3) -> Path:
    """A new backup directory under `into`; the oldest of this tool's beyond `keep` removed."""
    if keep < 1:
        raise ValueError("keep at least the backup just taken")
    into.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory = into / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    directory.mkdir(mode=0o700)
    try:
        manifest = {"version": 1, "taken_at": directory.name, "databases": {}}
        for database in DATABASES:
            archive = directory / f"{database}.dump"
            fingerprint = _dumped(container, database, archive)
            manifest["databases"][database] = {
                "archive_sha256": pg.file_digest(archive),
                "migration": _head(container, database),
                "fingerprint": fingerprint,
            }
        pg.write_private(directory / "manifest.json", manifest)
    except BaseException:
        shutil.rmtree(directory, ignore_errors=True)
        raise
    ours = sorted(p for p in into.iterdir()
                  if p.is_dir() and NAMED.fullmatch(p.name) and (p / "manifest.json").exists())
    for old in ours[:-keep]:
        shutil.rmtree(old)
    return directory


def restore(directory: Path, container: str) -> None:
    """Restore each database from `directory` into an empty database of the same name, each in
    one transaction, then check both against the backup."""
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest.get("version") != 1 or set(manifest.get("databases", {})) != set(DATABASES):
        raise RuntimeError("not a backup this tool wrote")
    for database in DATABASES:
        if pg.file_digest(directory / f"{database}.dump") != \
                manifest["databases"][database]["archive_sha256"]:
            raise RuntimeError(f"{database}'s archive does not match its manifest; nothing done")
        if _tables(container, database):
            raise RuntimeError(f"{database} already has tables; restore goes into an empty "
                               f"database (docs/how-to/install.md, Upgrade); nothing done")
    for database in DATABASES:
        with (directory / f"{database}.dump").open("rb") as archive:
            pg.command(["docker", "exec", "-i", container, "pg_restore", "--no-owner",
                        "--no-acl", "--exit-on-error", "--single-transaction", "-U", database,
                        "-d", database], stdin=archive, timeout=3600)
    differ = [database for database in DATABASES
              if pg.fingerprint(container, database, database)
              != manifest["databases"][database]["fingerprint"]]
    if differ:
        raise RuntimeError(f"restored, but {', '.join(differ)} does not match its backup")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="verb", required=True)
    taking = sub.add_parser("backup")
    taking.add_argument("--container", default=os.environ.get("DB_CONTAINER_NAME", "comeni-db"))
    taking.add_argument("--into", type=Path,
                        default=Path(os.environ.get("COMENI_BACKUP_DIR", DEFAULT_INTO)))
    taking.add_argument("--keep", type=int, default=3)
    taking.add_argument("--if-running", action="store_true",
                        help="do nothing when the database container is not running")
    before = sub.add_parser("before-upgrade",
                            help="when a migration is pending: stop the app, then back up")
    before.add_argument("--container",
                        default=os.environ.get("DB_CONTAINER_NAME", "comeni-db"))
    before.add_argument("--into", type=Path,
                        default=Path(os.environ.get("COMENI_BACKUP_DIR", DEFAULT_INTO)))
    before.add_argument("compose", nargs=argparse.REMAINDER,
                        help="the Compose command for this stack, after --; every service "
                             "but the database is stopped before the backup")
    putting = sub.add_parser("restore")
    putting.add_argument("directory", type=Path)
    putting.add_argument("--container", default=os.environ.get("DB_CONTAINER_NAME", "comeni-db"))
    args = parser.parse_args(argv)
    if args.verb == "before-upgrade":
        if not running(args.container) or not pending(args.container):
            print("No migration pending; not backed up.")
            return 0
        compose = [part for part in args.compose if part != "--"]
        if compose:
            stop_writers(compose)
        print(f"A migration is pending. Backed up to {backup(args.container, args.into)}")
        return 0
    if args.verb == "backup":
        if args.if_running and not running(args.container):
            print("No running database to back up.")
            return 0
        print(f"Backed up to {backup(args.container, args.into, args.keep)}")
    else:
        restore(args.directory, args.container)
        print(f"Restored from {args.directory}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
