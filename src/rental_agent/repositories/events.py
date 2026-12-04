"""Where call events are kept."""
import psycopg
from psycopg.types.json import Jsonb

from rental_agent.agent.protocol import Event


class PostgresEventLog:
    """Needs its own autocommit connection."""

    def __init__(self, conn: psycopg.Connection) -> None:
        self.conn = conn

    def write(self, event: Event) -> None:
        self.conn.execute(
            "insert into call_events (call_id, task_id, seq, kind, payload) "
            "values (%s, %s, %s, %s, %s)",
            (event.call_id, event.task_id, event.seq, event.kind, Jsonb(event.payload)),
        )


class MemoryEventLog:
    def __init__(self) -> None:
        self.events: list[Event] = []

    def write(self, event: Event) -> None:
        self.events.append(event)
