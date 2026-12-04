"""What a container runs, read from its entry surface: the routers, mounts and jobs it registers."""

import sys
import textwrap

from support.paths import ROOT

sys.path.insert(0, str(ROOT / "tools"))

from archmodel.entries import runs, surface  # noqa: E402
from archmodel.model import load_all  # noqa: E402


def _write(root, module, text=""):
    path = root / "packages" / "x" / "src" / (module.replace(".", "/") + ".py")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text))


def _fixture(root):
    (root / "packages" / "x").mkdir(parents=True, exist_ok=True)
    (root / "packages" / "x" / "pyproject.toml").write_text("")
    for module in ["x.__init__", "x.routes.__init__", "x.routes.a", "x.routes.b", "x.mcp",
                   "x.services.__init__", "x.services.gates", "x.services.retention", "x.cli"]:
        _write(root, module)
    _write(root, "x.main", """
        from fastapi import FastAPI
        from x.routes import a as a_routes
        from x.routes.b import router as b_router

        def create_app():
            from x import mcp as served
            app = FastAPI()
            app.include_router(a_routes.router, prefix="/api")
            app.include_router(b_router)
            mcp_app = served.app()
            app.mount("/api/mcp", mcp_app)
            return app

        app = create_app()
    """)
    _write(root, "x.worker", """
        from arq import cron
        from arq.worker import func
        from x import main
        from x.services import retention

        async def job(ctx):
            from x.services import gates as gate_service
            await gate_service.run()

        async def warm(ctx):
            main._warm()

        class WorkerSettings:
            functions = [func(job, timeout=1), retention.sweep]
            cron_jobs = [cron(retention.sweep_daily, hour=4)]
            on_startup = warm
    """)


def test_a_fastapi_app_runs_its_routers_and_mounts(tmp_path):
    _fixture(tmp_path)
    assert surface("x.main:app", tmp_path) == {"x.main", "x.routes.a", "x.routes.b", "x.mcp"}


def test_an_arq_worker_runs_its_jobs_and_crons(tmp_path):
    _fixture(tmp_path)
    found = surface("x.worker:WorkerSettings", tmp_path)
    assert "x.services.retention" in found
    assert "x.main" not in found, "a helper imported for start-up is not a job"


def test_a_job_defined_in_the_worker_reaches_its_local_import(tmp_path):
    _fixture(tmp_path)
    assert "x.services.gates" in surface("x.worker:WorkerSettings", tmp_path)


def test_a_plain_entry_is_its_module(tmp_path):
    _fixture(tmp_path)
    assert surface("x.cli:main", tmp_path) == {"x.cli"}


def test_a_frontend_entry_is_its_path(tmp_path):
    assert surface("frontend/src/main.tsx", tmp_path) == {"frontend/src/main.tsx"}


# The real repository: the cases the C4 audit found
# (docs/notes/research/2026-12-03-architecture-c4-audit.md).

def test_the_worker_does_not_run_the_web_routes():
    found = surface("mendel_api.worker:WorkerSettings", ROOT)
    assert "mendel_api.services.gates" in found
    assert not any(m.startswith("mendel_api.routes") for m in found)


def test_the_intake_and_the_api_are_told_apart():
    intake = surface("wiener_api.routes.ingest:create_ingest_app", ROOT)
    assert intake == {"wiener_api.routes.ingest"}
    assert "wiener_api.routes.ingest" not in surface("wiener_api.main:create_app", ROOT)
    assert "wiener_api.routes.runs" in surface("wiener_api.main:create_app", ROOT)


def test_the_api_runs_mcp_and_its_routers():
    found = surface("mendel_api.main:app", ROOT)
    assert "mendel_api.agent.mcp" in found
    assert {"mendel_api.routes.data", "mendel_api.routes.forge"} <= found


def test_the_ai_worker_runs_the_agent_loop():
    assert "mendel_api.agent.loop" in surface("mendel_api.ai_worker:AIWorkerSettings", ROOT)


def test_every_running_container_runs_a_component():
    found = runs(load_all(ROOT), ROOT)
    assert len(found) >= 12, sorted(found)
    assert all(found.values()), [c for c, v in found.items() if not v]
    assert "comeni.app.mendel_api.gates" in found["comeni.mendel.worker"]
    assert "comeni.app.mendel_api.gates" not in found["comeni.mendel.api"]
