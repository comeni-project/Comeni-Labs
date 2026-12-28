"""Files the tests put where a run would have them."""

import io
import zipfile
from pathlib import Path
from types import SimpleNamespace

import yaml
from wiener_api.services import launcher

PIPELINE = Path(__file__).parents[3] / "tests/fixtures/saved-pipeline/pipeline.yml"


def publish(run_id: str, files: dict[str, str]) -> None:
    """Put files where a real run's `publishDir` would have put them."""
    root = launcher.results_dir(run_id)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def bundle() -> bytes:
    """The zip Mendel sends for a run, with a real saved pipeline in it and stand-ins for its
    workflow files. The pipeline's `emitted.runs` names the real files, and Wiener refuses a
    bundle whose files are not those (`MW0109`), so it is left out: a file that names none."""
    saved = yaml.safe_load(PIPELINE.read_text())
    saved["emitted"].pop("runs", None)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("pipeline.yml", yaml.safe_dump(saved, sort_keys=False))
        archive.writestr("main.nf", "workflow {}\n")
        archive.writestr("nextflow.config", "params {\n    input = null\n}\n")
    return buffer.getvalue()


def staged(params: dict, workdir: Path) -> dict:
    """The parameters as a run on this machine reads them, its files delivered."""
    from wiener_api.runners.local import LocalRunner

    return LocalRunner().stage(SimpleNamespace(id="r1"), params, workdir).params


def sent(run, params: dict) -> None:
    """A run's parameters as its submit left them: written to its folder, and declared by its
    artifact as the values it leaves open, so the launch admits what the submit admitted."""
    from wiener_api.settings import settings

    folder = settings.artifact_root / run.artifact_id
    folder.mkdir(parents=True, exist_ok=True)
    config = folder / "nextflow.config"
    if not config.exists():
        config.write_text("params {\n" + "".join(f"    {k} = null\n" for k in params) + "}\n")
    launcher.write_params(run.id, params)
