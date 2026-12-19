"""The wrapper for somebody who has only Docker."""

from comeni_core.zipstream import Entry
from mendel_compiler import docker_run

from mendel_api.services.download.base import Context, DownloadOption, Subject


class DockerOption(DownloadOption):
    key = "docker"
    label = "Run with only Docker"
    about = "Adds run.sh; no Nextflow or Java needed"
    default = True
    requires = "pipeline"

    def entries(self, subject: Subject, context: Context) -> list[Entry]:
        script = docker_run.render(subject.pipeline, needs=context.needs,
                                   bundled=bool(context.answers))
        return [Entry(docker_run.FILENAME, script.encode(), executable=True)]

    def readme(self, subject: Subject, context: Context) -> str:
        return docker_run.readme(subject.pipeline, needs=context.needs,
                                 bundled=bool(context.answers))
