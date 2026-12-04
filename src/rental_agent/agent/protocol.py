"""Events exchanged between talker and worker during a call."""
from dataclasses import dataclass, field
from typing import Protocol

KINDS = ("caller_said", "task_requested", "progress", "needs_info", "result", "error",
         "superseded", "spoken")
# tools that change a booking: their outcome must never be lost
WRITES = {"hold_slot", "confirm_booking", "cancel_visit", "reschedule_visit"}


@dataclass(frozen=True)
class Event:
    call_id: str
    seq: int
    kind: str
    task_id: str | None = None
    payload: dict = field(default_factory=dict)  # never what was said, nor personal data


class EventLog(Protocol):
    def write(self, event: Event) -> None: ...
