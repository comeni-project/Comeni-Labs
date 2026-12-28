"""The worker that is allowed to call a provider, and the builder agent's engine tools.

**A separate process rather than a second function list, and the reason is starvation.** A model
call takes minutes; a gate or a sweep must not wait behind one on a shared concurrency budget.
Two queues means the slow thing cannot block the fast one, and it costs one container.

**Concurrency one by default.** A local Ollama serves one request at a time and a second
concurrent call makes both slower rather than either faster; a hosted provider has a rate limit
that a worker cannot see. `MENDEL_AI_MAX_JOBS` is there for the operator who knows their own
limit.
"""

from arq.connections import RedisSettings
from arq.worker import func
from mendel_api.jobs import AI_QUEUE
from mendel_api.services import proposals
from mendel_api.settings import settings

from mendel_agent import conversation
from mendel_agent.compose import compose

compose()


class AIWorkerSettings:
    """The AI lane. **Its function list is the allowlist of what may reach a provider.**

    Nothing here is shared with `WorkerSettings`: a job on both lists could be enqueued to
    either queue, and which one it landed on would depend on the caller rather than on what the
    job does. `test_ai_worker.py` holds the two lists disjoint.
    """

    # **Tried once**, like every Mendel job (audit 5): a turn run again starts from the person's
    # words while its first changes stay applied. After a restart, Retry is the person's.
    functions = [
        # The builder agent (#463): one turn per person's message. It crosses the
        # `builder_agent` door, and runs the engine's tools in-process between model calls
        # (resolve, compile), each inside this job's timeout.
        func(conversation.run_agent_turn, keep_result=0, max_tries=1),
        # Rule proposals (#462) cross the `rule_proposal` door: past decisions and study facts,
        # never sample data. No kept result, so the next Propose is not refused by this one.
        func(proposals.propose_rules, keep_result=0, max_tries=1),
    ]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    queue_name = AI_QUEUE
    max_jobs = settings.ai_max_jobs
    job_timeout = settings.ai_job_timeout_seconds
    """A hard ceiling on one job, in seconds; ARQ cancels the coroutine when it passes."""
