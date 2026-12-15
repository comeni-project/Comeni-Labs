"""One writer for every change to intent and facts (Part I.0 spec §5.1).

The person's click or edit, the chat model's reply and a stage's own handler all arrive as a
`DecisionChange` and are written here, through `services.decisions`, so there is one path and
one set of checks: an undeclared type, tool or parameter is refused with `MI0204`, a value a
measurement refuses with `MI0208`, and nothing is written for either."""

from comeni_core.diagnostics import coded
from comeni_core.goal.asked import InputState, Site
from mendel_authoring.decisions import ActorKind, FactOrigin, InputDecision
from mendel_authoring.payloads import DecisionChange, source_of

from mendel_api.db import session_scope
from mendel_api.models import PipelineDraft
from mendel_api.services import decisions, registry


def _revision(draft_id: str) -> int:
    with session_scope() as db:
        return db.get(PipelineDraft, draft_id).decision_revision


def _type(stack, type_id: str) -> None:
    if type_id not in registry.builder_types(stack):
        raise ValueError(coded("MI0204", f"{type_id} is not a type this registry declares"))


def _tool(stack, contract: str) -> None:
    try:
        stack.registry.get(contract)
    except (KeyError, ValueError) as refused:
        raise ValueError(
            coded("MI0204", f"{contract} is not a tool this registry declares")
        ) from refused


def _parameter(stack, name: str) -> None:
    if not any(name == p.name for c in stack.registry.all() for p in c.params):
        raise ValueError(coded("MI0204", f"no step declares a setting called {name}"))


def _measurement(stack, subject: str, value) -> None:
    try:
        stack.measurements.get(subject)
        if value is not None:
            stack.measurements.check(subject, value)
    except (ValueError, KeyError, TypeError) as refused:
        raise ValueError(coded("MI0208", f"that answer does not fit {subject}")) from refused


def _role(stack, role: str) -> None:
    if not any(role in c.roles for c in stack.registry.all()):
        raise ValueError(coded("MI0204", f"no step fills a role called {role}"))


def _port(stack, consumer: str, port: str) -> None:
    _tool(stack, consumer)
    if not any(p.name == port for p in stack.registry.get(consumer).consumes):
        raise ValueError(coded("MI0204", f"{consumer} reads nothing called {port}"))


def _optional_port(stack, contract: str, port: str) -> None:
    """Only an input the tool can run without can be switched (#460)."""
    _port(stack, contract, port)
    if port not in stack.registry.get(contract).optional_ports():
        raise ValueError(coded("MI0204", f"{contract}'s {port} is required, so it is not "
                               "switched on or off"))


def _on_parts(stack, contract: str) -> None:
    """Only a tool that can run on parts of a sample is kept whole (#466)."""
    _tool(stack, contract)
    if not any(p.parts for p in stack.registry.get(contract).consumes):
        raise ValueError(coded("MI0204", f"{contract} never runs on parts of a sample, so it is "
                               "not kept whole"))


def check(change: DecisionChange) -> None:
    """Refuse what names something undeclared, before anything moves (`MI0204`, `MI0208`)."""
    stack = registry.stack()
    kind, subject = change.kind, change.subject
    if kind == "measurement":
        _measurement(stack, subject, None if change.retract else change.value)
    elif kind in ("want", "require", "pin", "producer"):
        _type(stack, subject)
        if kind == "pin" and not change.retract:
            _tool(stack, str(change.value))
    elif kind == "parameter":
        _parameter(stack, subject)
    elif kind == "role":
        _role(stack, subject)
    elif kind == "exclude":
        _type(stack, subject)
        _tool(stack, str(change.value))
    elif kind == "source":
        _port(stack, *source_of(subject))
        if not change.retract:
            _tool(stack, str(change.value))
    elif kind == "optional_input":
        _optional_port(stack, *source_of(subject))
        if not change.retract and change.value not in {s.value for s in InputState}:
            raise ValueError(coded("MI0204", f"{change.value!r} is not off, optional or required"))
    elif kind == "whole":
        _on_parts(stack, subject)


def retracts_something(draft_id: str, change: DecisionChange) -> bool:
    """Whether a retraction has anything to retract (review I5): one that does not is no change,
    and the waiting question is left exactly as it was."""
    current = decisions.read(draft_id)
    subject = change.subject
    if change.kind == "measurement":
        return any(f.subject == subject and f.origin is not FactOrigin.OPEN
                   for f in current.facts)
    if change.kind == "input":
        return any((i.key == subject or i.type_id == subject)
                   and (i.present or i.origin is not FactOrigin.OPEN) for i in current.inputs)
    if change.kind in ("want", "require"):
        return any(w.type_id == subject and w.present for w in current.wants)
    if change.kind in ("pin", "producer"):
        return any(p.site.type_id == subject and p.contract for p in current.producers)
    if change.kind == "parameter":
        return any(p.name == subject and p.value is not None for p in current.parameters)
    if change.kind == "role":
        return any(r.role == subject and r.absent for r in current.roles)
    if change.kind == "exclude":
        return any(e.site == _site(change) and e.contract == change.value and e.excluded
                   for e in current.exclusions)
    if change.kind == "source":
        consumer, port = source_of(subject)
        return any((s.consumer, s.port) == (consumer, port) and s.producer
                   for s in current.sources)
    if change.kind == "optional_input":
        contract, port = source_of(subject)
        return any((c.contract, c.port) == (contract, port) and c.state
                   for c in current.optional_inputs)
    if change.kind == "whole":
        return any(w.contract == subject and w.whole for w in current.wholes)
    if change.kind == "asked":
        key = " ".join(subject.split()).casefold()
        return any(" ".join(a.phrase.split()).casefold() == key
                   for a in decisions.read_asked(draft_id))
    return True


def _site(change: DecisionChange) -> Site:
    return Site(type_id=change.subject, states=frozenset(change.states))


def _apply_input(draft_id: str, change: DecisionChange, stack, *, said, heard) -> bool:
    """Apply an input answer; whether it wrote a decision."""
    current = decisions.read(draft_id)
    old = next(
        (i for i in current.inputs if i.key == change.subject or i.type_id == change.subject),
        None,
    )
    type_id = old.type_id if old else change.subject
    _type(stack, type_id)
    if change.retract:
        if old is None or (not old.present and old.origin is FactOrigin.OPEN):
            return False
        if old.present and old.origin is FactOrigin.MEASURED:
            # An input the data has (#511) is not a logged decision: withdrawing it is saying so.
            decisions.set_input(draft_id, old.model_copy(update={"present": False,
                                                                "origin": FactOrigin.PERSON_SAID}),
                                **said)
        elif old.present:
            decisions.withdraw_input(draft_id, old.key, who=said["who"])
        else:
            # *I don't have one*, forgotten (review I5): nobody knows again.
            decisions.set_input(
                draft_id,
                old.model_copy(update={"present": False, "origin": FactOrigin.OPEN}),
                **said,
            )
        return True
    if change.value is not None and type(change.value) is not bool:
        raise ValueError(coded("MI0208", "an input answer must say whether you have it"))
    decisions.set_input(
        draft_id,
        InputDecision(
            key=old.key if old else type_id,
            type_id=type_id,
            name=old.name if old else None,
            states=list(change.states) or (old.states if old else []),
            # **`None` is *unknown*, not *have it*** — the correction's meaning since
            # Part F: `True` held, `False` not held, `None` nobody knows.
            present=change.value is True,
            origin=FactOrigin.OPEN if change.value is None else FactOrigin.PERSON_SAID,
            units=old.units if old else False,
            table=old.table if old else False,
        ),
        **said,
        **heard,
    )
    return True


def apply(draft_id: str, change: DecisionChange, *, who: str) -> bool:
    """Write one change; whether the decisions moved. Retracting what is not there is no
    change (Review Focus 5 of plan A)."""
    stack = registry.stack()
    before = _revision(draft_id)
    said = {
        "who": who,
        "actor_kind": ActorKind(change.actor),
    }
    heard = {"heard": change.heard, "heard_seq": change.heard_seq}
    kind, subject = change.kind, change.subject

    if kind == "measurement":
        _measurement(stack, subject, None if change.retract else change.value)
        current = {f.subject: f for f in decisions.read(draft_id).facts}
        data = current.get(subject)
        if (said["actor_kind"] is ActorKind.MODEL and not change.retract and data is not None
                and data.origin is FactOrigin.MEASURED and data.value != change.value):
            raise ValueError(coded(
                "MI0228", f"the data measured {subject} as {data.value}; the AI may not set it "
                f"to {change.value}. Only the person can say the measurement is wrong."))
        if change.retract and current.get(subject) is None:
            return False
        decisions.set_fact(
            draft_id,
            subject,
            None if change.retract else change.value,
            **said,
            **({} if change.retract else heard),
        )
    elif kind == "input":
        if not _apply_input(draft_id, change, stack, said=said, heard=heard):
            return False
    elif kind == "want":
        _type(stack, subject)
        if change.retract:
            return decisions.retract_want(draft_id, subject, **said) is not None
        decisions.set_want(draft_id, subject, **said, **heard)
    elif kind == "require":
        _type(stack, subject)
        unknown = [s for s in change.states if s not in stack.vocabulary.types[subject]]
        if unknown:
            raise ValueError(coded("MI0204", f"{subject} declares no state {unknown[0]}"))
        decisions.require_states(
            draft_id, subject, [] if change.retract else change.states, **said, **heard
        )
    elif kind in ("pin", "producer"):
        _type(stack, subject)
        site = Site(type_id=subject, states=frozenset(change.states))
        pinned = {
            (p.site.type_id, p.site.states): p.contract for p in decisions.read(draft_id).producers
        }
        if change.retract or kind == "producer":
            if pinned.get((subject, frozenset(change.states))) is None:
                return False
            decisions.release_producer(draft_id, site, **said)
        else:
            _tool(stack, str(change.value))
            decisions.pin_producer(draft_id, site, str(change.value), **said, **heard,
                                   because=change.because)
    elif kind == "parameter":
        _parameter(stack, subject)
        if change.retract:
            current = {p.name: p.value for p in decisions.read(draft_id).parameters}
            if current.get(subject) is None:
                return False
            decisions.release_parameter(draft_id, subject, **said)
        else:
            decisions.set_parameter(draft_id, subject, change.value, **said, **heard,
                                    because=change.because)
    elif kind == "asked":
        if change.retract:
            return decisions.retract_asked(draft_id, subject, **said) is not None
        decisions.set_asked(draft_id, subject, **said, **heard)
    elif kind in ("role", "exclude", "source", "optional_input", "whole"):
        check(change)
        if change.retract:
            if not retracts_something(draft_id, change):
                return False
            family = {"role": "role", "exclude": "exclusion", "source": "source",
                      "optional_input": "optional_input", "whole": "whole"}[kind]
            key = (decisions.exclusion_key(_site(change), change.value) if kind == "exclude"
                   else subject)
            decisions.release_intent(draft_id, family, key, **said)
        elif kind == "role":
            decisions.switch_off_role(draft_id, subject, **said)
        elif kind == "exclude":
            decisions.exclude_producer(draft_id, _site(change), str(change.value), **said)
        elif kind == "whole":
            decisions.keep_whole(draft_id, subject, **said)
        elif kind == "optional_input":
            decisions.set_optional_input(draft_id, *source_of(subject), str(change.value),
                                         **said)
        else:
            decisions.pin_source(draft_id, *source_of(subject), str(change.value), **said)
    elif kind == "units":
        # A sample may span several rows of an input the goal has (#466).
        _type(stack, subject)
        current = next((i for i in decisions.read(draft_id).inputs
                        if i.type_id == subject and i.present), None)
        if current is None:
            raise ValueError(coded("MI0204", f"this pipeline takes no {subject} to span rows"))
        if current.units == bool(change.value):
            return False
        decisions.set_input(draft_id, current.model_copy(update={
            "units": bool(change.value), **_theirs(current)}), **said)
    elif kind == "tables":
        # A study input supplied as several items, such as several databases (#466).
        _type(stack, subject)
        current = next((i for i in decisions.read(draft_id).inputs
                        if i.type_id == subject and i.present), None)
        if current is None:
            raise ValueError(coded("MI0204", f"this pipeline takes no {subject} to be a table"))
        if current.table == bool(change.value):
            return False
        decisions.set_input(draft_id, current.model_copy(update={
            "table": bool(change.value), **_theirs(current)}), **said)
    elif kind == "retain":
        decisions.retain_fact(draft_id, subject, who=who)
    elif kind == "observation":
        decisions.select_observation(draft_id, subject, change.observation_id, who=who)
    return _revision(draft_id) != before


def _theirs(current) -> dict:
    """An input the data has (#511), once a person decides something about it, is theirs: it is
    logged as what they said, never as `measured` (Checkpoint B)."""
    return {"origin": FactOrigin.PERSON_SAID} if current.origin is FactOrigin.MEASURED else {}


def describe(change: DecisionChange) -> str:
    """The change in a person's words, for a receipt or a suggestion card."""
    from mendel_api.authoring.types import FactKind
    from mendel_api.services import explain

    stack = registry.stack()
    subject = change.subject
    if change.kind == "whole":
        tool = _process(stack, subject)
        return (f"{tool} runs on parts of each sample" if change.retract
                else f"{tool} runs on each sample whole")
    if change.kind == "tables":
        return (f"{subject} is a table of several items" if change.value
                else f"{subject} is one item")
    if change.kind == "units":
        return (f"a sample may span several rows of {subject}" if change.value
                else f"each sample is one row of {subject}")
    if change.kind == "measurement":
        label = subject.replace("_", " ")
        return f"forgot the {label}" if change.retract else f"{label} is {change.value}"
    if change.kind == "input":
        name = explain.name_of(stack, FactKind.INPUT, subject)
        if change.retract:
            return f"forgot that you have the {name}"
        return f"you don't have the {name}" if change.value is False else f"you have the {name}"
    if change.kind == "want":
        name = explain.name_of(stack, FactKind.INPUT, subject)
        return f"no longer wanting the {name}" if change.retract else f"you want the {name}"
    if change.kind == "require":
        return f"the {explain.name_of(stack, FactKind.INPUT, subject)} must be " + ", ".join(
            change.states
        )
    if change.kind in ("pin", "producer"):
        if change.retract or change.kind == "producer":
            return f"released the tool choice for {subject}"
        return f"{change.value} makes the {explain.name_of(stack, FactKind.INPUT, subject)}"
    if change.kind == "parameter":
        return f"cleared {subject}" if change.retract else f"{subject} is {change.value}"
    if change.kind == "asked":
        # The subject is the person's own phrase, which need not read after "you asked for"
        # (#327: "you asked for also I want …").
        return f'not offered here: "{subject}"'
    if change.kind == "role":
        role = subject.replace("_", " ")
        return f"{role} back on" if change.retract else f"no {role} here"
    if change.kind == "exclude":
        tool = _process(stack, str(change.value))
        return (f"{tool} allowed again" if change.retract
                else f"not {tool} for the {explain.name_of(stack, FactKind.INPUT, subject)}")
    if change.kind == "source":
        consumer, port = source_of(subject)
        if change.retract:
            return f"{_process(stack, consumer)}'s {port} back to the engine's choice"
        return (f"{_process(stack, consumer)} reads its {port} from "
                f"{_process(stack, str(change.value))}")
    if change.kind == "optional_input":
        contract, port = source_of(subject)
        tool = _process(stack, contract)
        if change.retract:
            return f"{tool}'s {port} back to off"
        return {"off": f"{tool} without a {port}", "optional": f"{tool} may read a {port}",
                "required": f"{tool} reads a {port} in every run"}[str(change.value)]
    if change.kind == "retain":
        return f"kept your selected answer for {subject}"
    return f"selected the evidence for {subject}"


def _process(stack, contract: str) -> str:
    try:
        return stack.routing.get(contract).nf_process
    except (KeyError, ValueError):
        return contract


def restore(draft_id: str, revisions: list[str], since: int, *, who: str) -> bool:
    """Take back changes (step 2, slice 3: Revoke): each subject as it stood at decision sequence
    `since`, written as the person's. Here beside `apply` so the one writer stays one; the
    values were checked when they were first written. Refused as a whole with `MI0233` if any
    changed again since."""
    return decisions.restore(draft_id, revisions, since, who=who)
