"""What the scaffold makes and the writer writes: files by relative path, and the real samples a
piece is proven on."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

Files = dict[str, bytes]
"""Relative POSIX paths (`measurers/formats/bed/format.yml`) to their contents."""


class Sample(BaseModel):
    """A real file a piece is drafted from and proven on. `person`: the person's own file, which
    they chose to use; `public`: a public test dataset or a URL they named."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    data: bytes
    origin: Literal["public", "person"]

    @property
    def case(self) -> str:
        """The fixture folder it goes in: its name up to the first dot (`a.fq.gz` → `a`)."""
        return self.name.split(".", 1)[0] or "sample"
