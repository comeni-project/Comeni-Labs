"""`comeni-forge`: draft and check a registry piece from the command line (forge plan for #524).
A thin shell over `service`, the facade the MCP tools and the forge's agent use too.

Exit 0 when clean, 1 when the piece has problems, 2 when the command is refused.
"""

import argparse
import json
import sys
from abc import ABC, abstractmethod
from collections.abc import Mapping
from pathlib import Path
from typing import ClassVar

from mendel_forge.pieces.files import Sample
from mendel_forge.pieces.kinds import KindName
from mendel_forge.proposals.draft import Refused
from mendel_forge.workshop import service


def _list(text: str | None) -> list[str]:
    return [t for t in (text or "").replace(",", " ").split() if t]


class CliShape(ABC):
    """How `comeni-forge new <kind>` turns its command line into the kind's spec (audit 4,
    X15). The flags are shared on `new`; each kind reads its own."""

    kind: ClassVar[KindName]

    def spec_from(self, args) -> dict:
        return {"id": args.id, "version": args.version, **self.fields(args)}

    @abstractmethod
    def fields(self, args) -> dict:
        """The kind's own spec fields, from its flags."""


class CodecShape(CliShape):
    kind = KindName.CODEC

    def fields(self, args):
        return {"extensions": _list(args.extensions), "magic": _list(args.magic)}


class FormatShape(CliShape):
    kind = KindName.FORMAT

    def fields(self, args):
        return {"reads": _list(args.reads), "extensions": _list(args.extensions),
                "record": args.record}


class CodeMeasurerShape(CliShape):
    kind = KindName.CODE_MEASURER

    def fields(self, args):
        return {"measures": args.measures, "by": "code", "record": args.record,
                "runs": ["server"]}


CLI_SHAPES: Mapping[KindName, CliShape] = {
    s.kind: s for s in (CodecShape(), FormatShape(), CodeMeasurerShape())}
"""Every kind a person can scaffold here; a tool is made from upstream, not from a spec."""


def _spec(args) -> dict:
    return CLI_SHAPES[KindName(args.kind)].spec_from(args)


class _Usage(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    """A usage error is a refusal like any other: JSON under `--json`, exit 2."""

    def error(self, message: str):
        raise _Usage(message)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="comeni-forge", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    kinds = commands.add_parser("kinds", help="the kinds of piece and their spec fields")
    kinds.add_argument("--json", action="store_true")
    new = commands.add_parser("new", help="scaffold a piece from a spec and real samples")
    new.add_argument("kind", choices=sorted(k.value for k in CLI_SHAPES))
    new.add_argument("--id", required=True)
    new.add_argument("--version", default="0.1.0")
    new.add_argument("--extensions")
    new.add_argument("--magic")
    new.add_argument("--reads")
    new.add_argument("--record", choices=["sequence", "contig"])
    new.add_argument("--measures")
    new.add_argument("--sample", action="append", default=[], type=Path,
                     help="a real file the piece is drafted from and proven on")
    new.add_argument("--dest", type=Path, help="the folder to write into (default: its id)")
    new.add_argument("--diff", action="store_true",
                     help="when the folder holds files, show what would change; writes nothing")
    new.add_argument("--json", action="store_true")
    propose = commands.add_parser("propose", help="open a forge proposal from a piece's folder")
    propose.add_argument("folder", type=Path)
    propose.add_argument("--to", required=True, help="Comeni's address: http://localhost:8000")
    propose.add_argument("--json", action="store_true")
    for name, text in (("verify", "check a piece, then prove it on its golden examples"),
                       ("chains", "the registry's pieces it connects to")):
        sub = commands.add_parser(name, help=text)
        sub.add_argument("folder", type=Path)
        sub.add_argument("--registry", type=Path, default=Path("registry"))
        sub.add_argument("--json", action="store_true")
        if name == "verify":
            sub.add_argument("--strict", action="store_true",
                             help="a slot not yet written is a problem too")
            sub.add_argument("--record", action="store_true",
                             help="give a format's fixture case with no expected.json one, from "
                                  "a run, to read")
    return parser


def _post(url: str, body: dict) -> dict:
    """POST `body` as JSON; the answer, or `OSError` with Comeni's words."""
    import urllib.error
    import urllib.request

    request = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:  # noqa: S310 — a URL given
            return json.loads(answer.read())
    except urllib.error.HTTPError as error:
        raise OSError(error.read().decode(errors="replace")[:500]) from None


def _say(args, data, text: str) -> None:
    print(json.dumps(data, indent=1) if args.json else text)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = _parser().parse_args(argv)
    except _Usage as error:
        message = f"{error}: see comeni-forge --help"
        print(json.dumps({"refused": message}) if "--json" in argv else message,
              file=sys.stdout if "--json" in argv else sys.stderr)
        return 2
    try:
        if args.command == "kinds":
            found = [k.model_dump() for k in service.kinds()]
            _say(args, found, "\n".join(f"{k['name']}: {', '.join(k['fields'])}"
                                        for k in found))
            return 0
        if args.command == "new":
            samples = [Sample(name=p.name, data=p.read_bytes(), origin="public")
                       for p in args.sample]
            made = service.new(args.kind, _spec(args), samples, args.dest or Path(args.id),
                               base=Path.cwd(), diff=args.diff)
            _say(args, made.model_dump(), made.diff or "\n".join(
                [f"wrote {made.ref}:", *made.paths, "", "to write:", *made.todos]))
            return 0
        if args.command == "propose":
            opened = _post(f"{args.to.rstrip('/')}/api/forge/proposals",
                           service.proposal_body(args.folder))
            _say(args, opened, f"opened {opened.get('id')}: review it in the forge")
            return 0
        if args.command == "verify":
            result = service.verify(args.folder, args.registry, strict=args.strict,
                                    record=args.record)
            _say(args, result.model_dump(), "\n".join(
                [*(f"{p.code} {p.where}: {p.says}\n  fix: " + p.fix.replace("\n", "\n       ")
                   for p in result.problems),
                 *(f"todo {t}" for t in result.todos),
                 "proven" if result.proven else "not proven yet"]))
            return 1 if result.problems else 0
        found = service.chains(args.folder, args.registry)
        _say(args, {"chains": found}, "\n".join(found) or "nothing connects to it yet")
        return 0
    except (Refused, OSError) as error:
        _say(args, {"refused": str(error)}, str(error))
        return 2


if __name__ == "__main__":
    sys.exit(main())
