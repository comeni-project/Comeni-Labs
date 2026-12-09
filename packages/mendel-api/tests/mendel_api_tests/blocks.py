"""The old screen's blocks, read from a turn's events, for the tests written against them."""


def blocks_of(turn_events: list[dict]) -> list[dict]:
    """One turn's events as the old screen's blocks: a reading aid for the loop tests, whose
    assertions were written against blocks (#463) and still say what they meant."""
    out: list[dict] = []
    results = {e["call_id"]: e for e in turn_events if e["kind"] == "tool_result"}
    for index, e in enumerate(turn_events):
        turn = e["turn"]
        if e["kind"] == "text":
            later = turn_events[index + 1:]
            narration = any(x["kind"] == "tool_call" for x in later)
            out.append({"id": f"say-{turn}-{e['seq']}", "kind": "message", "text": e["text"],
                        "narration": narration})
        elif e["kind"] == "tool_call":
            note = e.get("note") or {}
            done = results.get(e["call_id"])
            line = {"id": f"tool-{turn}-{e['seq']}", "kind": "tool", "name": e["name"]}
            if done is None:
                line |= {"ok": True, "running": True, "label": note.get("doing")
                         or note.get("label") or e["name"]}
            else:
                line |= {"ok": done["ok"], "label": note.get("label") or e["name"]}
                if done.get("refusal"):
                    line["summary"] = done["refusal"]
                if (done.get("note") or {}).get("node"):
                    line["node"] = done["note"]["node"]
            out.append(line)
        elif e["kind"] == "card" and e["card"] == "question":
            body = e["body"]
            out.append({"id": f"ask-{turn}", "kind": "ask", "question_id": body.get("id", ""),
                        "question": body.get("question", ""), "shape": body.get("shape", ""),
                        "options": body.get("options", []), "unit": body.get("unit", ""),
                        "type_id": body.get("type_id")})
        elif e["kind"] == "card" and e["card"] == "command":
            body = e["body"]
            out.append({"id": f"command-{turn}-{e['seq']}", "kind": "command",
                        "command": body.get("command", ""),
                        "read_only": body.get("read_only", False),
                        "because": body.get("because", "")})
        elif e["kind"] == "turn_end" and e["reason"] in ("failed", "limit", "stopped"):
            notice = {"failed": "refusal", "limit": "limit", "stopped": "limit"}[e["reason"]]
            block = {"id": f"{'failed' if notice == 'refusal' else 'limit'}-{turn}",
                     "kind": "notice", "notice": notice, "text": e.get("text") or _ENDED_TEXT[
                         e["reason"]]}
            if e.get("code"):
                block["code"] = e["code"]
            out.append(block)
    return out


_ENDED_TEXT = {
    "failed": "Something went wrong. Try again.",
    "limit": "I stopped here: this took more steps than one turn allows. Tell me to go on, or "
             "ask me something.",
    "stopped": "Stopped.",
}
