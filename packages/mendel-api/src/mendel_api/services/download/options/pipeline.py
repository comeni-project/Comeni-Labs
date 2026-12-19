"""The pipeline itself: what Nextflow runs, and the file that records it."""

from comeni_core.zipstream import Entry
from mendel_compiler.inputs import form_of

from mendel_api.services import bundle
from mendel_api.services.download.base import Context, DownloadOption, Subject


class PipelineOption(DownloadOption):
    key = "pipeline"
    label = "Pipeline"
    about = "Nextflow, the tool modules, pipeline.yml and a README"
    default = True

    def entries(self, subject: Subject, context: Context) -> list[Entry]:
        files = [*bundle.runnable(subject.text, subject.pipeline, subject.modules),
                 *form_of(subject.pipeline).template_files(subject.pipeline).items()]
        return [Entry(name, source.encode() if isinstance(source, str) else source)
                for name, source in files]
