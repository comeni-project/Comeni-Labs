"""The pegi3s Bioinformatics Docker Images Project as a catalogue source (#65), read from its
repository's `metadata/` folder, the same files pegi3s's own site and update checks read.

**pegi3s ships container images, not Nextflow modules** (#65's asymmetry): a tool's name, job,
version, image and the data it takes are stated, and are read; what it writes, its process and
its channels are not, and stay empty rather than guessed. Forging needs a module, so the forge
refuses a pegi3s tool (`SHIPS_MODULE`) until one can be generated.

What pegi3s states, and where it lands:
- `latest` → the tool version, and the image `pegi3s/<name>:<latest>`;
- `input_data_type` → the formats it reads, only where an entry names a format (`fastq1` is
  fastq; `input` and `config` name nothing and are dropped);
- its DIO categories (`dio.diaf`, names and parents from `dio.obo`) → keywords, which select
  topics through the same table as nf-core's;
- `status` other than *Usable* → a problem (`MF0534`), so the catalogue shows pegi3s's warning.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path

from mendel_forge.model import Problem, UpstreamModule, UpstreamTool
from mendel_forge.source import Snapshot, SourceUnavailable, checkout
from mendel_forge.topics import canonical, topics_of

NAME = "pegi3s"
URL = "https://github.com/pegi3s/dockerfiles.git"
CLONE = "pegi3s-dockerfiles"
METADATA = "metadata"

FORMATS = ("fastq", "fasta", "bam", "sam", "cram", "vcf", "bcf", "bed", "gff", "gtf", "newick",
           "nexus", "phylip", "pdb", "json", "tsv", "csv")
"""Formats an `input_data_type` entry may name. The first one found in it is the format; an
entry naming none says how the tool is called, not what it reads."""


class Pegi3sSource:
    name = NAME

    def __init__(self, url: str = URL) -> None:
        self.url = url

    def sync(self, cache: Path) -> Snapshot:
        repo = cache / CLONE
        commit = checkout(self.url, repo, METADATA)
        return Snapshot(source=NAME, commit=commit, root=repo)

    def modules(self, snapshot: Snapshot) -> Iterator[UpstreamModule]:
        folder = snapshot.root / METADATA
        try:
            tools = json.loads((folder / "metadata.json").read_text())
        except (OSError, ValueError) as error:
            raise SourceUnavailable(f"pegi3s metadata cannot be read: {error}") from error
        categories = _categories(folder)
        for tool in sorted(tools, key=lambda t: str(t.get("name", ""))):
            if tool.get("name"):
                yield _module(tool, categories.get(tool["name"], []))


def _module(tool: dict, categories: list[str]) -> UpstreamModule:
    name, latest = str(tool["name"]), tool.get("latest") or None
    keywords = ["pegi3s", "docker", *categories]
    status = tool.get("status") or "Usable"
    problems = [] if status == "Usable" else [
        Problem(code="MF0534", says=f"pegi3s marks this image {status}")]
    return UpstreamModule(
        source=NAME, path=name, name=name, description=tool.get("description") or None,
        keywords=keywords, tool_version=latest,
        containers=[f"pegi3s/{name}:{latest}" if latest else f"pegi3s/{name}"],
        tools=[UpstreamTool(name=name, homepage=tool.get("source_url") or None,
                            documentation=tool.get("manual_url") or None)],
        topics=topics_of(keywords, []), formats_in=_formats(tool.get("input_data_type") or []),
        problems=problems,
    )


def _formats(entries: list[str]) -> list[str]:
    found = set()
    for entry in entries:
        named = next((f for f in FORMATS if re.search(rf"(?<![a-z]){f}", entry.lower())), None)
        if named:
            found.add(named)
    return canonical(sorted(found))


def _categories(folder: Path) -> dict[str, list[str]]:
    """Each tool's DIO category names, its categories' parents included, lowercased."""
    names: dict[str, str] = {}
    parents: dict[str, list[str]] = {}
    term = None
    obo = folder / "dio.obo"
    for line in (obo.read_text().splitlines() if obo.is_file() else []):
        if line.startswith("id: "):
            term = line[4:].strip()
        elif line.startswith("name: ") and term:
            names[term] = line[6:].strip().lower()
        elif line.startswith("is_a: ") and term:
            parents.setdefault(term, []).append(line[6:].split("!")[0].strip())

    def lineage(start: str) -> list[str]:
        seen, stack = [], [start]
        while stack:
            current = stack.pop()
            if current not in seen:
                seen.append(current)
                stack.extend(parents.get(current, []))
        return [names[t] for t in seen if t in names]

    found: dict[str, list[str]] = {}
    diaf = folder / "dio.diaf"
    for line in (diaf.read_text().splitlines() if diaf.is_file() else []):
        term, _, tool = line.partition("\t")
        if tool.strip():
            for category in lineage(term.strip()):
                if category not in found.setdefault(tool.strip(), []):
                    found[tool.strip()].append(category)
    return found
