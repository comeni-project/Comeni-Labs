"""C4 level 4, generated at build time: each component's public classes and functions."""

import sys
import textwrap

from support.paths import ROOT

sys.path.insert(0, str(ROOT / "tools"))

from archmodel.code import LIMIT, code_files  # noqa: E402
from archmodel.model import load_all  # noqa: E402


def _package(root, modules: dict[str, str], extra_names: int = 0):
    pkg = root / "packages" / "x"
    (pkg / "src").mkdir(parents=True)
    (pkg / "pyproject.toml").write_text("")
    (pkg / "architecture.yml").write_text(textwrap.dedent("""
        kind: library
        title: x
        description: A library.
        components:
          a:
            title: A
            description: The a part.
            modules: [x.a]
    """))
    for module, text in modules.items():
        path = pkg / "src" / (module.replace(".", "/") + ".py")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text))
    if extra_names:
        (pkg / "src" / "x" / "a" / "many.py").write_text(
            "\n".join(f"def f{i}():\n    pass\n" for i in range(extra_names)))
    return load_all(root)


SOURCE = '''
    """The a module."""

    class Router:
        """Finds a route."""

    def route(x):
        """Route one goal backward."""

    def _private():
        pass
'''


def test_public_names_become_code_elements(tmp_path):
    files = _package(tmp_path, {"x.__init__": "", "x.a.__init__": "", "x.a.core": SOURCE})
    text = code_files(files, tmp_path)["code/x.c4"]
    assert "extend comeni.lib.x.a {" in text
    assert "= code 'Router'" in text and "description 'Finds a route.'" in text
    assert "= code 'route'" in text
    assert "view code_comeni_lib_x_a of comeni.lib.x.a {" in text


def test_private_names_are_left_out(tmp_path):
    files = _package(tmp_path, {"x.__init__": "", "x.a.__init__": "", "x.a.core": SOURCE})
    assert "_private" not in code_files(files, tmp_path)["code/x.c4"]


def test_a_large_component_lists_modules(tmp_path):
    files = _package(tmp_path, {"x.__init__": "", "x.a.__init__": "", "x.a.core": SOURCE},
                     extra_names=LIMIT + 1)
    text = code_files(files, tmp_path)["code/x.c4"]
    assert "= code 'x.a.many'" in text and "= code 'f0'" not in text


def test_every_package_gets_a_code_file():
    out = code_files(load_all(ROOT), ROOT)
    assert len(out) == 14
    assert all(text.strip() for text in out.values())


OVERLOADED = '''
    from typing import overload

    @overload
    def pick(x: int) -> int: ...
    @overload
    def pick(x: str) -> str: ...
    def pick(x):
        """Pick one."""
'''


def test_an_overloaded_function_is_one_element(tmp_path):
    files = _package(tmp_path, {"x.__init__": "", "x.a.__init__": "", "x.a.core": OVERLOADED})
    text = code_files(files, tmp_path)["code/x.c4"]
    assert text.count("= code 'pick'") == 1


def test_ids_that_would_flatten_alike_stay_apart(tmp_path):
    files = _package(tmp_path, {"x.__init__": "", "x.a.__init__": "",
                                "x.a.b_c": "def d():\n    pass\n",
                                "x.a.b.__init__": "def c_d():\n    pass\n"})
    text = code_files(files, tmp_path)["code/x.c4"]
    import re

    ids = re.findall(r"^\s+(\w+) = code ", text, flags=re.M)
    assert ids and len(ids) == len(set(ids))


def test_code_elements_take_their_components_part_colour(tmp_path):
    files = _package(tmp_path, {"x.__init__": "", "x.a.__init__": "", "x.a.core": SOURCE})
    files["x"] = files["x"].model_copy(update={"part": "forge"})
    text = code_files(files, tmp_path)["code/x.c4"]
    elements = [line for line in text.splitlines() if "= code " in line]
    assert elements
    assert text.count("color forge") == len(elements)
