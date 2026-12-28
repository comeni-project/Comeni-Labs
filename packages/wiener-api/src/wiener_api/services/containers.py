"""A run's task containers, found and stopped when its head can no longer stop them.

Nextflow starts each step's container through the host's Docker and mounts the step's own folder,
which lies inside the run's work folder (`launcher.work_dir`). A head process that dies with its
worker's container leaves those running. This finds them by that mount: no label, so the emitted
`docker.runOptions` stay the pipeline's. Steps that run elsewhere (AWS, Azure, a cluster) are not
on this host and are not touched.
"""

import logging
import subprocess
from pathlib import Path

log = logging.getLogger(__name__)


def _docker(*args: str) -> str:
    """The Docker CLI, the seam a test stands in for."""
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=True,
                          timeout=60).stdout


def stop_for(run_id: str) -> int:
    """Stop the containers with a mount inside this run's work folder. How many."""
    from wiener_api.services.launcher import work_dir

    root = Path(work_dir(run_id))
    try:
        ids = _docker("ps", "-q").split()
        if not ids:
            return 0
        listed = _docker("inspect", "--format", "{{.Id}} {{range .Mounts}}{{.Source}} {{end}}",
                         *ids)
        mine = [line.split()[0] for line in listed.splitlines() if line.strip()
                and any(Path(source).is_relative_to(root) for source in line.split()[1:])]
        if mine:
            _docker("stop", *mine)
        return len(mine)
    except (OSError, subprocess.SubprocessError) as error:
        log.warning("run %s: its task containers could not be stopped: %s", run_id, error)
        return 0
