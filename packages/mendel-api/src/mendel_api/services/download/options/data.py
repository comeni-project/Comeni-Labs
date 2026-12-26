"""The analysis's data, when the person asks for it to travel with the pipeline."""

from abc import abstractmethod
from pathlib import Path
from typing import ClassVar

from comeni_core.zipstream import Entry

from mendel_api.services.data import portable
from mendel_api.services.data.portable import Carried
from mendel_api.services.download.base import Context, DownloadOption, Offer, Subject


def _counted(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


class DataOption(DownloadOption):
    """Files from the data folders, placed in the download by `portable`."""

    requires = "pipeline"
    noun: ClassVar[str]

    @abstractmethod
    def place(self, subject: Subject) -> Carried:
        """The files, and the inputs they answer."""

    def offer(self, subject: Subject) -> Offer:
        placed = self.place(subject)
        if placed.refused is not None:
            return Offer(refused=placed.refused)
        files = [e.source for e in placed.entries if isinstance(e.source, Path)]
        return Offer(detail=f"{_counted(placed.count, self.noun)}, {_counted(len(files), 'file')}",
                     bytes=sum(f.stat().st_size for f in files))

    def answers(self, subject: Subject) -> dict[str, str]:
        return self.place(subject).answers

    def entries(self, subject: Subject, context: Context) -> list[Entry]:
        return self.place(subject).entries


class SamplesOption(DataOption):
    key = "samples"
    label = "Samples"
    about = "Your sample files and the samplesheet that names them"
    notice = ("Includes your sample names and files. Share it only with people who may have "
              "them.")
    noun = "sample"

    def place(self, subject: Subject) -> Carried:
        return portable.samples(subject.pipeline, subject.bound, subject.roots)

    def readme(self, subject: Subject, context: Context) -> str:
        return ("## The samples in this download\n\n"
                "`data/samples` holds the sample files and `data/samplesheet.csv` the sample "
                "names.\nShare this folder only with people who may have them.")


class ReferencesOption(DataOption):
    key = "references"
    label = "References"
    about = "The genome, annotation and other files the whole study shares"
    noun = "reference"

    def place(self, subject: Subject) -> Carried:
        return portable.references(subject.pipeline, subject.bound, subject.roots)
