"""The AI worker's jobs: tried once, like every Mendel job (audit 5, item 2)."""

from mendel_agent.ai_worker import AIWorkerSettings


def test_the_ai_jobs_are_tried_once():
    """A retried turn starts again from the person's words while its first changes stay
    applied, so a worker restart must not run it a second time; Retry is the person's."""
    assert AIWorkerSettings.functions
    assert all(job.max_tries == 1 for job in AIWorkerSettings.functions)
