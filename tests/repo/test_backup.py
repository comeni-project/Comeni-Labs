"""Back up before migrating, and restore (audit 5): against a throwaway PostgreSQL."""

import importlib.util
import re
import shutil
import subprocess
import time
import uuid

import pytest
from support.paths import ROOT

pytestmark = pytest.mark.slow

IMAGE = re.search(r"^TEST_DB_IMAGE\s*:=\s*(\S+)", (ROOT / "Makefile").read_text(), re.M).group(1)


def _tool():
    spec = importlib.util.spec_from_file_location("backup", ROOT / "tools/backup.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _psql(container, sql, database="postgres", user="postgres"):
    subprocess.run(["docker", "exec", container, "psql", "-v", "ON_ERROR_STOP=1", "-U", user,
                    "-d", database, "-c", sql], check=True, capture_output=True, timeout=60)


def _fresh(container):
    for name in ("mendel", "wiener"):
        _psql(container, f"DROP DATABASE IF EXISTS {name}")
        _psql(container, f"CREATE DATABASE {name} OWNER {name}")


def _seed(container):
    _fresh(container)
    for role in ("mendel", "wiener"):
        _psql(container, "CREATE TABLE alembic_version (version_num text);"
                         "INSERT INTO alembic_version VALUES ('abc123');"
                         "CREATE TABLE thing (id serial primary key, said text);"
                         "INSERT INTO thing (said) VALUES ('one'), ('two');", role, role)


@pytest.fixture(scope="module")
def database():
    if shutil.which("docker") is None:
        pytest.skip("Docker is unavailable")
    name = "comeni-backup-test-" + uuid.uuid4().hex[:8]
    subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "-e",
                    "POSTGRES_PASSWORD=x", IMAGE], check=True, capture_output=True, timeout=120)
    try:
        for _ in range(60):
            if subprocess.run(["docker", "exec", name, "pg_isready", "-U", "postgres"],
                              capture_output=True).returncode == 0:
                break
            time.sleep(1)
        time.sleep(1)
        for role in ("mendel", "wiener"):
            _psql(name, f"CREATE ROLE {role} LOGIN")
        _seed(name)
        yield name
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)


def test_backup_then_restore_gives_back_the_same_databases(database, tmp_path):
    tool = _tool()
    taken = tool.backup(database, tmp_path)
    assert taken.stat().st_mode & 0o777 == 0o700
    _fresh(database)
    tool.restore(taken, database)
    for name in ("mendel", "wiener"):
        assert tool.pg.fingerprint(database, name, name) == \
            tool.json.loads((taken / "manifest.json").read_text())["databases"][name]["fingerprint"]


def test_restore_refuses_a_database_that_has_tables(database, tmp_path):
    tool = _tool()
    taken = tool.backup(database, tmp_path)
    with pytest.raises(RuntimeError, match="already has tables"):
        tool.restore(taken, database)


def test_restore_refuses_an_archive_that_was_changed(database, tmp_path):
    tool = _tool()
    taken = tool.backup(database, tmp_path)
    (taken / "wiener.dump").write_bytes(b"not it")
    _fresh(database)
    with pytest.raises(RuntimeError, match="does not match its manifest"):
        tool.restore(taken, database)


def test_only_the_newest_backups_are_kept(database, tmp_path):
    tool = _tool()
    for _ in range(4):
        tool.backup(database, tmp_path, keep=2)
    assert len([p for p in tmp_path.iterdir() if p.is_dir()]) == 2


def test_retention_touches_only_this_tools_backups(database, tmp_path):
    tool = _tool()
    mine = tmp_path / "00-my-notes"
    mine.mkdir()
    later = tmp_path / "zz-photos"
    later.mkdir()
    for _ in range(3):
        newest = tool.backup(database, tmp_path, keep=1)
    assert mine.exists() and later.exists() and newest.exists()
    assert len([p for p in tmp_path.iterdir() if tool.NAMED.fullmatch(p.name)]) == 1
    with pytest.raises(ValueError):
        tool.backup(database, tmp_path, keep=0)


def test_the_code_has_one_newest_migration_per_database():
    tool = _tool()
    for versions in tool.MIGRATIONS.values():
        assert len(tool.code_heads(versions)) == 1


def test_only_a_database_behind_the_code_is_pending(database):
    """A restart that migrates nothing stops nothing and backs nothing up (review of audit 5):
    stopping the worker kills every running pipeline."""
    tool = _tool()
    _seed(database)
    assert tool.pending(database) is True  # the test databases say 'abc123'
    for name in ("mendel", "wiener"):
        [head] = tool.code_heads(tool.MIGRATIONS[name])
        _psql(database, f"UPDATE alembic_version SET version_num = '{head}'", name, name)
    assert tool.pending(database) is False
