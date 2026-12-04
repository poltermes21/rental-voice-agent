"""Talk to the agent by text: python scripts/try/chat.py [--quiet] [--direct]

You can type while it is still working, to interrupt. --direct skips the talker.
Bookings made here are real rows in the database.
"""
import argparse
import asyncio
import json
import time

from rental_agent.agent.llm import WORKER_EFFORT, WORKER_MODEL, OpenAIChat
from rental_agent.agent.session import open_call, open_worker


def show_tool(name: str, args: dict, result: dict) -> None:
    print(f"  [{name} {json.dumps(args, ensure_ascii=False)}]")
    print(f"  -> {json.dumps(result, ensure_ascii=False)[:300]}")


async def read_turn() -> str:
    try:
        return (await asyncio.to_thread(input)).strip()
    except (EOFError, KeyboardInterrupt):
        return ""


async def talk(call) -> None:
    while text := await read_turn():
        await call.hear(text)
    await call.idle()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--model", default=WORKER_MODEL)
    p.add_argument("--effort", default=WORKER_EFFORT)
    p.add_argument("--quiet", action="store_true", help="hide tool calls")
    p.add_argument("--direct", action="store_true", help="worker only, no talker")
    options = p.parse_args()

    model = OpenAIChat(options.model, options.effort)
    on_tool = (lambda *_: None) if options.quiet else show_tool
    print("Escribe como si llamaras. Línea vacía para colgar.")
    if options.direct:
        with open_worker(model, on_tool) as worker:
            while text := input("\ntú: ").strip():
                started = time.perf_counter()
                print(f"agente: {worker.reply(text)}  ({time.perf_counter() - started:.1f} s)")
    else:
        with open_call(model, lambda text, _: print(f"agente: {text}"), on_tool) as call:
            asyncio.run(talk(call))
            print(f"llamada: {call.call_id}")
    print(f"\ntokens: {model.input_tokens} entrada, {model.output_tokens} salida")


if __name__ == "__main__":
    main()
