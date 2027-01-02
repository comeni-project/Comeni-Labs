"""**One reader opens the forge's GitHub token** (onboarding part 4):
`publishing_access.read_token`.

The token moved from the worker's environment into Settings, kept encrypted. Anything else that
opens it (`installation().get(PUBLISHING_TOKEN)`) would be a second place a write credential is
held in memory, and a second place it could be logged. Others ask `token_set()` or `check()`.
"""

import re

from support.paths import ROOT

OPENS = re.compile(r"get\(\s*(?:catalogue\.)?PUBLISHING_TOKEN\b")
READER = ROOT / "packages/mendel-api/src/mendel_api/services/publishing_access.py"


def test_only_the_publisher_opens_the_forge_token():
    sources = [p for p in (ROOT / "packages").glob("*/src/**/*.py")]
    assert len(sources) > 100
    opening = sorted(str(p.relative_to(ROOT)) for p in sources if OPENS.search(p.read_text()))
    assert opening == [str(READER.relative_to(ROOT))]
