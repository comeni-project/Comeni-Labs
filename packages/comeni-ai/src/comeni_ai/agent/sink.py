"""Where a turn's events and streamed text go, and how a turn learns it was stopped.

The core never stores anything: the caller's `Sink` does (Mendel's writes Postgres and publishes
on Redis). `MemorySink` keeps them in lists, for tests.
"""

from typing import Protocol, runtime_checkable

from comeni_ai.agent.events import Event


@runtime_checkable
class Sink(Protocol):
    def emit(self, event: Event) -> None:
        """Record one event, in order."""
        ...

    def delta(self, turn: int, text: str) -> None:
        """Send a piece of text the model is still writing. Lossy: the whole text is emitted as
        an event once it is complete."""
        ...


@runtime_checkable
class Controls(Protocol):
    def stopped(self) -> bool:
        """Whether the person asked this turn to stop."""
        ...


class MemorySink:
    def __init__(self) -> None:
        self.events: list[Event] = []
        self.deltas: list[tuple[int, str]] = []

    def emit(self, event: Event) -> None:
        self.events.append(event)

    def delta(self, turn: int, text: str) -> None:
        self.deltas.append((turn, text))


class NeverStop:
    def stopped(self) -> bool:
        return False
