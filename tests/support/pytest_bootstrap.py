"""Select isolated databases before pytest imports application settings or test modules.

Loaded through pyproject.toml for repository and package-only test runs. Explicit
MENDEL_TEST_DATABASE_URL and WIENER_TEST_DATABASE_URL support other isolated servers.
"""

import os

import pytest

from support.databases import configure

configure(os.environ)

# A test module importing litellm directly would load a developer's `.env` at collection; this is
# what `comeni_ai` sets for every process that imports it (#602).
os.environ.setdefault("LITELLM_MODE", "PRODUCTION")


def nextflow_skip_fails(reason: str, env) -> bool:
    """Whether a skip for want of Nextflow is a failure here: where `COMENI_REQUIRE_NEXTFLOW=1`,
    as CI sets it, so a lane that loses its Nextflow install fails instead of skipping the
    behaviour tests (audit 5)."""
    return env.get("COMENI_REQUIRE_NEXTFLOW") == "1" and "nextflow" in reason.lower()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    report = (yield).get_result()
    if report.skipped and isinstance(report.longrepr, tuple):
        reason = str(report.longrepr[2])
        if nextflow_skip_fails(reason, os.environ):
            report.outcome = "failed"
            report.longrepr = f"COMENI_REQUIRE_NEXTFLOW=1, and this test skipped: {reason}"
