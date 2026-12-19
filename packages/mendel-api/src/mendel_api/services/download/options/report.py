"""The pipeline report, as a page or as text to paste."""

from typing import ClassVar, Literal

from comeni_core.zipstream import Entry
from mendel_compiler import readme

from mendel_api.services import bundle
from mendel_api.services.download.base import Context, DownloadOption, Subject


class ReportOption(DownloadOption):
    key = "report"
    label = "Report"
    about = "What it does, every choice and what to cite: a web page that prints to PDF"
    default = True
    filename: ClassVar[str] = readme.REPORT
    fmt: ClassVar[Literal["html", "md"]] = "html"

    def entries(self, subject: Subject, context: Context) -> list[Entry]:
        page = bundle.report_of(subject.text, subject.pipeline, name=subject.name,
                                made_on=subject.made_on, fmt=self.fmt)
        return [Entry(self.filename, page.encode())]


class MarkdownReportOption(ReportOption):
    key = "report_md"
    label = "Report as Markdown"
    about = "The same report as text, to paste or edit"
    default = False
    filename = "report.md"
    fmt = "md"
