"""Heads-ups: what a reader should check, most important first, each pointing to its section."""

from wiener_core.state import RunPhase

from comeni_report.facts import ReportFacts
from comeni_report.sections.base import Items, Numbering, SectionModel, Text, plural
from comeni_report.sections.choices import what_words
from comeni_report.wording import AI, IN_THE_RUN

STOPPED = {RunPhase.FAILED: "The run failed.", RunPhase.CANCELLED: "The run was stopped.",
           RunPhase.LOST: "The run stopped reporting."}

NOTHING = ("Nothing here needs checking: every choice was made by a rule, by your inputs, or by "
           "a person.")
"""Said, not left out (#619): an empty list would read as a page that forgot to look."""

NO_ABOUT = "Tool details were not recorded for this pipeline; build it again to include them."


def _tool(facts: ReportFacts, step: str) -> str:
    return next((s.tool for s in facts.steps if s.id == step), step)


class HeadsUp:
    key = "heads-up"
    heading = "Heads-ups"

    def build(self, facts: ReportFacts, numbers: Numbering) -> SectionModel:
        lines: list[str] = []
        ai = [d for d in facts.decisions if d.group == AI and not d.checked]
        if ai:
            line = f"{plural(len(ai), 'choice was', 'choices were')} made by the AI and not yet "
            line += "checked. See Our choices."
            if replaced := sum(1 for d in ai if d.overrode):
                which = plural(replaced, "of them replaces", "of them replace")
                line += f" {which} a rule's value."
            lines.append(line)
        if facts.questions:
            asked = ", ".join(facts.questions[:6])
            needs = plural(len(facts.questions), "choice still needs", "choices still need")
            lines.append(f"{needs} your decision: {asked}. See Our choices.")
        if facts.run is not None:
            if facts.run.phase in STOPPED:
                lines.append(f"{STOPPED[facts.run.phase]} See How the run went.")
            failed = sum(1 for row in facts.run.rows if row.failed)
            if failed:
                lines.append(f"{plural(failed, 'step', 'steps')} failed in the run. "
                             "See How the run went.")
        # A setting decided in the run reads its fact there; unmeasured before it is expected.
        for d in facts.decisions:
            if d.premise_note and d.group != IN_THE_RUN:
                line = (f"{_tool(facts, d.step)}, {what_words(d)}: rests on a fact that was "
                        f"{d.premise_note}.")
                if line not in lines:
                    lines.append(line)
        if not facts.has_about:
            lines.append(NO_ABOUT)
        elif facts.registry and facts.registry.signature not in ("verified", "not applicable"):
            lines.append("The registry release was not verified as signed: "
                         f"{facts.registry.signature}.")
        lines += [f"{tool}: its source could not be checked against its description."
                  for tool in facts.unverified]
        return SectionModel(key=self.key, heading=self.heading,
                            blocks=[Items(items=[[Text(text=line)]
                                                 for line in lines or [NOTHING]])])
