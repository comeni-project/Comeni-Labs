"""**The facade** (forge plan for #524): the four things anyone does with a piece, whoever does
them. The CLI, the MCP tools and the forge's agent call these and nothing below them.

- `kinds`: what can be drafted, and each kind's spec fields.
- `new`: a spec and real samples become a piece's files, written where asked (never in place).
- `verify`: the static checks, then, when they hold, its golden examples.
- `chains`: the registry's pieces its ports connect to.
"""

from pathlib import Path, PurePosixPath

from comeni_core import yaml_strict
from comeni_core.diagnostics import coded
from pydantic import BaseModel, ValidationError

from mendel_forge.pieces.checks import Problem, check
from mendel_forge.pieces.files import Files, Sample
from mendel_forge.pieces.kinds import KINDS, KindName, PieceRef, Records, kind_of
from mendel_forge.pieces.scaffold import MeasuringKind
from mendel_forge.proposals.draft import Refused
from mendel_forge.workshop.prove import prove, record_missing
from mendel_forge.workshop.writer import write


class KindInfo(BaseModel):
    name: str
    declares: str | None
    fields: list[str]
    """The spec's fields, as `new` takes them."""


class NewResult(BaseModel):
    ref: str
    paths: list[str]
    """Relative to the piece's folder."""
    todos: list[str]
    diff: str


class VerifyResult(BaseModel):
    ref: str
    problems: list[Problem]
    todos: list[str]
    """Slots not yet written; problems themselves under `strict`."""
    proven: bool
    """Whether its golden examples ran and held."""


def kinds() -> list[KindInfo]:
    return [KindInfo(name=k.name.value, declares=getattr(k, "declares", None),
                     fields=sorted(k.spec_model.model_fields) if isinstance(k, MeasuringKind)
                     else [])
            for _, k in sorted(KINDS.items())]


def _measuring(name: str) -> MeasuringKind:
    kind = kind_of(name)
    if not isinstance(kind, MeasuringKind):
        raise Refused(coded("MF0538", f"a {name} is not drafted from a spec here: open a "
                                      "proposal for it in the forge"))
    return kind


def _todos(files: Files) -> list[str]:
    return [f"{path}:{n}: {line.strip().lstrip('# ')}"
            for path, content in sorted(files.items()) if path.endswith(".py")
            and "test_" not in PurePosixPath(path).name
            for n, line in enumerate(content.decode(errors="replace").splitlines(), 1)
            if "# TODO(" in line]


def new(kind: str, spec: dict, samples: list[Sample], dest: Path, *, base: Path,
        diff: bool = False) -> NewResult:
    """The piece's files from `spec` and `samples`, written into `dest` (under `base`), or the
    diff against what `dest` already holds. `Refused` (`MF0539`) when the spec does not load."""
    measuring = _measuring(kind)
    spec = {"entry": f"piece/{spec.get('id')}.py", **spec}
    for magic in spec.get("magic") or []:
        try:
            bytes.fromhex(magic)
        except ValueError:
            raise Refused(coded("MF0539", f"magic {magic!r} is not hex, like 1f8b")) from None
    try:
        model = measuring.spec_model.model_validate(spec)
    except (ValidationError, ValueError) as error:
        raise Refused(coded("MF0539", f"the spec does not load: {error}")) from None
    ref = PieceRef(kind=measuring.name, id=model.id)
    root = str(measuring.place(ref))
    files = {str(PurePosixPath(p).relative_to(root)): c
             for p, c in measuring.scaffold(model, tuple(samples)).items()}
    shown = write(files, dest, base=base, diff=diff)
    return NewResult(ref=str(ref), paths=sorted(files), todos=_todos(files), diff=shown)


def _load(path: Path) -> dict:
    """A declaration's data; `Refused` (`MF0539`) when it is not a YAML mapping."""
    try:
        data = yaml_strict.load(path)
    except Exception as error:  # noqa: BLE001 — any parse failure is the person's to fix
        raise Refused(coded("MF0539", f"{path.name} does not load: "
                                      f"{str(error).splitlines()[0]}")) from None
    if not isinstance(data, dict):
        raise Refused(coded("MF0539", f"{path.name} is not a mapping of fields"))
    return data


def _read(folder: Path) -> tuple[PieceRef, Files]:
    """The piece at `folder`: its ref from its declaration, its files keyed as in the registry."""
    found = None
    for kind in KINDS.values():
        if not isinstance(kind, MeasuringKind):
            continue
        declaration = folder / f"{kind.declares}.yml"
        if declaration.is_file():
            data = _load(declaration)
            if kind.declares == "measurer" and data.get("by") != "code":
                continue
            found = kind
            break
    if found is None:
        raise Refused(coded("MF0539", f"{folder} holds no codec.yml, format.yml or code "
                                      "measurer.yml"))
    ref = PieceRef(kind=found.name, id=folder.name)
    root = found.place(ref)
    files = {str(root / p.relative_to(folder).as_posix()): p.read_bytes()
             for p in sorted(folder.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}
    return ref, files


def verify(folder: Path, registry: Path, *, strict: bool = False,
           record: bool = False) -> VerifyResult:
    """The static checks; then, with none failing and no slot left, its golden examples. With
    `record`, a format's fixture case with no `expected.json` gets one from a run, to be read."""
    ref, files = _read(folder)
    todos = _todos(files)
    refused: list[Problem] = []
    if record and not todos and not check(ref, files, strict=False):
        written, refused = record_missing(ref, folder, registry)
        todos += [f"read {path}: recorded from a run; check it says what the file holds"
                  for path in written]
    problems = check(ref, files, strict=strict)
    proven = False
    if not check(ref, files, strict=False) and not todos:
        proved = prove(ref, folder, registry)
        problems += proved
        proven = not proved
    problems += refused
    proven = proven and not refused
    root = f"{kind_of(ref.kind).place(ref)}/"
    problems = [p.model_copy(update={"where": p.where.removeprefix(root)}) for p in problems]
    return VerifyResult(ref=str(ref), problems=sorted(problems, key=lambda p: (p.where, p.says)),
                        todos=[t.removeprefix(root) for t in todos], proven=proven)


def _registered(registry: Path) -> list[tuple[PieceRef, dict]]:
    out = []
    for kind in KINDS.values():
        if not isinstance(kind, MeasuringKind):
            continue
        for declaration in sorted((registry / "measurers" / kind.folder).glob(
                f"*/{kind.declares}.yml")):
            data = _load(declaration)
            if kind.declares == "measurer" and data.get("by") != "code":
                continue
            out.append((PieceRef(kind=kind.name, id=declaration.parent.name), data))
    return out


def chains(folder: Path, registry: Path) -> list[str]:
    """The registry's pieces this one connects to by its ports: a format's records feed the code
    measurers of their shape, a code measurer reads the formats of its shape, a codec opens bytes
    for every format."""
    ref, files = _read(folder)
    kind = kind_of(ref.kind)
    declared = files[f"{kind.place(ref)}/{kind.declares}.yml"].decode()
    mine = kind.signature(yaml_strict.loads(declared))
    linked = []
    for other, data in _registered(registry):
        if other.id == ref.id and other.kind is ref.kind:
            continue
        theirs = kind_of(other.kind).signature(data)
        feeds = any(isinstance(p, Records) and p in theirs.consumes for p in mine.produces)
        fed = any(isinstance(p, Records) and p in mine.consumes for p in theirs.produces)
        opens = ref.kind is KindName.CODEC and other.kind is KindName.FORMAT
        if feeds or fed or opens:
            linked.append(str(other))
    return sorted(linked)


def proposal_body(folder: Path) -> dict:
    """What `comeni-forge propose` sends: the piece's files as items, every one the person's.
    Its fixture samples stay behind: samples reach a proposal another way."""
    ref, files = _read(folder)
    kind: MeasuringKind = kind_of(ref.kind)
    root = f"{kind.place(ref)}/"
    relative = {p.removeprefix(root): c for p, c in files.items()}
    return {"kind": "import", "piece": ref.kind.value, "id": ref.id,
            "items": kind.items(relative)}
