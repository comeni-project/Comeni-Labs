#!/usr/bin/env python
"""Create a demo draft through the running Mendel API.

Open the starter as a pipeline file, by name, unless a draft of that name exists. Keep the draft
as an artifact by default; --no-keep skips that write, and --fresh opens a new one anyway.

Fake-run options also upload a kept bundle to Wiener and replay simulated events through
Wiener's own fold, inside its container. They require local kept draft files and do not launch
Nextflow. Use a demo stack."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import sys
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STARTER = ROOT / "examples" / "rnaseq.yml"


class Api:
    def __init__(self, base: str, timeout: float) -> None:
        self.base = base.rstrip("/")
        self.timeout = timeout

    def request(self, method: str, path: str, body: object | None = None) -> Any:
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = Request(
            f"{self.base}/{path.lstrip('/')}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urlopen(req, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
        except HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"{method} {req.full_url} failed with HTTP {error.code}: {detail}"
            ) from error
        except URLError as error:
            raise RuntimeError(f"{method} {req.full_url} failed: {error.reason}") from error
        return json.loads(raw) if raw else None

    def upload(self, bundle: bytes, name: str, analysis: str = "") -> dict[str, Any]:
        """A pipeline, saying what sent it: an analysis when there is one, else a hand upload."""
        boundary = "----comeni-demo-seed"
        sender = {"sent_by": "analysis", "analysis": analysis} if analysis else {}
        fields = {"name": name, **sender}
        body = (
            (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="bundle"; filename="pipeline.zip"\r\n'
                "Content-Type: application/zip\r\n\r\n"
            ).encode()
            + bundle
            + b"\r\n"
            + "".join(
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'
                for key, value in fields.items()
            ).encode()
            + f"--{boundary}--\r\n".encode()
        )
        req = Request(
            f"{self.base}/artifacts",
            data=body,
            headers={
                "Accept": "application/json",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
            method="POST",
        )
        try:
            with urlopen(req, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError) as error:
            detail = (
                error.read().decode("utf-8", errors="replace")
                if isinstance(error, HTTPError)
                else error.reason
            )
            raise RuntimeError(f"POST {req.full_url} failed: {detail}") from error


def read_starter(path: Path) -> str:
    """The starter's text, refused before anything is sent when it is not a starter."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise RuntimeError(f"starter file does not exist: {path}") from error
    loaded = yaml.safe_load(text)
    if not isinstance(loaded, dict) or "intent" not in loaded:
        raise RuntimeError(f"not a starter (`intent:` and `facts:`): {path}")
    return text


def existing_draft(api: Api, name: str) -> str | None:
    page = api.request("GET", "/pipeline/drafts")
    for row in page.get("drafts", []):
        if row.get("name") == name:
            return row.get("id")
    return None


def pipeline_of(api: Api, draft_id: str) -> dict[str, Any]:
    """The kept pipeline as its file has it: its `steps` and `channels`."""
    artifact = api.request("GET", f"/pipeline/drafts/{draft_id}/artifact")
    return yaml.safe_load(artifact["text"]) or {}


def bundle_of(draft_id: str) -> bytes:
    root = ROOT / ".run" / "drafts" / draft_id
    if not (root / "pipeline.yml").is_file():
        raise RuntimeError(f"kept draft has no pipeline.yml: {root}")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(root).as_posix())
    return buffer.getvalue()


DEMO_SAMPLES = ("sample_01", "sample_02", "sample_03")


def per_sample_steps(steps: list[dict[str, Any]], channels: list[dict[str, Any]]) -> set[str]:
    """The steps that run once per sample: those reading a sample-grain channel, or a per-sample
    step's output without gathering it."""
    sample_channels = {c["name"] for c in channels if c.get("grain") == "sample"}
    found: set[str] = set()
    for step in steps:  # a pipeline's steps come in the order they run
        for port in step.get("inputs") or []:
            source = (port.get("source") or "").split(".")[0]
            if (port.get("channel") in sample_channels
                    or (source in found and not port.get("gather"))):
                found.add(step["id"])
    return found


def _after(step: dict[str, Any]) -> set[str]:
    """The steps this one reads from."""
    return {(port.get("source") or "").split(".")[0]
            for port in step.get("inputs") or [] if port.get("source")}


def _schedule(tasks: list[dict[str, Any]], steps: list[dict[str, Any]], cores: int,
              memory: int, fail_at: int | None, clock: int) -> None:
    """Give each task a `start` and `end`, as a place with `cores` and `memory` runs them: a task
    starts once the steps it reads from are done and there is room for it. A failed task's
    dependents never start."""
    after = {s["id"]: _after(s) for s in steps}
    pending, running, failed = list(tasks), [], set()
    while pending or running:
        done = {t["step"] for t in tasks} - {t["step"] for t in pending + running}
        pending = [t for t in pending if not after[t["step"]] & failed]
        for t in [t for t in pending if after[t["step"]] <= done]:
            if (sum(r["cpus"] for r in running) + t["cpus"] <= cores
                    and sum(r["memory"] for r in running) + t["memory"] <= memory):
                t["start"], t["end"] = clock, clock + t["ms"]
                running.append(t)
                pending.remove(t)
        if not running:
            return
        first = min(running, key=lambda r: r["end"])
        clock = first["end"]
        running.remove(first)
        if first["n"] == fail_at:
            failed.add(first["step"])


def _trace(t: dict[str, Any], run_number: int, failed: bool) -> dict[str, Any]:
    """A finished task as Nextflow's trace reports it; its peak memory under what it asked."""
    n = t["n"]
    return {
        "task_id": n, "process": t["process"], "name": f"{t['process']} ({t['tag'] or 'demo'})",
        "status": "FAILED" if failed else "COMPLETED", "exit": 1 if failed else 0, "attempt": 1,
        "submit_ms": t["start"] - 12_000, "start_ms": t["start"], "complete_ms": t["end"],
        "duration_ms": t["end"] - t["start"] + 12_000, "realtime_ms": t["end"] - t["start"],
        "cpus": t["cpus"], "memory_bytes": t["memory"],
        "peak_rss_bytes": int(t["memory"] * (0.3 + ((n * 13) % 50) / 100)),
        "pct_cpu": 42.5 + ((n * 19 + run_number * 11) % 53),
        "read_bytes": (40 + n * 35) * 1024**2, "write_bytes": (18 + n * 21) * 1024**2,
        "hash": f"demo/{n:06x}", "tag": t["tag"],
    }


def demo_runs(draft_id: str, artifact_id: str, steps: list[dict[str, Any]],
              channels: list[dict[str, Any]] | None = None, running: bool = False,
              samples: tuple[str, ...] = DEMO_SAMPLES, cores: int = 20,
              memory_gb: int = 32) -> dict[str, Any]:
    """The demo runs as their events, in the shape `wiener_api.demo.DemoRuns` reads: four
    finished runs (the last failed), or one still going. **Whole runs**: every step runs, once per
    sample where it reads per sample, each starting when the steps it reads from are done and the
    place has the cores and memory for it (a list scheduler). Wiener folds the events into the
    runs' state, as it does a real run's; nothing here says a phase or a task's status directly.

    The running one has no Nextflow behind it, so after half an hour of silence the worker
    gives up on it and it reads *lost*, which is the truth about it."""
    now = datetime.now(UTC).replace(microsecond=0)
    # A step with no id is named by its process, so its dependents and tasks can refer to it.
    steps = [{**step, "id": step.get("id") or step.get("process", "STEP").lower()}
             for step in steps]
    per_sample = per_sample_steps(steps, channels or [])
    runs = []
    specs = ((5, False),) if running else tuple(enumerate((False, False, False, True), start=1))
    for run_number, failed in specs:
        run_id = hashlib.sha256(f"comeni-demo:{draft_id}:{run_number}".encode()).hexdigest()[:32]
        started = (now - timedelta(minutes=9) if running
                   else now - timedelta(days=run_number - 1, hours=run_number))
        base_ms = int(started.timestamp() * 1000)
        # One task per sample for a per-sample step, else one; each sized from its step.
        tasks = []
        for index, step in enumerate(steps):
            process = step.get("process", step.get("id", "STEP"))
            for tag in (samples if step["id"] in per_sample else (None,)):
                n = len(tasks) + 1
                size = (index + run_number) % 5
                tasks.append({"n": n, "step": step["id"], "process": process, "tag": tag,
                              "cpus": (2, 4, 8, 6, 12)[size],
                              "memory": (4, 8, 16, 8, 24)[size] * 1024**3,
                              "ms": 240_000 + ((n * 37 + run_number * 11) % 9) * 20_000})
        # The failed run fails late, so most of it ran: its last task in a short pipeline, else the
        # one before, which stops what reads from it.
        fail_at = (tasks[-1] if len(tasks) < 4 else tasks[-2])["n"] if failed else None
        _schedule(tasks, steps, cores, memory_gb * 1024**3, fail_at, base_ms + 12_000)
        events: list[dict[str, Any]] = [{"kind": "started", "at_ms": base_ms}]
        now_ms = int(now.timestamp() * 1000)
        scheduled = [t for t in tasks if "start" in t]
        for t in scheduled:
            if running and t["start"] > now_ms:
                continue
            trace = _trace(t, run_number, failed=t["n"] == fail_at)
            unfinished = {"exit": None, "complete_ms": None, "duration_ms": None,
                          "realtime_ms": None}
            events.append({"kind": "process_submitted", "at_ms": t["start"] - 12_000,
                           "trace": {**trace, **unfinished, "status": "SUBMITTED",
                                     "start_ms": None}})
            events.append({"kind": "process_started", "at_ms": t["start"],
                           "trace": {**trace, **unfinished, "status": "RUNNING"}})
            if not (running and t["end"] > now_ms):
                events.append({"kind": "process_completed", "at_ms": t["end"], "trace": trace})
        if not running:
            last = max(e["at_ms"] for e in events)
            ok = [t for t in scheduled if t["n"] != fail_at]
            events.append({"kind": "completed", "at_ms": last + 60_000, "manifest": {
                "success": not failed, "exit_status": 1 if failed else 0,
                "succeeded": len(ok), "failed": int(failed), "cached": 0,
                "ignored": 0, "report": "demo failure" if failed else None}})
        runs.append({
            "run_id": run_id, "artifact_id": artifact_id, "name": f"rnaseq-demo-{run_number}",
            "submitted_at_ms": base_ms,
            # Each event at the time it describes, in that order: the run lasts as its tasks did.
            "events": [{**event, "run_id": run_id, "seq": seq} for seq, event in
                       enumerate(sorted(events, key=lambda e: e["at_ms"]))]})
    return {"runs": runs}


def seed_fake_runs(
    api: Api, draft_id: str, name: str, steps: list[dict[str, Any]], running: bool = False,
    channels: list[dict[str, Any]] | None = None,
) -> list[str]:
    """Demo runs, replayed through Wiener's own fold (`python -m wiener_api.demo`) in its
    container. Wiener has no public "fake run" route on purpose."""
    existing = api.request("GET", "/runs?limit=200")
    if any(row.get("name") == name for row in existing.get("runs", [])):
        return []
    # Sent with its analysis (#536), so its runs are this analysis's, not every analysis's that
    # was built from the same example.
    artifact = api.upload(bundle_of(draft_id), name, draft_id)
    runs = demo_runs(draft_id, artifact["artifact_id"], steps, channels, running)
    result = subprocess.run(
        ["docker", "compose", "exec", "-T", "wiener-api", "python", "-m", "wiener_api.demo"],
        input=json.dumps(runs).encode(), capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError("could not seed fake Wiener runs: "
                           + result.stderr.decode(errors="replace")[-300:])
    return [run["run_id"] for run in runs["runs"]]


def seed(args: argparse.Namespace) -> dict[str, str | None]:
    api = Api(args.api, args.timeout)
    text = read_starter(args.starter)
    draft_id = None if args.fresh else existing_draft(api, args.name)
    if draft_id is None:
        # The engine builds the starter. A starter never matches its build exactly, so the
        # answer says `kept: false` with the differences; that is expected, not a failure.
        opened = api.request("POST", "/pipeline/drafts/import",
                             {"text": text, "name": args.name})
        draft_id = opened["draft_id"]
        action = "created"
    else:
        action = "found"

    kept = None
    if args.keep:
        kept = api.request("POST", f"/pipeline/drafts/{draft_id}/keep")

    wants_runs = getattr(args, "fake_runs", False) or getattr(args, "fake_running", False)
    pipeline = pipeline_of(api, draft_id) if wants_runs else {}
    fake_runs = (
        seed_fake_runs(
            Api(args.wiener, args.timeout),
            draft_id,
            args.running_name if args.fake_running else args.name,
            pipeline.get("steps") or [],
            running=args.fake_running,
            channels=pipeline.get("channels") or [],
        )
        if getattr(args, "fake_runs", False) or getattr(args, "fake_running", False)
        else []
    )

    query = urlencode({"draft": draft_id})
    return {
        "action": action,
        "draft_id": draft_id,
        "builder_url": f"{args.web.rstrip('/')}/build?{query}",
        "home_url": f"{args.web.rstrip('/')}/",
        "artifact": kept["path"] if kept else None,
        "fake_runs": fake_runs,
    }


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--api", default="http://localhost:8000/api", help="Mendel API base URL")
    ap.add_argument("--wiener", default="http://localhost/api", help="Wiener API base URL")
    ap.add_argument("--web", default="http://localhost:5173", help="website base URL")
    ap.add_argument("--starter", type=Path, default=DEFAULT_STARTER,
                    help="starter YAML (intent and facts) to seed")
    ap.add_argument("--name", default="RNA-seq demo", help="pipeline name shown on the home page")
    ap.add_argument(
        "--fresh",
        action="store_true",
        help="create a new draft even when a draft with --name already exists",
    )
    ap.add_argument(
        "--no-keep",
        dest="keep",
        action="store_false",
        help="only create the editable draft; do not write pipeline.yml",
    )
    ap.add_argument("--timeout", type=float, default=20.0, help="HTTP timeout in seconds")
    ap.add_argument("--fake-runs", action="store_true", help="also seed four completed demo runs")
    ap.add_argument("--fake-running", action="store_true", help="also seed one running demo run")
    ap.add_argument(
        "--running-name", default="RNA-seq demo (running)", help="name for the live demo run"
    )
    ap.set_defaults(keep=True)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        result = seed(args)
    except RuntimeError as error:
        print(error, file=sys.stderr)
        return 2

    print(f"{result['action']} demo draft {result['draft_id']}")
    if result["artifact"]:
        print(f"kept artifact: {result['artifact']}")
    if result["fake_runs"]:
        print(f"fake runs: {len(result['fake_runs'])} (open /runs to browse them)")
    print(f"home:    {result['home_url']}")
    print(f"builder: {result['builder_url']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
