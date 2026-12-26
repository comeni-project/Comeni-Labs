"""Whether a run's results are here (audit 2, D6).

Where Nextflow's head runs on this machine it publishes into the run's folder, and they always are.
From a cluster they are copied home after the run ends, and that copy can fail: this says so, in the
run's own folder, so a half copy is never shown as everything the run made.
"""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

FILE = "results-home.json"


class Homecoming(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    state: Literal["away", "home", "incomplete"] = "home"
    """`away` until the copy has been tried."""
    problem: str = ""
    """What went wrong, as a person reads it."""
    missing: int = 0
    """Files the run published that are not here, or not whole."""
    published: int = 0

    def write(self, workdir: Path) -> None:
        (workdir / FILE).write_text(self.model_dump_json())

    @classmethod
    def of(cls, workdir: Path) -> "Homecoming":
        try:
            return cls.model_validate_json((workdir / FILE).read_text())
        except (OSError, ValueError):
            return cls()


def compared(published: dict[str, int], results: Path) -> int:
    """How many of the files a run published, by name and size, are not whole here."""
    def here(name: str) -> int | None:
        try:
            return (results / name).stat().st_size
        except OSError:
            return None
    return sum(here(name) != size for name, size in published.items())
