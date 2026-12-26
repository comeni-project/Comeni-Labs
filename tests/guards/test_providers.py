"""What a model provider is and does is asked of its class (`comeni_core.settings.providers`)
and read by the browser from Mendel (audit 4, X15): the probe, setup and the settings action
each compared a provider's id, and the browser kept its own preset table."""

import re

from support.paths import ROOT

OWNER = ROOT / "packages/comeni-core/src/comeni_core/settings/providers.py"
PYTHON = re.compile(r"""provider["']?\)?\s*(==|!=|\bin\b)\s*[("'{]""")
BROWSER = re.compile(r"""\.provider\s*[!=]==\s*["']|provider\??\.id\s*[!=]==\s*["']""")


def test_no_module_compares_a_provider_id():
    paths = [p for p in sorted((ROOT / "packages").glob("*/src/**/*.py")) if p != OWNER]
    assert len(paths) > 100
    found = [f"{p.relative_to(ROOT)}:{n}" for p in paths
             for n, line in enumerate(p.read_text().splitlines(), 1) if PYTHON.search(line)]
    assert found == []


def test_the_browser_compares_no_provider_id():
    paths = [p for p in sorted((ROOT / "frontend/src").rglob("*.ts*"))
             if "/api/" not in str(p) and ".test." not in p.name]
    assert len(paths) > 100
    found = [f"{p.relative_to(ROOT)}:{n}" for p in paths
             for n, line in enumerate(p.read_text().splitlines(), 1) if BROWSER.search(line)]
    assert found == []
