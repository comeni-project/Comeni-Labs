"""Every path Wiener serves reaches Wiener through nginx and Vite (audit 4, X20): its prefixes
were written by hand in three places, so a new Wiener route outside them would go to Mendel and
answer 404."""

import re

from support.api_routes import routes_of
from support.paths import ROOT

EXCEPTIONS = {"/api/health": "Wiener's own health is reached inside the network; /api/health "
                             "through the proxy is Mendel's"}


def _prefixes() -> set[str]:
    from wiener_api.main import create_app

    return {"/".join(path.split("/")[:3]) for path, _ in routes_of(create_app())}


def _nginx() -> set[str]:
    text = (ROOT / "ops/nginx/default.conf.template").read_text()
    return {m.group(1) for m in re.finditer(r"location (/api/[a-z-]+) \{[^}]*proxy_pass \$wiener",
                                            text)}


def _vite() -> set[str]:
    text = (ROOT / "frontend/vite.config.ts").read_text()
    return {m.group(1) for m in re.finditer(r'"(/api/[a-z-]+)": (\{ target: )?web\b', text)}


def test_every_wiener_prefix_is_routed_to_wiener():
    prefixes = _prefixes()
    assert "/api/runs" in prefixes
    wanted = prefixes - set(EXCEPTIONS)
    assert wanted
    assert sorted(wanted - _nginx()) == []
    assert sorted(wanted - _vite()) == []
