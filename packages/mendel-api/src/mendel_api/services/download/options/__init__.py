"""Every choice in a download, in the order the menu shows them."""

from mendel_api.services.download.base import DownloadOption
from mendel_api.services.download.options.data import ReferencesOption, SamplesOption
from mendel_api.services.download.options.docker import DockerOption
from mendel_api.services.download.options.pipeline import PipelineOption
from mendel_api.services.download.options.report import MarkdownReportOption, ReportOption

OPTIONS: tuple[DownloadOption, ...] = (
    PipelineOption(),
    DockerOption(),
    SamplesOption(),
    ReferencesOption(),
    ReportOption(),
    MarkdownReportOption(),
)
