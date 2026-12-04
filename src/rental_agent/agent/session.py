"""Wire a worker, or a whole call, to the database."""
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

from rental_agent.agent.call import CallSession
from rental_agent.agent.prompt import system_prompt
from rental_agent.agent.tools import Toolbox
from rental_agent.agent.worker import ChatModel, Worker
from rental_agent.db import connect
from rental_agent.embeddings import embed_text
from rental_agent.repositories.bookings import PostgresBookingRepository
from rental_agent.repositories.docs import PostgresDocsRepository
from rental_agent.repositories.events import PostgresEventLog
from rental_agent.repositories.leads import PostgresLeadRepository
from rental_agent.repositories.listings import PostgresListingRepository
from rental_agent.tools.booking import AgencyCalendar


@contextmanager
def open_worker(model: ChatModel, on_tool: Callable = lambda *_: None) -> Iterator[Worker]:
    with connect(autocommit=True) as conn:
        listings = PostgresListingRepository(conn)
        leads = PostgresLeadRepository(conn)
        bookings = PostgresBookingRepository(conn)
        timezone = bookings.settings().timezone
        toolbox = Toolbox(listings, PostgresDocsRepository(conn), leads,
                          AgencyCalendar(bookings, listings, leads), embed_text, timezone)
        today = datetime.now(ZoneInfo(timezone)).date()
        yield Worker(model, toolbox, system_prompt(today), on_tool)


@contextmanager
def open_call(model: ChatModel, say: Callable[[str, str], None],
              on_tool: Callable = lambda *_: None) -> Iterator[CallSession]:
    """Talker plus worker. The event log has its own connection, outside booking transactions."""
    with open_worker(model, on_tool) as worker, connect(autocommit=True) as log_conn:
        call = CallSession(worker, say, PostgresEventLog(log_conn))
        try:
            yield call
        finally:
            call.close()
