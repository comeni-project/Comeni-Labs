"""Mendel's background worker, composed (#660): `mendel-api`'s jobs, run with the agent composed
in, since a scan's rebuild and the forge's update check reach it (`arq
mendel_agent.worker.WorkerSettings`). The AI worker is `mendel_agent.ai_worker`."""

from mendel_api.worker import WorkerSettings as MendelWorkerSettings

from mendel_agent.compose import compose

compose()


class WorkerSettings(MendelWorkerSettings):
    """The same jobs, crons, queue and start-up: only the composition differs."""
