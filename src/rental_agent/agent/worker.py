"""The tool-calling loop."""
import json
import logging
from collections.abc import Callable
from typing import Protocol

from rental_agent.agent.schemas import TOOLS

log = logging.getLogger(__name__)

MAX_STEPS = 8
GIVE_UP = "Perdona, no he podido completarlo. ¿Me lo puedes repetir?"


class ChatModel(Protocol):
    def complete(self, messages: list[dict], tools: list[dict]) -> dict: ...


class Worker:
    def __init__(self, model: ChatModel, toolbox, system_prompt: str,
                 on_tool: Callable[[str, dict, dict], None] = lambda *_: None) -> None:
        self.on_tool_start: Callable[[str], None] = lambda _: None
        self.model = model
        self.toolbox = toolbox
        self.on_tool = on_tool
        self.messages = [{"role": "system", "content": system_prompt}]

    def reply(self, text: str, note: str | None = None) -> str:
        """`note`: something the model must know before reading this turn."""
        if note:
            self.messages.append({"role": "system", "content": note})
        self.messages.append({"role": "user", "content": text})
        for _ in range(MAX_STEPS):
            message = self.model.complete(self.messages, TOOLS)
            self.messages.append(message)
            if not message.get("tool_calls"):
                return message.get("content") or GIVE_UP
            for call in message["tool_calls"]:
                self.messages.append({
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps(self._run(call["function"]), ensure_ascii=False),
                })
        self.messages.append({"role": "assistant", "content": GIVE_UP})
        return GIVE_UP

    def _run(self, function: dict) -> dict:
        try:
            args = json.loads(function["arguments"] or "{}")
        except json.JSONDecodeError:
            return {"error": "arguments are not valid JSON"}
        self.on_tool_start(function["name"])
        try:
            result = self.toolbox.execute(function["name"], args)
        except Exception:  # every tool call needs an answer, or the conversation breaks
            log.exception("tool %s failed", function["name"])
            result = {"error": "internal error: tell the caller it could not be done"}
        self.on_tool(function["name"], args, result)
        return result
