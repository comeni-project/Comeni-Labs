"""Old conversations as events (step 2 of the agent rework): one turn's blocks, converted once.

Written against the blocks' stored JSON rather than today's models: a migration reads what was
written, never what the code now says. Tool results come back thin (the old blocks kept a label
and a refusal, never the view), which is enough for the screen and for the model's history: a
result older than three turns is a stub anyway.
"""

_ENDED = {"limit": "limit", "refusal": "failed"}


def events_of_turn(*, role: str, seq: int, text: str, blocks: list[dict]) -> list[dict]:
    if role == "person":
        console = next((b for b in blocks if b.get("kind") == "console"), None)
        extra = ({"console": {"run": console.get("run", ""), "console": console.get("console", ""),
                              "shell": console.get("shell", "")}} if console else {})
        return [{"kind": "said", "turn": seq, "text": text, "mentions": [], "extra": extra}]
    out: list[dict] = []
    for block in blocks:
        kind = block.get("kind")
        if kind == "message" and block.get("text"):
            out.append({"kind": "text", "turn": seq, "text": block["text"]})
        elif kind == "tool":
            note = {k: block[k] for k in ("label", "node") if block.get(k)}
            ok = bool(block.get("ok")) and not block.get("running")
            out.append({"kind": "tool_call", "turn": seq, "call_id": block.get("id", ""),
                        "name": block.get("name", ""), "arguments": {}, "note": note})
            out.append({"kind": "tool_result", "turn": seq, "call_id": block.get("id", ""),
                        "name": block.get("name", ""), "ok": ok, "view": None,
                        "refusal": None if ok else (block.get("summary") or "MI0220"),
                        "note": note})
        elif kind == "ask":
            out.append({"kind": "card", "turn": seq, "card": "question", "body": {
                "kind": "asked", "id": block.get("question_id", ""),
                "question": block.get("question", ""), "shape": block.get("shape", ""),
                "options": list(block.get("options") or []), "unit": block.get("unit") or "",
                "type_id": block.get("type_id")}})
        elif kind == "command":
            out.append({"kind": "card", "turn": seq, "card": "command", "body": {
                "kind": "command", "command": block.get("command", ""),
                "read_only": bool(block.get("read_only")), "because": block.get("because", "")}})
        elif kind == "notice":
            out.append({"kind": "turn_end", "turn": seq,
                        "reason": _ENDED.get(block.get("notice", ""), "failed"),
                        "code": block.get("code"), "text": block.get("text", "")})
    return out
