"""A module call is kept as a structure until it is written (audit 4, X16): every wrapper used
to re-split the rendered text at its top-level commas, which a bracket inside a string broke."""

from mendel_compiler import emit
from mendel_compiler.emit import Call


def test_a_bracket_in_a_string_keeps_the_arguments():
    call = Call("P", ('ch_a.map { error("(") }', "ch_b"))
    assert call.with_arg(0, "x").render() == "P(x, ch_b)"
    assert not hasattr(emit, "_split_args") and not hasattr(emit, "_split_first")


def test_a_call_with_no_arguments_still_wraps_its_first():
    """As the text version did: `P()` wrapped reads `P((…)…)`."""
    assert Call("P", ()).with_arg(0, "(x)").render() == "P((x))"
