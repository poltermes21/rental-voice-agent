import json
from datetime import UTC, date, datetime
from types import SimpleNamespace

from rental_agent.agent.schemas import TOOLS
from rental_agent.agent.tools import Toolbox, spoken_date
from rental_agent.agent.worker import GIVE_UP, MAX_STEPS, Worker


def toolbox() -> Toolbox:
    calendar = SimpleNamespace(now=lambda: datetime(2026, 12, 4, tzinfo=UTC))
    return Toolbox(None, None, None, calendar, None, "Europe/Madrid")


def test_every_tool_has_a_handler():
    for tool in TOOLS:
        assert hasattr(Toolbox, f"_tool_{tool['function']['name']}")


def test_listing_ids_must_come_from_a_tool():
    assert "error" in toolbox().execute("get_listing_details", {"listing_id": "BCN-0001"})


def test_actions_need_their_previous_step():
    box = toolbox()
    for name, args in (
        ("get_availability", {}),
        ("hold_slot", {"start": "2026-12-07T10:00:00+01:00"}),
        ("confirm_booking", {"phone": "612345678", "name": "Ana", "consent": True}),
        ("cancel_visit", {"visit_id": "x"}),
    ):
        assert "error" in box.execute(name, args), name


def test_a_time_that_was_not_offered_cannot_be_held():
    box = toolbox()
    box.state.listing_id = "BCN-0001"
    result = box.execute("hold_slot", {"start": "2026-12-07T10:00:00+01:00"})
    assert "not offered" in result["error"]


def test_profile_accumulates_and_rejects_nonsense():
    box = toolbox()
    box.execute("update_profile", {"occupants": 2})
    result = box.execute("update_profile", {"has_pets": False})
    assert result["profile"]["occupants"] == 2 and result["profile"]["has_pets"] is False
    assert "error" in box.execute("update_profile", {"move_in_date": "2025-01-01"})
    assert "error" in box.execute("update_profile", {"monthly_income_eur": -1})
    assert box.state.profile.monthly_income_eur is None


def test_unknown_tool_or_argument_is_reported():
    assert "error" in toolbox().execute("delete_everything", {})
    assert "error" in toolbox().execute("update_profile", {"nationality": "x"})


def test_spoken_date():
    assert spoken_date(date(2026, 12, 7)) == "lunes 7 de diciembre"


class FakeModel:
    def __init__(self, *replies):
        self.replies = list(replies)

    def complete(self, messages, tools):
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def call(arguments: str) -> dict:
    return {"role": "assistant", "tool_calls": [
        {"id": "1", "type": "function",
         "function": {"name": "update_profile", "arguments": arguments}}]}


def test_loop_runs_tools_until_the_model_answers():
    model = FakeModel(call('{"occupants": 2}'), {"role": "assistant", "content": "Vale"})
    worker = Worker(model, toolbox(), "prompt")
    assert worker.reply("somos dos") == "Vale"
    tool_message = worker.messages[-2]
    assert tool_message["role"] == "tool"
    assert json.loads(tool_message["content"])["profile"]["occupants"] == 2


def test_loop_survives_bad_arguments_and_stops():
    worker = Worker(FakeModel(call("{oops")), toolbox(), "prompt")
    assert worker.reply("hola") == GIVE_UP
    assert sum(m["role"] == "tool" for m in worker.messages) == MAX_STEPS
