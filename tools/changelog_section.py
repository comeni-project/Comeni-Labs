#!/usr/bin/env python
"""Print one version's release notes from the changelog.

Comeni releases as one product version (decided 2026-12-03): the release workflow supplies the
version, and the notes are the whole body of `## [<version>]`, its `### <package>` headings
included, up to the next `## ` heading. A missing or empty section, and `Unreleased`, return
exit code 2; successful extraction prints the body to stdout. This does not parse arbitrary
Markdown or write files."""

import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).parent.parent


def section(changelog: pathlib.Path, version: str) -> str:
    """The body under `## [<version>]`, stripped. Raises `LookupError` when the heading is
    absent or the section is empty, because a release with empty notes looks finished."""
    lines = changelog.read_text().splitlines()
    heading = re.compile(rf"^##\s+\[{re.escape(version)}\]")
    starts = [i for i, line in enumerate(lines) if heading.match(line)]
    if not starts:
        raise LookupError(f"{changelog} has no `## [{version}]` heading")
    start = starts[0]
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    body = "\n".join(lines[start + 1:end]).strip()
    if not body:
        raise LookupError(
            f"{changelog} has an empty `## [{version}]` section. "
            "A release with empty notes looks finished; write the notes or do not tag."
        )
    return body


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("version", help="e.g. 0.0.1 — never `Unreleased`")
    parser.add_argument("--changelog", type=pathlib.Path, default=ROOT / "CHANGELOG.md")
    args = parser.parse_args()

    if args.version == "Unreleased":
        # A tag is never `Unreleased`, and shipping that section would publish the notes for
        # everything that has *not* been released.
        print("`Unreleased` is not a version; a release needs a version heading.", file=sys.stderr)
        return 2
    try:
        print(section(args.changelog, args.version))
    except LookupError as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
