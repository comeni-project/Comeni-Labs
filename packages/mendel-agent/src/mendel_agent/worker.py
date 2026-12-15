"""Mendel's background worker, composed (#660): `mendel-api`'s jobs, run with the agent composed
in, since a scan's rebuild and the forge's update check reach it (`arq
mendel_agent.worker.WorkerSettings`). The AI worker is `mendel_agent.ai_worker`.

**The same class, not a subclass.** arq reads a settings class's own `__dict__`
(`arq.worker.get_kwargs`), so a subclass would start with no jobs; only the composition differs.
"""

from mendel_api.worker import WorkerSettings

from mendel_agent.compose import compose

__all__ = ["WorkerSettings"]

compose()
