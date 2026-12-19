"""A download from the options chosen for it. It walks `OPTIONS` and knows none of them.

What belongs to no single option is made here: `params.json`, from every answer the options give,
and the README, from the files that ended up in the download and the sections they bring.
"""

import json
from collections.abc import Sequence
from dataclasses import asdict
from datetime import date

from comeni_core.artifact.pipeline import Pipeline
from comeni_core.zipstream import Entry
from mendel_compiler import docker_run, readme
from mendel_compiler.emit import entry_params
from pydantic import BaseModel

from mendel_api.services import bundle
from mendel_api.services import drafts as draft_service
from mendel_api.services.download.base import Context, DownloadOption, Subject
from mendel_api.services.download.options import OPTIONS


class DownloadRefused(ValueError):
    """The choices cannot be made into a download; the message says why."""


class DownloadOptionView(BaseModel):
    """One choice, as the menu draws it."""

    key: str
    label: str
    about: str
    default: bool
    requires: str | None
    notice: str
    detail: str
    bytes: int
    refused: str | None


def subject(draft_id: str) -> Subject:
    """The kept pipeline under this id. `KeyError` when nothing is kept."""
    text, pipeline, modules = bundle.kept(draft_id)
    try:
        name = draft_service.read(draft_id).name
    except KeyError:
        name = ""
    return Subject(draft_id, name, text, pipeline, modules, date.today())


def listing(subject: Subject) -> list[DownloadOptionView]:
    return [DownloadOptionView(key=o.key, label=o.label, about=o.about, default=o.default,
                               requires=o.requires, notice=o.notice, **asdict(o.offer(subject)))
            for o in OPTIONS]


def build(subject: Subject, keys: Sequence[str] | None) -> list[Entry]:
    """The download's files. `None` takes the options that are on by default."""
    chosen = _chosen(keys)
    for option in chosen:
        if (refused := option.offer(subject).refused) is not None:
            raise DownloadRefused(f"{option.label}: {refused}")
    answers = {param: at for o in chosen for param, at in o.answers(subject).items()}
    context = Context(answers, _needs(subject.pipeline, answers))
    entries = [entry for o in chosen for entry in o.entries(subject, context)]
    if answers:
        params = json.dumps(answers, indent=2, sort_keys=True) + "\n"
        entries.append(Entry(docker_run.PARAMS, params.encode()))
    names = {entry.name for entry in entries}
    if bundle.WORKFLOW in names:
        sections = [s for o in chosen if (s := o.readme(subject, context))]
        if answers:
            sections.append(_on_its_data(context))
        page = readme.render(subject.pipeline, files=names, sections=sections)
        entries.append(Entry("README.md", page.encode()))
    return entries


def _chosen(keys: Sequence[str] | None) -> list[DownloadOption]:
    wanted = {o.key for o in OPTIONS if o.default} if keys is None else set(keys)
    by_key = {o.key: o for o in OPTIONS}
    if unknown := sorted(wanted - set(by_key)):
        raise DownloadRefused(f"there is no download option {', '.join(unknown)}")
    chosen = [o for o in OPTIONS if o.key in wanted]
    for option in chosen:
        if option.requires is not None and option.requires not in wanted:
            raise DownloadRefused(f"{option.label} needs {by_key[option.requires].label} too")
    return chosen


def _needs(pipeline: Pipeline, answers: dict[str, str]) -> list[str]:
    optional = {name for channel in pipeline.channels if channel.optional
                for name in channel.params}
    return [name for name in entry_params(pipeline)
            if name not in answers and name not in optional]


def _on_its_data(context: Context) -> str:
    left = "".join(f" --{name} <{name}>" for name in context.needs)
    return ("## Run it with Nextflow on the data in this download\n\n```bash\n"
            f"nextflow run . -profile docker -params-file {docker_run.PARAMS}{left} "
            "--outdir results\n```\n\nRun it from this folder: the files are named from here.")
