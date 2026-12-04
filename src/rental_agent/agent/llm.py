"""The only file that knows which model provider is used.

The rest of the code keeps messages in chat format; they are translated here to OpenAI's
Responses API, which allows reasoning together with tools.
"""
from openai import OpenAI

from rental_agent.config import load_env

WORKER_MODEL = "gpt-6-luna"
WORKER_EFFORT = "low"


def _to_input(messages: list[dict]) -> list[dict]:
    items: list[dict] = []
    for message in messages:
        if "items" in message:  # a previous answer: replayed as received, reasoning included
            items.extend(message["items"])
        elif message["role"] == "tool":
            items.append({"type": "function_call_output", "call_id": message["tool_call_id"],
                          "output": message["content"]})
        else:
            items.append({"role": message["role"], "content": message["content"]})
    return items


class OpenAIChat:
    def __init__(self, model: str = WORKER_MODEL, effort: str = WORKER_EFFORT) -> None:
        load_env()
        self.client = OpenAI(timeout=20, max_retries=1)
        self.model = model
        self.effort = effort
        self.input_tokens = 0
        self.output_tokens = 0

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        """The assistant message: content and, if it wants tools, tool_calls."""
        response = self.client.responses.create(
            model=self.model,
            input=_to_input(messages),
            tools=[{"type": "function", "strict": False, **t["function"]} for t in tools],
            reasoning={"effort": self.effort},
            include=["reasoning.encrypted_content"],
            store=False,
        )
        self.input_tokens += response.usage.input_tokens
        self.output_tokens += response.usage.output_tokens
        message = {
            "role": "assistant",
            "content": response.output_text,
            "items": [item.model_dump(exclude_none=True) for item in response.output],
        }
        calls = [
            {"id": item.call_id, "type": "function",
             "function": {"name": item.name, "arguments": item.arguments}}
            for item in response.output if item.type == "function_call"
        ]
        if calls:
            message["tool_calls"] = calls
        return message
