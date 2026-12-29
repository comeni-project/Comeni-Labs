"""Declare the ``mendel`` argument parser and its command-specific options."""

import argparse
from pathlib import Path

from mendel_compiler.gates import Gate


def parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mendel")
    parser.add_argument(
        "command",
        choices=[
            "build",
            "publish",
            "upgrade",
            "emit",
            "explain",
            "docs",
            "conformance",
            "lint",
            "manifest",
            "questions",
        ],
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=None,
        help=(
            "a diagnostic code for `explain`, a starter for `build`, or a pipeline.yml for "
            "`emit`, `upgrade`, `publish` and `questions`"
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "`upgrade` only: report what would move and write nothing. This is `verify` — "
            "a separate verb comparing digests would answer a strictly weaker question, "
            "and two answers to 'is this still what it says it is' is how they disagree."
        ),
    )
    # Not `required=True`: `mendel explain MD0104` writes nothing and loads nothing, so
    # demanding an output directory for it would be argparse describing the wrong verb.
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--gate", type=Gate, default=None)
    parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "`upgrade` only: write into a --out directory that already holds a *different* "
            "pipeline.yml, replacing it. Refused without this, because that directory is "
            "another pipeline's evidence."
        ),
    )
    parser.add_argument(
        "--in-place",
        action="store_true",
        help=(
            "`docs` only: write each tool's page as README.md in that tool's own folder, "
            "in the one layer given."
        ),
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help=(
            "`docs` only: write nothing and exit 1 if any page disagrees with the data. "
            "A check that repaired what it measured could never fail twice."
        ),
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help=(
            "`questions` only: print the open questions as JSON (key, kind, step, subject, "
            "what, why_open, choices) instead of lines"
        ),
    )
    parser.add_argument(
        "--tag", default=None,
        help="`manifest` only: the registry release's tag the manifest is for (#661)")
    parser.add_argument(
        "--commit", default=None,
        help="`manifest` only: the commit that tag names")
    parser.add_argument(
        "--registry",
        type=Path,
        action="append",
        default=None,
        help=(
            "a registry layer — a directory of files that each carry a `declares:` line; "
            "repeat to stack overlays, later layers win"
        ),
    )
    return parser
