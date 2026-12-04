import asyncio
import threading

from rental_agent.agent import talker
from rental_agent.agent.call import CallSession
from rental_agent.repositories.events import MemoryEventLog


class FakeWorker:
    """Answers "re: <text>". A turn starting with "slow" blocks until released."""

    def __init__(self):
        self.on_tool = lambda *_: None
        self.on_tool_start = lambda _: None
        self.release = threading.Event()
        self.turns: list[tuple[str, str | None]] = []

    def reply(self, text, note=None):
        self.turns.append((text, note))
        if text.startswith("slow"):
            self.on_tool_start("get_availability")
            self.release.wait(2)
            self.on_tool("hold_slot", {"start": "x"}, {"status": "held", "visit_id": "v1"})
        if text == "boom":
            raise RuntimeError("secret detail")
        return f"re: {text}"


def run(script, waits=(0.02, 5, 10)):
    worker, log, said = FakeWorker(), MemoryEventLog(), []
    call = CallSession(worker, lambda text, kind: said.append((kind, text)), log, waits)

    async def main():
        await script(call, worker)
        await call.idle()

    asyncio.run(main())
    call.close()
    return worker, log.events, said


async def settle():
    await asyncio.sleep(0.1)


def test_answer_is_the_workers_words_and_events_are_ordered():
    async def script(call, worker):
        await call.hear("quiero un piso")

    _, events, said = run(script)
    assert said == [("answer", "re: quiero un piso")]
    assert [e.seq for e in events] == sorted(e.seq for e in events)
    assert [e.kind for e in events] == ["caller_said", "task_requested", "result", "spoken"]


def test_a_slow_task_gets_a_filler_that_fits_the_tool():
    async def script(call, worker):
        await call.hear("slow horarios")
        await settle()
        worker.release.set()

    _, _, said = run(script)
    assert said == [("filler", talker.FILLERS["get_availability"]),
                    ("answer", "re: slow horarios")]


def test_interruption_hides_the_stale_answer_and_keeps_what_was_booked():
    async def script(call, worker):
        await call.hear("slow reserva el lunes")
        await settle()
        await call.hear("mejor el martes")
        worker.release.set()

    worker, events, said = run(script)
    assert [t for kind, t in said if kind == "answer"] == ["re: mejor el martes"]
    assert "re: slow reserva el lunes" in worker.turns[1][1]
    stale = next(e for e in events if e.kind == "superseded")
    assert stale.payload["writes"] == [{"tool": "hold_slot", "status": "held", "visit_id": "v1"}]


def test_backchannel_while_working_changes_nothing():
    async def script(call, worker):
        await call.hear("slow horarios")
        await settle()
        await call.hear("Vale.")
        worker.release.set()

    worker, _, said = run(script)
    assert len(worker.turns) == 1
    assert said[-1] == ("answer", "re: slow horarios")


def test_repeat_does_not_use_the_worker():
    async def script(call, worker):
        await call.hear("quiero un piso")
        await call.idle()
        await call.hear("¿Cómo?")

    worker, _, said = run(script)
    assert len(worker.turns) == 1
    assert said[-1] == said[0]


def test_a_failure_is_apologised_for_without_leaking_it():
    async def script(call, worker):
        await call.hear("boom")

    _, events, said = run(script)
    assert said == [("error", talker.APOLOGY)]
    assert "secret" not in str(events)


def test_the_log_holds_neither_words_nor_arguments():
    async def script(call, worker):
        await call.hear("slow mi teléfono es 612345678")
        worker.release.set()

    _, events, _ = run(script)
    assert "612345678" not in str(events) and "'x'" not in str(events)


def test_greetings_are_only_quick_when_they_are_the_whole_turn():
    assert talker.quick_reply("Hola", None) == talker.GREETING
    assert talker.quick_reply("Hola, vi un piso", None) is None
    assert talker.quick_reply("¿Cómo?", None) is None
