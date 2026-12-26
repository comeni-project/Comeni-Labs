"""Inspecting a sample: the right pieces, hard limits, and every failure an answer (spec §7-§8)."""

import gzip
import subprocess
import sys

from comeni_inspect import launch as launch_module
from mendel_api.services import inspect, registry
from support.paths import ROOT as REPOSITORY_ROOT

ROOT = REPOSITORY_ROOT

FIX = ROOT / "registry/measurers/formats/fastq/piece/fixtures"


def _files(case):
    return [
        (p.name, p.read_bytes())
        for p in sorted((FIX / case).iterdir())
        if p.name != "expected.json"
    ]


def test_a_gzipped_pair_is_measured():
    got = inspect.inspect_sample(_files("pair_150"), registry.stack())
    assert got.outcome == "measured" and got.type_id == "fastq.reads"
    facts = {f.measurement: f for f in got.facts}
    assert facts["paired"].value is True and facts["read_length"].value == 150
    assert facts["read_length"].pieces == ["fastq@1.1.0", "read_length@1.0.0"]
    assert facts["read_length"].evidence["records"] == 4000


def test_a_truncated_gzip_keeps_available_evidence_through_the_inspection_process():
    got = inspect.inspect_sample(_files("truncated_gzip"), registry.stack())
    assert got.outcome == "measured"
    fact = next(f for f in got.facts if f.measurement == "read_length")
    assert fact.evidence["records"] == 998
    assert fact.value is None and fact.undetermined == "only 998 reads"


def test_an_undetermined_fact_is_returned_with_its_reason():
    got = inspect.inspect_sample(_files("trimmed"), registry.stack())
    fact = next(f for f in got.facts if f.measurement == "read_length")
    assert fact.value is None and fact.undetermined.startswith("lengths vary")


def test_an_unknown_extension_has_no_inspector():
    got = inspect.inspect_sample([("reads.bam", b"BAM\x01")], registry.stack())
    assert got.outcome == "no_inspector" and "nothing reads" in got.reason


def test_files_of_two_kinds_have_no_inspector():
    got = inspect.inspect_sample([("a.fq", b"@r\nA\n+\nI\n"), ("b.bam", b"BAM")], registry.stack())
    assert got.outcome == "no_inspector"


def test_more_files_than_the_format_reads_are_unreadable_and_never_launched(monkeypatch):
    """Issue 224: a format's `files: 1..2` was never enforced, and `paired` read three-file rows
    as single files. Refused before a process is started."""
    launched = []
    monkeypatch.setattr(inspect, "launch", lambda *a: launched.append(a))
    three = [(f"s_{n}.fq", b"@r\nACGT\n+\nIIII\n") for n in (1, 2, 3)]
    got = inspect.inspect_sample(three, registry.stack())
    assert got.outcome == "unreadable" and "1 to 2 files" in got.reason
    assert launched == []


def test_fasta_named_fastq_is_unreadable_with_why():
    got = inspect.inspect_sample(_files("fasta_named_fastq"), registry.stack())
    assert got.outcome == "unreadable" and "does not start like" in got.reason


MARKER = "comeni-inspect-hang-test-7c1f"


def test_a_hang_is_unreadable_and_the_process_is_gone(monkeypatch):
    """Review focus 5: the runner left behind after a timeout is killed, never orphaned."""
    monkeypatch.setattr(inspect, "TIMEOUT_S", 0.5)
    monkeypatch.setattr(
        inspect,
        "_command",
        lambda: [sys.executable, "-c", f"import time; time.sleep(30)  # {MARKER}"],
    )
    got = inspect.inspect_sample(_files("few"), registry.stack())
    assert got.outcome == "unreadable" and got.reason == "took too long"
    left = subprocess.run(["pgrep", "-f", MARKER], capture_output=True, text=True).stdout
    assert left.strip() == "", f"the runner was left behind: {left}"


def test_a_crash_is_unreadable(monkeypatch):
    monkeypatch.setattr(inspect, "_command", lambda: [sys.executable, "-c", "raise SystemExit(3)"])
    got = inspect.inspect_sample(_files("few"), registry.stack())
    assert got.outcome == "unreadable" and "stopped" in got.reason


def test_a_report_nobody_can_read_is_unreadable(monkeypatch):
    monkeypatch.setattr(inspect, "_command", lambda: [sys.executable, "-c", "print('{not json')"])
    got = inspect.inspect_sample(_files("few"), registry.stack())
    assert got.outcome == "unreadable" and "could not be read" in got.reason


def test_a_bomb_is_unreadable():
    bomb = gzip.compress(b"@r\n" + b"A" * (64 * 2**20))
    got = inspect.inspect_sample([("b.fq.gz", bomb[: inspect.HEAD_BYTES])], registry.stack())
    assert got.outcome == "unreadable" and got.reason == "too large unpacked"


def test_unsigned_registry_code_never_runs(monkeypatch):
    """The test registry is a checkout nothing signed: under `require` none of its code runs."""
    from mendel_api.settings import settings

    monkeypatch.setattr(settings, "registry_signatures", "require")
    got = inspect.inspect_sample(_files("few"), registry.stack())
    assert got.outcome == "no_inspector"


def test_the_steps_taken_are_returned():
    got = inspect.inspect_sample(_files("pair_150"), registry.stack())
    assert got.steps[0] == "read the first 4 MB of 2 file(s)"
    assert "unpacked gzip" in got.steps and "confirmed FASTQ" in got.steps
    assert got.steps[-1].startswith("measured ")


def test_the_child_gets_no_secrets_and_no_preexec(monkeypatch):
    """Review of #134: the child ran with the API's whole environment (database URL, model keys,
    WIENER_API_TOKEN), and `preexec_fn` is unsafe from the thread pool the route calls it from."""
    seen = {}
    real = launch_module.subprocess.run

    def spy(command, **kwargs):
        seen.update(kwargs, command=command)
        return real(command, **kwargs)

    monkeypatch.setenv("WIENER_API_TOKEN", "secret-token")
    monkeypatch.setattr(launch_module.subprocess, "run", spy)
    got = inspect.inspect_sample(_files("few"), registry.stack())
    assert got.outcome == "measured"
    assert "preexec_fn" not in seen
    assert "WIENER_API_TOKEN" not in seen["env"] and set(seen["env"]) <= {"PATH", "LANG", "LC_ALL"}
    assert "--memory-bytes" in seen["command"]


# ── issue 226: the codec, where a piece runs, and where its code is ──────────────────────


def _pieces(tmp_path, codecs: dict[str, list[str]], runs: str = "server"):
    from comeni_core.declared.inspection import InspectionCatalogue

    layer = tmp_path / "layer"
    for cid, extensions in codecs.items():
        folder = layer / "measurers" / "codecs" / cid
        (folder / "piece").mkdir(parents=True)
        (folder / "codec.yml").write_text(
            f"declares: codec\nid: {cid}\nversion: 1.0.0\nextensions: {extensions}\n"
            f"entry: piece/{cid}.py\n"
        )
    folder = layer / "measurers" / "formats" / "tar"
    (folder / "piece").mkdir(parents=True)
    (folder / "format.yml").write_text(
        "declares: format\nid: tar\nversion: 1.0.0\nreads: [fastq.reads]\nextensions: [.tar, .fq]\n"
        f"record: sequence\nruns: {runs}\nentry: piece/tar.py\n"
    )
    return InspectionCatalogue.load(layer), layer


def test_the_longest_codec_extension_wins_across_codecs(tmp_path):
    pieces, _ = _pieces(tmp_path, {"gzip": [".gz"], "targz": [".tar.gz"]})
    codec, _ = inspect.match(["x.fq.tar.gz"], pieces)
    assert codec is not None and codec.id == "targz"


def test_a_format_that_runs_elsewhere_is_not_usable_here(tmp_path, monkeypatch):
    from mendel_api.services import measurers

    pieces, _ = _pieces(tmp_path, {}, runs="browser")
    origin = {key: 0 for key in pieces.origin}

    class Stack:
        inspection = pieces.model_copy(update={"origin": origin})

    assert measurers.usable_pieces(Stack()).formats == {}


def test_a_pieces_code_is_found_in_its_own_layer(tmp_path):
    """Not under `settings.registry_root`, which is wrong the day a second layer is trusted."""
    pieces, layer = _pieces(tmp_path, {})
    ref = inspect._ref("formats", pieces.formats["tar"])
    assert ref.path == str((layer / "measurers/formats/tar/piece/tar.py").resolve())


def test_inspections_run_at_most_a_few_at_once(monkeypatch):
    """Issue 226: each upload started a child of up to 512 MB, with no bound on how many."""
    import threading
    import time

    running, most = [0], [0]
    lock = threading.Lock()

    def slow(*args, **kwargs):
        with lock:
            running[0] += 1
            most[0] = max(most[0], running[0])
        time.sleep(0.2)
        with lock:
            running[0] -= 1
        raise OSError("not really started")

    monkeypatch.setattr(launch_module.subprocess, "run", slow)
    request = inspect.wire.Request.model_validate(
        {
            "format": {"id": "f", "version": "1.0.0", "path": "/x"},
            "codec": None,
            "measures": [],
            "files": [],
            "cap_bytes": 1,
        }
    )
    threads = [threading.Thread(target=inspect.launch, args=(request, [])) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert 1 <= most[0] <= inspect.AT_ONCE < 8


# ── a type the AI named claims a file (14.7.7) ─────────────────────────────────────────


def _usable():
    from mendel_api.services import measurers

    return measurers.usable_pieces(registry.stack())


def test_a_type_recorded_for_the_file_claims_it_when_no_extension_does():
    codec, formats = inspect.match(["reads.txt"], _usable(), claimed="fastq.reads")
    assert [f.id for f in formats] == ["fastq"] and codec is None


def test_a_gzipped_file_keeps_its_codec_when_claimed_by_type():
    codec, formats = inspect.match(["reads.txt.gz"], _usable(), claimed="fastq.reads")
    assert codec is not None and codec.id == "gzip" and [f.id for f in formats] == ["fastq"]


def test_without_a_claim_an_unknown_extension_is_claimed_by_nothing():
    assert inspect.match(["reads.txt"], _usable()) == (None, [])


def test_a_claimed_pair_is_measured_and_says_how_it_was_claimed():
    files = [(name.replace(".fq.gz", ".txt.gz"), data) for name, data in _files("pair_150")]
    got = inspect.inspect_sample(files, registry.stack(), claimed="fastq.reads")
    assert got.outcome == "measured"
    assert "claimed as fastq.reads, the type the AI named" in got.steps
