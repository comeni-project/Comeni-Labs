"""Plain-text pieces the Markdown report is made of, shared by every block and cell."""

import re


def escape(text: str) -> str:
    """No raw HTML in the output: `<` and `>` as entities; newlines folded."""
    return re.sub(r"\s*\n\s*", " ", text.replace("<", "&lt;").replace(">", "&gt;"))


def row(cells: list[str]) -> str:
    """One Markdown table row, its pipes escaped."""
    return "| " + " | ".join(c.replace("|", r"\|") for c in cells) + " |"
