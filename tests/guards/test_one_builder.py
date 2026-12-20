"""A drawing becomes a pipeline in one place (audit 1).

The app saved its drawing of a pipeline and built it again, which lost what a drawing cannot hold.
The engine's build is what is saved now. A draft handed to the API as a drawing, with no
conversation, is the one thing still built from one, by `builds.from_drawing`, and only where a
draft's build is asked for.
"""

from support.paths import ROOT


def test_a_drawing_is_built_in_one_place():
    packages = ROOT / "packages"
    callers = sorted(path.relative_to(packages).as_posix()
                     for path in packages.glob("*/src/**/*.py")
                     if "from_drawing(" in path.read_text())
    assert callers == ["mendel-api/src/mendel_api/services/builds.py",
                       "mendel-api/src/mendel_api/services/drafts.py"]
    assert (packages / "mendel-api/src/mendel_api/services/drafts.py").read_text().count(
        "from_drawing(") == 1
