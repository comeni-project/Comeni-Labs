"""Prove a piece on its golden examples (forge plan for #524): real files, run through the
inspection runner in its own sandboxed process (`python -m comeni_inspect.run`, memory-capped),
compared with what the piece says it gives. Every failure is `MF0540`, naming the case.

- **A format** reports exactly each fixture case's `expected.json`, and refuses (by
  `confirms`) every other format's readable fixture: its decoys.
- **A code measurer** gives each value its `piece/golden.yml` states, on a registry format's case.
- **A codec**'s samples start with a declared magic prefix, and open into bytes a registry format
  reads.
"""

import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from comeni_core import yaml_strict
from comeni_inspect import harness, wire

from mendel_forge.pieces.checks import Problem, _problem
from mendel_forge.pieces.kinds import KindName, PieceRef

KEPT = ("PATH", "PYTHONPATH", "VIRTUAL_ENV", "LANG", "LC_ALL")
"""All of the environment the proof sees: none of the server's secrets (its tokens, its database
URL) reach a piece's code, which a person may not have read yet."""

MEMORY = 512 * 2**20
TIMEOUT = 30
REFUSED = "does not start like one"


DECLARATIONS = ("format.yml", "codec.yml", "measurer.yml")


def _declaration(folder: Path) -> dict:
    """The piece's declaration, by its kind's file name: other YAML beside it is not it."""
    path = next((folder / n for n in DECLARATIONS if (folder / n).is_file()), None)
    if path is None:
        raise ValueError(f"{folder} holds no declaration")
    return yaml_strict.load(path) or {}


def _ref(folder: Path) -> wire.PieceRef:
    data = _declaration(folder)
    return wire.PieceRef(id=data["id"], version=data["version"],
                         path=str(folder / data["entry"]), decided=data.get("decided", {}))


def _run(request: wire.Request, payloads: list[bytes]) -> dict:
    """The report the sandboxed runner gives, as JSON data."""
    stream = io.BytesIO()
    wire.write_request(stream, request, payloads)
    env = {k: os.environ[k] for k in KEPT if k in os.environ}
    try:
        with tempfile.TemporaryDirectory() as empty:
            done = subprocess.run([sys.executable, "-m", "comeni_inspect.run", "--memory-bytes",
                                   str(MEMORY)], input=stream.getvalue(), capture_output=True,
                                  timeout=TIMEOUT, check=False, env=env, cwd=empty)
    except subprocess.TimeoutExpired:
        return {"unreadable": f"it ran past {TIMEOUT} s"}
    try:
        return json.loads(done.stdout.decode() or "{}")
    except json.JSONDecodeError:
        return {"unreadable": f"the runner failed: {done.stderr.decode()[-200:]}"}


def _cases(folder: Path) -> list[Path]:
    fixtures = folder / "piece" / "fixtures"
    return sorted(p for p in fixtures.iterdir() if p.is_dir()) if fixtures.is_dir() else []


def _formats(registry: Path) -> list[Path]:
    return sorted(p for p in (registry / "measurers" / "formats").glob("*")
                  if p.is_dir() and p.name != "__pycache__")


def _reads(case: Path) -> bool:
    """Whether the case's expected report is of a file read, not refused."""
    expected = case / "expected.json"
    return expected.is_file() and "unreadable" not in json.loads(expected.read_text())


def _format(ref: PieceRef, folder: Path, registry: Path) -> list[Problem]:
    where = str(folder)
    problems = []
    for case in _cases(folder):
        expected = case / "expected.json"
        if not expected.is_file():
            problems.append(_problem(where, f"{case.name}: no expected.json to prove it on; "
                                            "`verify --record` writes one from a run to read",
                                     code="MF0540"))
            continue
        request, payloads = harness.request_for(registry, folder, harness.files_of(case), None)
        got = _run(request, payloads)
        if got != json.loads(expected.read_text()):
            said = f"{case.name}: the report differs from expected.json: {json.dumps(got)[:300]}"
            problems.append(_problem(where, said, code="MF0540"))
    if not _cases(folder):
        problems.append(_problem(where, "no fixture case to prove it on", code="MF0540"))
    elif not any(_reads(case) for case in _cases(folder)):
        problems.append(_problem(where, "no case it reads: every expected report is unreadable, "
                                        "so nothing shows it reads its own files", code="MF0540"))
    decoys = 0
    for other in _formats(registry):
        if other.name == ref.id:
            continue
        for case in _cases(other):
            expected = case / "expected.json"
            if not expected.is_file() or "unreadable" in json.loads(expected.read_text()):
                continue  # a case that is not its format's file is no decoy
            decoys += 1
            request, payloads = harness.request_for(registry, folder, harness.files_of(case), [])
            if REFUSED not in (_run(request, payloads).get("unreadable") or ""):
                problems.append(_problem(where, f"decoy {other.name}/{case.name}: it reads "
                                                "another format's file as its own", code="MF0540"))
    if decoys == 0:
        problems.append(_problem(where, "no other format's file to refuse", code="MF0540"))
    return problems


def _code_measurer(ref: PieceRef, folder: Path, registry: Path) -> list[Problem]:
    where = str(folder / "piece" / "golden.yml")
    golden_file = folder / "piece" / "golden.yml"
    golden = (yaml_strict.load(golden_file) if golden_file.is_file() else None) or []
    if not golden:
        return [_problem(where, "no golden example: list {format, case, value} in "
                                "piece/golden.yml", code="MF0540")]
    measures = _declaration(folder)["measures"]
    problems = []
    if not isinstance(golden, list):
        return [_problem(where, "piece/golden.yml is a list of {format, case, value}",
                         code="MF0540")]
    for n, example in enumerate(golden, 1):
        if not isinstance(example, dict) or {"format", "case", "value"} - set(example):
            problems.append(_problem(where, f"example {n} needs format, case and value",
                                     code="MF0540"))
            continue
        fmt = registry / "measurers" / "formats" / example["format"]
        case = fmt / "piece" / "fixtures" / example["case"]
        if not case.is_dir():
            problems.append(_problem(where, f"{example['format']}/{example['case']}: no such "
                                            "case", code="MF0540"))
            continue
        request, payloads = harness.request_for(registry, fmt, harness.files_of(case), [])
        request = request.model_copy(update={"measures": [_ref(folder)]})
        fact = _run(request, payloads).get("facts", {}).get(measures, {})
        if fact.get("value") != example["value"]:
            got = fact.get("value", fact.get("undetermined", "nothing"))
            problems.append(_problem(where, f"{example['format']}/{example['case']}: gave "
                                            f"{got!r}, the example says {example['value']!r}",
                                     code="MF0540"))
    return problems


def _codec(ref: PieceRef, folder: Path, registry: Path) -> list[Problem]:
    where = str(folder)
    data = _declaration(folder)
    magic = [bytes.fromhex(m) for m in data.get("magic", [])]
    samples = [f for case in _cases(folder) for f in sorted(case.iterdir()) if f.is_file()]
    if not samples:
        return [_problem(where, "no sample to prove it on", code="MF0540")]
    problems = []
    for sample in samples:
        raw = sample.read_bytes()
        if magic and not any(raw.startswith(m) for m in magic):
            problems.append(_problem(where, f"{sample.name}: does not start with its magic",
                                     code="MF0540"))
            continue
        inner = next((sample.name.removesuffix(e) for e in data["extensions"]
                      if sample.name.endswith(e)), sample.name)
        fmt = next((f for f in _formats(registry)
                    if inner.endswith(tuple(_declaration(f)["extensions"]))), None)
        if fmt is None:
            problems.append(_problem(where, f"{sample.name}: no registry format reads "
                                            f"{inner!r}, so nothing shows it opens", code="MF0540"))
            continue
        request, payloads = harness.request_for(registry, fmt, [(sample.name, raw)], [])
        request = request.model_copy(update={"codec": _ref(folder)})
        report = _run(request, payloads)
        if report.get("unreadable"):
            problems.append(_problem(where, f"{sample.name}: did not open into a "
                                            f"{fmt.name}: {report['unreadable']}", code="MF0540"))
    return problems


def record_missing(ref: PieceRef, folder: Path,
                   registry: Path) -> tuple[list[str], list[Problem]]:
    """A format's fixture cases with no `expected.json` get one, from a run: never one that is
    there, and never a report of the sample refused. What it writes is a person's to read before
    it is a golden example: the paths written, and the samples the piece refused."""
    if ref.kind is not KindName.FORMAT:
        return [], []
    folder, registry = folder.resolve(), registry.resolve()  # the proof runs from elsewhere
    written: list[str] = []
    refused: list[Problem] = []
    for case in _cases(folder):
        expected = case / "expected.json"
        if expected.exists():
            continue
        request, payloads = harness.request_for(registry, folder, harness.files_of(case), None)
        report = _run(request, payloads)
        if report.get("unreadable"):
            refused.append(_problem(str(folder), f"{case.name}: the piece refused its own sample "
                                                 f"({report['unreadable']}); nothing recorded",
                                    code="MF0540"))
            continue
        expected.write_text(wire.Report.model_validate(report).to_json() + "\n")
        written.append(str(expected.relative_to(folder)))
    return written, refused


def prove_on(ref: PieceRef, folder: Path, registry: Path, label: str,
             data: bytes) -> list[Problem]:
    """A file that is not a fixture (a person's own, read where it lies, named only by `label`):
    a format must read it, a codec open it into a format the registry reads. Nothing is kept."""
    folder, registry = folder.resolve(), registry.resolve()
    declared = _declaration(folder)
    name = f"sample{declared['extensions'][0]}" if declared.get("extensions") else "sample"
    said = [_problem(str(folder), f"{label}: the piece did not read it", code="MF0540")]
    # **What the piece or the runner says about a person's file is never repeated**: a piece's
    # own error may quote the file. Only that it did not read it is said.
    if ref.kind is KindName.FORMAT:
        request, payloads = harness.request_for(registry, folder, [(name, data)], [])
        return said if _run(_head(request), payloads).get("unreadable") else []
    if ref.kind is KindName.CODEC:
        for fmt in _formats(registry):
            request, payloads = harness.request_for(registry, fmt, [(name, data)], [])
            request = _head(request.model_copy(update={"codec": _ref(folder)}))
            if not _run(request, payloads).get("unreadable"):
                return []
        return said
    return [_problem(str(folder), f"{label}: a {ref.kind.value} is proven on public samples "
                                  "only", code="MF0540")]


def _head(request: wire.Request) -> wire.Request:
    """A person's file is read from its start, as an upload's head is: not whole."""
    return request.model_copy(update={"files": [f.model_copy(update={"whole": False})
                                                for f in request.files]})


PROVERS = {KindName.FORMAT: _format, KindName.CODE_MEASURER: _code_measurer,
           KindName.CODEC: _codec}


def prove(ref: PieceRef, folder: Path, registry: Path) -> list[Problem]:
    """Every golden example of the piece at `folder` that does not hold, against `registry`'s
    other pieces; empty when they all do."""
    folder, registry = folder.resolve(), registry.resolve()  # the proof runs from elsewhere
    prover = PROVERS.get(ref.kind)
    if prover is None:
        return [_problem(str(folder), f"a {ref.kind.value} is not proven here yet", code="MF0540")]
    return prover(ref, folder, registry)
