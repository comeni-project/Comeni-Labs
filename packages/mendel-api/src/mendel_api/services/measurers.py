"""Who measures what, and where it runs: every measurer, with the places it may run (#465).

A measurer produces one measurement, by our own code over a format's records or by a tool plus a
parser for its output, and lists where it runs: the **server**, over an upload's head during the
conversation, and the **pipeline**, as a step over all the data during the run. This index is
what the conversation offers an upload from, and what the docs' *where it runs* table lists.

**Trusted layers only run code here.** A piece from a layer the operator has not named in
`MENDEL_TRUSTED_LAYERS` is listed, marked untrusted, and never run on this server. **And only
code the registry signed** (#661): before a piece is offered to run, its folder is checked
against the signed manifest of the release in use. Under `MENDEL_REGISTRY_SIGNATURES=require` a
piece that differs, or that no verified release vouches for, is left out; under `warn` it is
kept and the reason is logged once.
"""

import logging
from pathlib import Path

from comeni_core.artifact.digest import digest_of_directory
from comeni_core.declared.inspection import InspectionCatalogue
from pydantic import BaseModel, ConfigDict

from mendel_api.services import registry_releases
from mendel_api.settings import active_registry, settings

log = logging.getLogger(__name__)
_warned: set[str] = set()


class Measurer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    measurement: str
    by: str
    """`fastq@1.1.0 + read_length@1.0.0` for our code through a format, or
    `genome_length_fai@1.0.0 (nf-core/samtools/faidx@1.21)` for a tool's output parsed."""
    runs: list[str]
    """Where it may run, `server` before `pipeline`."""
    trusted: bool


def _trusted(catalogue: InspectionCatalogue, key: str) -> bool:
    return catalogue.origin.get(key) in settings.trusted_layers


def index(stack) -> list[Measurer]:
    """Every way the stack can measure each measurement, sorted `(measurement, by)`."""
    pieces = stack.inspection
    found = []
    for measurer in pieces.measurers.values():
        mine = _trusted(pieces, f"measurer:{measurer.id}")
        if measurer.by == "tool":
            found.append(Measurer(
                measurement=measurer.measures,
                by=f"{measurer.id}@{measurer.version} ({measurer.uses})",
                runs=list(measurer.runs),
                trusted=mine,
            ))
            continue
        for fmt in pieces.formats.values():
            if fmt.record != measurer.record:
                continue
            # A format that cannot run on this server takes the server out for both, and a
            # pairing left with nowhere to run is not a way to measure anything.
            runs = [r for r in measurer.runs if r != "server" or fmt.runs == "server"]
            if runs:
                found.append(Measurer(
                    measurement=measurer.measures,
                    by=f"{fmt.id}@{fmt.version} + {measurer.id}@{measurer.version}",
                    runs=runs,
                    trusted=mine and _trusted(pieces, f"format:{fmt.id}"),
                ))
    return sorted(found, key=lambda m: (m.measurement, m.by))


def _unsigned(piece, layer: Path, manifest) -> str | None:
    """Why the signed manifest does not vouch for this piece's files, or `None` when it does."""
    if manifest is None:
        return "the registry in use is not a verified, signed release"
    folder = piece.folder
    try:
        name = folder.resolve().relative_to(layer).as_posix() if folder else None
    except ValueError:
        name = None
    if name is None:
        return f"{piece.id} is not in the release in use"
    if name not in manifest.pieces:
        return f"{name} is not in the signed manifest"
    if digest_of_directory(folder) != manifest.pieces[name]:
        return f"{name} differs from the signed manifest"
    return None


def usable_pieces(stack) -> InspectionCatalogue:
    """The pieces this server may run: from trusted layers, signed by the registry (#661), and
    formats that run on a server. Each call reads the files again: nothing is cached across
    calls, so a piece changed on disk is caught at its next run."""
    pieces = stack.inspection
    layer = Path(active_registry()).resolve()
    manifest = registry_releases.manifest_of(layer)

    def signed(piece) -> bool:
        why = _unsigned(piece, layer, manifest)
        if why is None:
            return True
        if settings.registry_signatures == "require":
            return False
        if why not in _warned:
            _warned.add(why)
            log.warning("running registry code the registry has not vouched for: %s", why)
        return True

    def keep(kind: str, entries: dict) -> dict:
        return {key: piece for key, piece in entries.items()
                if _trusted(pieces, f"{kind}:{key}") and signed(piece)}

    # Only a format that runs on this server runs here; `lab` and `browser` are elsewhere.
    formats = {k: f for k, f in keep("format", pieces.formats).items() if f.runs == "server"}
    return InspectionCatalogue(
        codecs=keep("codec", pieces.codecs),
        formats=formats,
        # Only our code runs here, and only a measurer that says it runs on the server (#465).
        measurers={k: m for k, m in keep("measurer", pieces.measurers).items()
                   if m.runs_on("server")},
        origin=pieces.origin,
    )
