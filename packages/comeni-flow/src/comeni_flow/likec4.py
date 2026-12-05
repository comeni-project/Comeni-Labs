"""A flow as part of the LikeC4 architecture model: its elements, its arrows and its view.

Each actor is an element kind declared in `architecture/specification.c4`: who acts is the
colour. A tier is a tag (`#tier12`, `#tier3`, `#tier4`). Anything designed but not built is
`#planned`. An arrow forward is kind `next`, drawn solid; an arrow back to an earlier step,
or a retry, is kind `back`, drawn faint, so the main path reads first. Pure: it returns text,
in declaration order, and the same flow gives the same text.
"""

from comeni_flow.protocol import Border, Edge, Protocol


def quote(text: str) -> str:
    """A LikeC4 single-quoted string."""
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _tags(*tags: str) -> str:
    present = [t for t in tags if t]
    return f" {{ {' '.join(present)} }}" if present else ""


def to_likec4(protocol: Protocol, parent: str) -> str:
    """The flow nested under `parent` (an element id), its arrows, and one view of it."""
    fid = protocol.slug.replace("-", "_")
    root = f"{parent}.{fid}"
    stage_of = {n.id: n.stage for n in protocol.nodes}
    order = {n.id: i for i, n in enumerate(protocol.nodes)}

    lines = ["model {", f"  extend {parent} {{", f"    {fid} = flow {quote(protocol.title)} {{"]
    for stage in protocol.stages:
        lines.append(f"      {stage.id} = stage {quote(stage.title)} {{")
        for node in protocol.nodes:
            if node.stage != stage.id:
                continue
            tier = "" if node.border is Border.NONE else f"#{node.border.value}"
            tags = _tags(tier, "" if node.built else "#planned")
            lines.append(f"        {node.id} = {node.actor.value} {quote(node.label)}{tags}")
        lines.append("      }")
    lines += ["    }", "  }", ""]

    def path(node_id: str) -> str:
        return f"{root}.{stage_of[node_id]}.{node_id}"

    def arrow(edge: Edge) -> str:
        back = edge.returns or order[edge.target] < order[edge.source]
        label = edge.label or edge.case or ""
        title = f" {quote(label)}" if label else ""
        tags = _tags("" if edge.built else "#planned")
        kind = "-[back]->" if back else "-[next]->"
        return f"  {path(edge.source)} {kind} {path(edge.target)}{title}{tags}"

    lines += [arrow(e) for e in protocol.edges]
    lines += [
        "}",
        "",
        "views {",
        f"  view {fid} of {root} {{",
        f"    title {quote(protocol.title)}",
        f"    include {root}.**",
        "    autoLayout TopBottom",
        "  }",
        "}",
    ]
    return "\n".join(lines) + "\n"
