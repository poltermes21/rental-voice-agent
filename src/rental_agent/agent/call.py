"""One call: the talker answers at once, the worker runs one task at a time in the background.

A running task is never cancelled, because it may be booking. If the caller says something
meanwhile, its answer is not spoken and the next task is told the caller did not hear it.
"""
import asyncio
import itertools
import logging
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from rental_agent.agent import talker
from rental_agent.agent.protocol import WRITES, Event, EventLog

log = logging.getLogger(__name__)

FILLER_AFTER = 1.2  # seconds
STILL_WORKING_AFTER = 5.0
GIVE_UP_AFTER = 20.0
_UNHEARD = "La persona no ha llegado a oír tu respuesta anterior: «{}». Tenlo en cuenta."


class CallSession:
    def __init__(self, worker, say: Callable[[str, str], None], events: EventLog,
                 waits: tuple[float, float, float] = (
                     FILLER_AFTER, STILL_WORKING_AFTER, GIVE_UP_AFTER)) -> None:
        """say(text, kind): kind is "answer", "filler" or "error"."""
        self.worker = worker
        self.say = say
        self.events = events
        self.waits = waits
        self.call_id = str(uuid.uuid4())
        self._seq = itertools.count()
        self._pending: list[str] = []
        self._runner: asyncio.Task | None = None
        self._unheard: str | None = None
        self._last_said: str | None = None
        self._tool: str | None = None
        self._task_id: str | None = None
        self._writes: list[dict] = []
        self._work_thread = ThreadPoolExecutor(max_workers=1)
        self._log_thread = ThreadPoolExecutor(max_workers=1)  # keeps order, never blocks
        worker.on_tool_start = self._tool_started
        self._on_tool = worker.on_tool
        worker.on_tool = self._tool_done

    @property
    def busy(self) -> bool:
        return self._runner is not None and not self._runner.done()

    async def hear(self, text: str) -> None:
        """Returns at once; answers arrive through `say`."""
        self._record("caller_said")
        quick = talker.quick_reply(text, self._last_said)
        if quick:
            self._speak(quick, "answer")
        elif not (self.busy and talker.is_backchannel(text)):
            self._pending.append(text)
            if not self.busy:
                self._runner = asyncio.create_task(self._run())

    async def idle(self) -> None:
        """Wait until everything heard has been dealt with."""
        while self.busy:
            await self._runner

    def close(self) -> None:
        self._work_thread.shutdown(wait=True)  # let a booking in progress finish
        self._log_thread.shutdown(wait=True)

    async def _run(self) -> None:
        while self._pending:
            text, self._pending = " ".join(self._pending), []
            await self._task(text)

    async def _task(self, text: str) -> None:
        self._task_id = task_id = str(uuid.uuid4())
        self._tool, self._writes = None, []
        note = _UNHEARD.format(self._unheard) if self._unheard else None
        self._unheard = None
        self._record("task_requested", task_id)
        work = asyncio.get_running_loop().run_in_executor(
            self._work_thread, self.worker.reply, text, note)
        filler_after, again_after, give_up_after = self.waits
        waited, too_slow = 0.0, False
        for until, phrase in ((filler_after, None), (again_after, talker.STILL_WORKING),
                              (give_up_after, talker.TOO_SLOW)):
            done, _ = await asyncio.wait({work}, timeout=until - waited)
            waited = until
            if done:
                break
            if self._pending:  # the caller is talking: do not talk over them
                continue
            self._speak(phrase or talker.FILLERS.get(self._tool, talker.FILLER), "filler")
            too_slow = phrase == talker.TOO_SLOW
        if too_slow:
            self._record("error", task_id, {"reason": "slow"})
        try:
            answer = await work
        except Exception:
            log.exception("worker failed")
            self._record("error", task_id, {"reason": "exception", "writes": self._writes})
            self._speak(talker.APOLOGY, "error")
            return
        if self._pending:
            self._unheard = answer
            self._record("superseded", task_id, {"writes": self._writes})
            return
        kind = "needs_info" if answer.rstrip().endswith("?") else "result"
        self._record(kind, task_id, {"writes": self._writes})
        self._speak(answer, "answer")

    def _speak(self, text: str, kind: str) -> None:
        if kind == "answer":
            self._last_said = text
        self._record("spoken", self._task_id, {"type": kind})
        self.say(text, kind)

    def _tool_started(self, name: str) -> None:
        self._tool = name
        self._record("progress", self._task_id, {"tool": name})

    def _tool_done(self, name: str, args: dict, result: dict) -> None:
        if name in WRITES:
            self._writes.append({"tool": name, "status": result.get("status", "error"),
                                 "visit_id": result.get("visit_id")})
        self._on_tool(name, args, result)

    def _record(self, kind: str, task_id: str | None = None,
                payload: dict | None = None) -> None:
        event = Event(self.call_id, next(self._seq), kind, task_id, payload or {})
        self._log_thread.submit(self._write, event)

    def _write(self, event: Event) -> None:
        try:
            self.events.write(event)
        except Exception as error:  # the log must never break a call
            log.warning("could not log %s: %s", event.kind, error)
