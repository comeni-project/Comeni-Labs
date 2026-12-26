"""Data that has broken something, or would: one set, so every test of samples and files meets all
of it (audits 2 and 3, 2026-12-20)."""

NAMES = (
    "S1",
    "s1",  # the same name to a Mac or to Windows
    "S10",  # starts with another sample's name
    "my sample",
    "patient's",
    'say "hi"',
    "S1$(id -u)",  # ran as a command
    "`reboot`",
    "a;b&c|d",
    "a/b",
    "a_b",  # what "a/b" becomes when its slash is replaced
    "..",
    "-rf",
    "análise_ß",
    "S1#2",  # what a repeated name is numbered as
    "new\nline",
)
"""Sample names, every one of which a folder or a sample sheet can hold."""

SAME_FILE_NAME = {"wt": "wt/reads_R1.fastq.gz", "ko": "ko/reads_R1.fastq.gz"}
"""Two samples whose files share a name: on AWS, Azure and SSH one was read for both."""
