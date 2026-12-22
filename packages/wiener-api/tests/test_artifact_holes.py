"""Wiener reads an artifact's pipeline through one loader (audit 4, X17): a second `_pipeline`
further down the module replaced the first without a word."""

import ast
from pathlib import Path

from wiener_api.services import artifacts


def test_the_pipeline_is_loaded_in_one_place():
    source = Path(artifacts.__file__).read_text()
    loaders = [n for n in ast.parse(source).body
               if isinstance(n, ast.FunctionDef) and n.name == "_pipeline"]
    assert len(loaders) == 1
    assert source.count("Pipeline.model_validate(") == 1
