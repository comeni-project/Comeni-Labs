"""**No module branches on the input form** (#648, #649): its behaviour lives in one class per
form (`mendel_compiler.inputs`, `mendel_api.services.data.bindings`), chosen from a table. A
comparison anywhere else is the type-code smell coming back: the next form would need an `if`
in each place. Validation of the artifact itself is the one exception."""

import re

from support.paths import PACKAGES

COMPARES = re.compile(r"input_form\s+(is|==|!=)")
ALLOWED = {
    "comeni-core/src/comeni_core/artifact/pipeline.py",  # the artifact validates its own field
    "mendel-api/src/mendel_api/services/data/bindings.py",  # until #649
}


def test_nothing_outside_the_strategies_compares_the_input_form():
    sources = sorted(PACKAGES.glob("*/src/**/*.py"))
    assert sources
    found = [f"{path.relative_to(PACKAGES)}:{n}"
             for path in sources if str(path.relative_to(PACKAGES)) not in ALLOWED
             for n, line in enumerate(path.read_text().splitlines(), 1) if COMPARES.search(line)]
    assert found == []
