"""One class per kind of change to intent and facts (audit 4, X9).

`changes` is the one writer; what each kind checks, whether a retraction of it retracts anything,
how it is written and how it is said live here, one class per behaviour, in `CHANGES`. Nobody
else asks a change's kind. Every method is abstract, so each class states its own answer rather
than inheriting a silent default."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import ClassVar, get_args

from comeni_core.diagnostics import coded
from comeni_core.goal.asked import InputState, Site
from mendel_authoring.decisions import ActorKind, FactOrigin, InputDecision
from mendel_authoring.payloads import ChangeKind, DecisionChange, source_of

from mendel_api.services import decisions, registry

# ---- what a change may name ------------------------------------------------------------------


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


def _site(change: DecisionChange) -> Site:
    return Site(type_id=change.subject, states=frozenset(change.states))


def _theirs(current) -> dict:
    """An input the data has (#511), once a person decides something about it, is theirs: it is
    logged as what they said, never as `measured` (Checkpoint B)."""
    return {"origin": FactOrigin.PERSON_SAID} if current.origin is FactOrigin.MEASURED else {}


def _process(stack, contract: str) -> str:
    try:
        return stack.routing.get(contract).nf_process
    except (KeyError, ValueError):
        return contract


def _named(stack, type_id: str) -> str:
    from mendel_api.authoring.types import FactKind
    from mendel_api.services import explain

    return explain.name_of(stack, FactKind.INPUT, type_id)


# ---- the kinds -------------------------------------------------------------------------------


class ChangeHandler(ABC):
    """What one kind of change checks, retracts, writes and says."""

    kinds: ClassVar[tuple[ChangeKind, ...]]

    @abstractmethod
    def check(self, stack, change: DecisionChange) -> None:
        """Refuse what names something undeclared, before anything moves (`MI0204`, `MI0208`)."""

    @abstractmethod
    def retracts(self, draft_id: str, change: DecisionChange) -> bool:
        """Whether retracting it has anything to retract (review I5)."""

    @abstractmethod
    def apply(self, draft_id: str, change: DecisionChange, stack, *, said: dict, heard: dict,
              who: str, invocation: str | None = None) -> bool:
        """Write it. `False` when there was nothing to write; otherwise the revision says.
        `invocation`: the model call that made the change, kept on an observation it writes."""

    @abstractmethod
    def describe(self, stack, change: DecisionChange) -> str:
        """It in a person's words, for a receipt or a suggestion card."""


class Measurement(ChangeHandler):
    kinds = ("measurement",)

    def check(self, stack, change):
        _measurement(stack, change.subject, None if change.retract else change.value)

    def retracts(self, draft_id, change):
        return any(f.subject == change.subject and f.origin is not FactOrigin.OPEN
                   for f in decisions.read(draft_id).facts)

    def apply(self, draft_id, change, stack, *, said, heard, who, invocation=None):
        subject = change.subject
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
        decisions.set_fact(draft_id, subject, None if change.retract else change.value, **said,
                           invocation=invocation, **({} if change.retract else heard))
        return True

    def describe(self, stack, change):
        label = change.subject.replace("_", " ")
        return f"forgot the {label}" if change.retract else f"{label} is {change.value}"


class Input(ChangeHandler):
    kinds = ("input",)

    def check(self, stack, change):
        """Its type is checked when it is written: the subject may be an input's key."""

    def retracts(self, draft_id, change):
        subject = change.subject
        return any((i.key == subject or i.type_id == subject)
                   and (i.present or i.origin is not FactOrigin.OPEN)
                   for i in decisions.read(draft_id).inputs)

    def apply(self, draft_id, change, stack, *, said, heard, who, invocation=None):
        current = decisions.read(draft_id)
        old = next((i for i in current.inputs
                    if i.key == change.subject or i.type_id == change.subject), None)
        type_id = old.type_id if old else change.subject
        _type(stack, type_id)
        if change.retract:
            if old is None or (not old.present and old.origin is FactOrigin.OPEN):
                return False
            if old.present and old.origin is FactOrigin.MEASURED:
                # An input the data has (#511) is not a logged decision: withdrawing it is
                # saying so.
                decisions.set_input(draft_id, old.model_copy(update={
                    "present": False, "origin": FactOrigin.PERSON_SAID}), **said)
            elif old.present:
                decisions.withdraw_input(draft_id, old.key, who=said["who"])
            else:
                # *I don't have one*, forgotten (review I5): nobody knows again.
                decisions.set_input(draft_id, old.model_copy(update={
                    "present": False, "origin": FactOrigin.OPEN}), **said)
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

    def describe(self, stack, change):
        name = _named(stack, change.subject)
        if change.retract:
            return f"forgot that you have the {name}"
        return f"you don't have the {name}" if change.value is False else f"you have the {name}"


class Want(ChangeHandler):
    kinds = ("want",)

    def check(self, stack, change):
        _type(stack, change.subject)

    def retracts(self, draft_id, change):
        return any(w.type_id == change.subject and w.present
                   for w in decisions.read(draft_id).wants)

    def apply(self, draft_id, change, stack, *, said, heard, who, invocation=None):
        _type(stack, change.subject)
        if change.retract:
            return decisions.retract_want(draft_id, change.subject, **said) is not None
        decisions.set_want(draft_id, change.subject, **said, **heard)
        return True

    def describe(self, stack, change):
        name = _named(stack, change.subject)
        return f"no longer wanting the {name}" if change.retract else f"you want the {name}"


class Require(ChangeHandler):
    kinds = ("require",)

    def check(self, stack, change):
        _type(stack, change.subject)

    def retracts(self, draft_id, change):
        return any(w.type_id == change.subject and w.present
                   for w in decisions.read(draft_id).wants)

    def apply(self, draft_id, change, stack, *, said, heard, who, invocation=None):
        subject = change.subject
        _type(stack, subject)
        unknown = [s for s in change.states if s not in stack.vocabulary.types[subject]]
        if unknown:
            raise ValueError(coded("MI0204", f"{subject} declares no state {unknown[0]}"))
        decisions.require_states(draft_id, subject, [] if change.retract else change.states,
                                 **said, **heard)
        return True

    def describe(self, stack, change):
        return f"the {_named(stack, change.subject)} must be " + ", ".join(change.states)


class Pin(ChangeHandler):
    """A tool chosen to make a type (`pin`), or the choice released (`producer`)."""

    kinds = ("pin", "producer")

    def check(self, stack, change):
        _type(stack, change.subject)
        if change.kind == "pin" and not change.retract:
            _tool(stack, str(change.value))

    def retracts(self, draft_id, change):
        """A pin is kept per type and states, so it is retracted per type and states."""
        return any(p.site == _site(change) and p.contract
                   for p in decisions.read(draft_id).producers)

    def apply(self, draft_id, change, stack, *, said, heard, who, invocation=None):
        _type(stack, change.subject)
        if change.retract or change.kind == "producer":
            if not self.retracts(draft_id, change):
                return False
            decisions.release_producer(draft_id, _site(change), **said)
        else:
            _tool(stack, str(change.value))
            decisions.pin_producer(draft_id, _site(change), str(change.value), **said, **heard,
                                   because=change.because)
        return True

    def describe(self, stack, change):
        if change.retract or change.kind == "producer":
            return f"released the tool choice for {change.subject}"
        return f"{change.value} makes the {_named(stack, change.subject)}"


class Parameter(ChangeHandler):
    kinds = ("parameter",)

    def check(self, stack, change):
        _parameter(stack, change.subject)

    def retracts(self, draft_id, change):
        return any(p.name == change.subject and p.value is not None
                   for p in decisions.read(draft_id).parameters)

    def apply(self, draft_id, change, stack, *, said, heard, who, invocation=None):
        _parameter(stack, change.subject)
        if change.retract:
            if not self.retracts(draft_id, change):
                return False
            decisions.release_parameter(draft_id, change.subject, **said)
        else:
            decisions.set_parameter(draft_id, change.subject, change.value, **said, **heard,
                                    because=change.because)
        return True

    def describe(self, stack, change):
        return (f"cleared {change.subject}" if change.retract
                else f"{change.subject} is {change.value}")


class Asked(ChangeHandler):
    """A phrase the person asked for that the registry offers nothing for."""

    kinds = ("asked",)

    def check(self, stack, change):
        """A phrase names nothing declared."""

    def retracts(self, draft_id, change):
        key = " ".join(change.subject.split()).casefold()
        return any(" ".join(a.phrase.split()).casefold() == key
                   for a in decisions.read_asked(draft_id))

    def apply(self, draft_id, change, stack, *, said, heard, who, invocation=None):
        if change.retract:
            return decisions.retract_asked(draft_id, change.subject, **said) is not None
        decisions.set_asked(draft_id, change.subject, **said, **heard)
        return True

    def describe(self, stack, change):
        # The subject is the person's own phrase, which need not read after "you asked for"
        # (#327: "you asked for also I want …").
        return f'not offered here: "{change.subject}"'


class PortChoice(ChangeHandler):
    """An intent kept per site and released by family: a role off, a tool excluded, a source
    pinned, an optional input switched, a tool kept whole."""

    family: ClassVar[str]

    def key(self, change: DecisionChange) -> str:
        return change.subject

    def retracts(self, draft_id, change):
        return any(self._held(decisions.read(draft_id), change))

    @abstractmethod
    def _held(self, current, change: DecisionChange):
        """What in the decisions holds this choice."""

    @abstractmethod
    def _write(self, draft_id: str, change: DecisionChange, said: dict) -> None:
        """Write the choice."""

    def apply(self, draft_id, change, stack, *, said, heard, who, invocation=None):
        self.check(stack, change)
        if change.retract:
            if not self.retracts(draft_id, change):
                return False
            decisions.release_intent(draft_id, self.family, self.key(change), **said)
        else:
            self._write(draft_id, change, said)
        return True


class Role(PortChoice):
    kinds, family = ("role",), "role"

    def check(self, stack, change):
        _role(stack, change.subject)

    def _held(self, current, change):
        return (r.role == change.subject and r.absent for r in current.roles)

    def _write(self, draft_id, change, said):
        decisions.switch_off_role(draft_id, change.subject, **said)

    def describe(self, stack, change):
        role = change.subject.replace("_", " ")
        return f"{role} back on" if change.retract else f"no {role} here"


class Exclude(PortChoice):
    kinds, family = ("exclude",), "exclusion"

    def check(self, stack, change):
        _type(stack, change.subject)
        _tool(stack, str(change.value))

    def key(self, change):
        return decisions.exclusion_key(_site(change), change.value)

    def _held(self, current, change):
        return (e.site == _site(change) and e.contract == change.value and e.excluded
                for e in current.exclusions)

    def _write(self, draft_id, change, said):
        decisions.exclude_producer(draft_id, _site(change), str(change.value), **said)

    def describe(self, stack, change):
        tool = _process(stack, str(change.value))
        return (f"{tool} allowed again" if change.retract
                else f"not {tool} for the {_named(stack, change.subject)}")


class Source(PortChoice):
    kinds, family = ("source",), "source"

    def check(self, stack, change):
        _port(stack, *source_of(change.subject))
        if not change.retract:
            _tool(stack, str(change.value))

    def _held(self, current, change):
        consumer, port = source_of(change.subject)
        return ((s.consumer, s.port) == (consumer, port) and s.producer
                for s in current.sources)

    def _write(self, draft_id, change, said):
        decisions.pin_source(draft_id, *source_of(change.subject), str(change.value), **said)

    def describe(self, stack, change):
        consumer, port = source_of(change.subject)
        if change.retract:
            return f"{_process(stack, consumer)}'s {port} back to the engine's choice"
        return (f"{_process(stack, consumer)} reads its {port} from "
                f"{_process(stack, str(change.value))}")


class OptionalInput(PortChoice):
    kinds, family = ("optional_input",), "optional_input"
    _SAID: ClassVar[dict[str, str]] = {"off": "{tool} without a {port}",
                                       "optional": "{tool} may read a {port}",
                                       "required": "{tool} reads a {port} in every run"}

    def check(self, stack, change):
        _optional_port(stack, *source_of(change.subject))
        if not change.retract and change.value not in {s.value for s in InputState}:
            raise ValueError(coded("MI0204", f"{change.value!r} is not off, optional or required"))

    def _held(self, current, change):
        contract, port = source_of(change.subject)
        return ((c.contract, c.port) == (contract, port) and c.state
                for c in current.optional_inputs)

    def _write(self, draft_id, change, said):
        decisions.set_optional_input(draft_id, *source_of(change.subject), str(change.value),
                                     **said)

    def describe(self, stack, change):
        contract, port = source_of(change.subject)
        tool = _process(stack, contract)
        if change.retract:
            return f"{tool}'s {port} back to off"
        return self._SAID[str(change.value)].format(tool=tool, port=port)


class Whole(PortChoice):
    kinds, family = ("whole",), "whole"

    def check(self, stack, change):
        _on_parts(stack, change.subject)

    def _held(self, current, change):
        return (w.contract == change.subject and w.whole for w in current.wholes)

    def _write(self, draft_id, change, said):
        decisions.keep_whole(draft_id, change.subject, **said)

    def describe(self, stack, change):
        tool = _process(stack, change.subject)
        return (f"{tool} runs on parts of each sample" if change.retract
                else f"{tool} runs on each sample whole")


class _InputFlag(ChangeHandler):
    """A yes-or-no about an input the goal has: an input field and the words for each answer."""

    field: ClassVar[str]
    refused: ClassVar[str]
    said: ClassVar[tuple[str, str]]
    """The words for yes and for no, with `{subject}`."""

    def check(self, stack, change):
        """Its type is checked when it is written, beside the input it is about."""

    def retracts(self, draft_id, change):
        """It is set, not retracted: a retraction is a change like any other."""
        return True

    def apply(self, draft_id, change, stack, *, said, heard, who, invocation=None):
        _type(stack, change.subject)
        current = next((i for i in decisions.read(draft_id).inputs
                        if i.type_id == change.subject and i.present), None)
        if current is None:
            raise ValueError(coded("MI0204", self.refused.format(subject=change.subject)))
        if getattr(current, self.field) == bool(change.value):
            return False
        decisions.set_input(draft_id, current.model_copy(update={
            self.field: bool(change.value), **_theirs(current)}), **said)
        return True

    def describe(self, stack, change):
        return self.said[0 if change.value else 1].format(subject=change.subject)


class Units(_InputFlag):
    """A sample may span several rows of an input the goal has (#466)."""

    kinds, field = ("units",), "units"
    refused = "this pipeline takes no {subject} to span rows"
    said = ("a sample may span several rows of {subject}", "each sample is one row of {subject}")


class Tables(_InputFlag):
    """A study input supplied as several items, such as several databases (#466)."""

    kinds, field = ("tables",), "table"
    refused = "this pipeline takes no {subject} to be a table"
    said = ("{subject} is a table of several items", "{subject} is one item")


class Retain(ChangeHandler):
    """The person's selected answer for a fact, kept."""

    kinds = ("retain",)

    def check(self, stack, change):
        """The subject is a fact already on the draft."""

    def retracts(self, draft_id, change):
        return True

    def apply(self, draft_id, change, stack, *, said, heard, who, invocation=None):
        decisions.retain_fact(draft_id, change.subject, who=who)
        return True

    def describe(self, stack, change):
        return f"kept your selected answer for {change.subject}"


class Observation(ChangeHandler):
    """One observation chosen as the evidence for a fact."""

    kinds = ("observation",)

    def check(self, stack, change):
        """The subject is a fact already on the draft."""

    def retracts(self, draft_id, change):
        return True

    def apply(self, draft_id, change, stack, *, said, heard, who, invocation=None):
        decisions.select_observation(draft_id, change.subject, change.observation_id, who=who)
        return True

    def describe(self, stack, change):
        return f"selected the evidence for {change.subject}"


HANDLERS: tuple[ChangeHandler, ...] = (
    Measurement(), Input(), Want(), Require(), Pin(), Parameter(), Asked(), Role(), Exclude(),
    Source(), OptionalInput(), Whole(), Units(), Tables(), Retain(), Observation())

CHANGES: Mapping[ChangeKind, ChangeHandler] = {k: h for h in HANDLERS for k in h.kinds}
"""Every change kind's handler."""
assert set(CHANGES) == set(get_args(ChangeKind)), "a change kind with no handler"


def handler(kind: ChangeKind) -> ChangeHandler:
    return CHANGES[kind]
