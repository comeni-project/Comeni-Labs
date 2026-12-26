"""Where a run publishes what it decided and measured: one layout, for the compiler that writes
it, Wiener that reads it back, the resolver that names the measuring steps and the report.

- A measuring step is a module under `modules/comeni/measure/<name>/`, its contract
  `comeni/measure/<name>@<version>`; it publishes `<sample>.measured.json` in its process folder.
- A value decided while the run goes is published as `decided/<step>.<setting>.tsv`, and a tool
  chosen per sample as `decided/<role>.tool.tsv`: one line per sample, its value, then each fact
  the decision read as `fact=value:source`.
"""

from typing import NamedTuple

MEASURE_PREFIX = "comeni/measure/"
"""The contract and module path of Comeni's own measuring steps."""
MEASURE_MODULES = f"modules/{MEASURE_PREFIX}"
MEASURED_SUFFIX = ".measured.json"
DECIDED = "decided"
"""The folder under the results that holds the values decided while the run went."""
TOOL = "tool"
"""The setting name a per-sample tool choice is published under."""


def measure_include(name: str) -> str:
    """A measuring step's module, as `main.nf` includes it."""
    return f"{MEASURE_MODULES}{name}/main"


def measured_name(sample: str) -> str:
    return f"{sample}{MEASURED_SUFFIX}"


def sample_of_measured(file_name: str) -> str:
    return file_name.removesuffix(MEASURED_SUFFIX)


def decided_name(step: str, setting: str) -> str:
    """A decided value's file, inside `DECIDED`."""
    return f"{step}.{setting}.tsv"


def decided_path(step: str, setting: str) -> str:
    return f"{DECIDED}/{decided_name(step, setting)}"


class DecidedLine(NamedTuple):
    """One fact a decision read, as a decided value's line carries it: `fact=value:source`."""

    fact: str
    value: str
    source: str

    def format(self) -> str:
        return f"{self.fact}={self.value}:{self.source}"

    @classmethod
    def parse(cls, text: str) -> "DecidedLine":
        named, _, source = text.rpartition(":")
        fact, _, value = named.partition("=")
        return cls(fact=fact, value=value, source=source)
