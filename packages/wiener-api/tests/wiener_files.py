"""Files the tests put where a run would have them."""

import io
import zipfile
from pathlib import Path
from types import SimpleNamespace

from wiener_api.services import launcher

PIPELINE = Path(__file__).parents[3] / "tests/fixtures/pipeline-v11/pipeline.yml"


def publish(run_id: str, files: dict[str, str]) -> None:
    """Put files where a real run's `publishDir` would have put them."""
    root = launcher.results_dir(run_id)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def bundle() -> bytes:
    """The zip Mendel sends for a run, with a real saved pipeline in it."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("pipeline.yml", PIPELINE.read_text())
        archive.writestr("main.nf", "workflow {}\n")
        archive.writestr("nextflow.config", "params {\n    input = null\n}\n")
    return buffer.getvalue()


def staged(params: dict, workdir: Path) -> dict:
    """The parameters as a run on this machine reads them, its files delivered."""
    from wiener_api.runners.local import LocalRunner

    return LocalRunner().stage(SimpleNamespace(id="r1"), params, workdir).params
