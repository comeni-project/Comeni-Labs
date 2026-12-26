"""`run.sh`: a pipeline run by somebody who has Docker and nothing else (2026-12-19).

Nextflow runs in its own official image and starts each tool's image through the machine's
Docker, so the tools are the exact ones `pipeline.yml` records.

**The container starts as root only to become the caller**, so the results are theirs. The image
has a way of its own to do that, and it is not used: it makes the caller the owner of the
machine's Docker socket (tried 2026-12-19).
"""

from pathlib import Path

from comeni_core.artifact.pipeline import Pipeline
from comeni_core.spell.directives import NEXTFLOW_RUN

from mendel_compiler.emit import test_profile_missing

FILENAME = "run.sh"
PARAMS = "params.json"
"""The inputs a download answers by itself, beside the script when there are any."""

IMAGE = (f"nextflow/nextflow:{NEXTFLOW_RUN}"
         "@sha256:8faf5c1ca30ed1f50d3802d365f07cf328765eccabcb288c575b87adaf50915d")
"""The Nextflow Comeni's own runs use (`NXF_VER` in the Dockerfile), by digest. Published for
amd64 only."""

_SCRIPT = Path(__file__).parent / "templates" / "run.sh"


def render(pipeline: Pipeline, *, needs: list[str], bundled: bool) -> str:
    """The script. `needs` are the inputs the download does not answer, so it can ask for them;
    `bundled` is whether `params.json` is beside it and answers the rest."""
    values = {"IMAGE": IMAGE, "NEEDS": " ".join(sorted(needs)), "PARAMS": PARAMS,
              "BUNDLED": _yes(bundled), "HAS_TEST": _yes(not test_profile_missing(pipeline))}
    script = _SCRIPT.read_text()
    for name, value in values.items():
        script = script.replace(f"@{name}@", value)
    return script


def _yes(value: bool) -> str:
    return "yes" if value else "no"


def readme(pipeline: Pipeline, *, needs: list[str], bundled: bool) -> str:
    """The README's section on it."""
    inputs = "".join(f" --{name} /full/path/to/{name}" for name in sorted(needs))
    data = "" if bundled and not needs else " --data /folder/with/your/files"
    lines = ["## Run it with only Docker", "",
             "```bash", f"bash {FILENAME}{data}{inputs}", "```", ""]
    if bundled:
        lines += ["The data in this download is used"
                  + ("; the inputs above are still yours to give." if needs
                     else " automatically."), ""]
    if not test_profile_missing(pipeline):
        lines += [f"To try it first on a small public example: `bash {FILENAME} test`.", ""]
    lines += [
        "Nextflow and Java are not needed this way: Nextflow runs in a container too. The script",
        "can read this folder and any folder you add with `--data`. Results go in `results`.",
        "Keep this folder where its path has no spaces: Nextflow needs that.",
        "",
        "It gives that container control of this machine's Docker, which amounts to administrator",
        "rights on it. Where that is not allowed, install Nextflow and use the commands below.",
        "It works on Linux, macOS, and Windows through WSL; on Apple silicon it is slower, because",
        "the images are emulated.",
    ]
    return "\n".join(lines)
