"""A finished run's results, as the files of one archive (2026-12-19).

Mendel's download holds the pipeline; this holds what a run of it made. They are two zips because
they belong to two services: Mendel's API has no key to this one, whose token permits running code.
"""

from pathlib import Path

from comeni_core.zipstream import Entry

REPORT = "report.html"


def published(root: Path) -> list[Path]:
    """Every file under a run's results folder, sorted by its name there. A link that leads out
    of the folder is not a result."""
    inside = root.resolve()
    return sorted((path for path in root.rglob("*")
                   if path.is_file() and path.resolve().is_relative_to(inside)),
                  key=lambda path: str(path.relative_to(root)))


def entries(root: Path, report: str | None) -> list[Entry]:
    """The archive's files; `report` is the run's report page, when there is one."""
    files = [Entry(f"results/{path.relative_to(root)}", path) for path in published(root)]
    return [*files, Entry(REPORT, report.encode())] if report is not None else files
