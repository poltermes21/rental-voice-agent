"""Scripted calls against the real model and database, with checks on what happened.

python scripts/eval/run_conversations.py [--model gpt-6-luna] [--effort low] [--session] [--verbose] [name ...]
--session goes through talker and worker instead of the worker alone.
Test bookings use a reserved phone number and are deleted afterwards.
"""
import argparse
import asyncio
import re
import time
from contextlib import contextmanager

from rental_agent.agent.llm import WORKER_EFFORT, WORKER_MODEL, OpenAIChat
from rental_agent.agent.session import open_call, open_worker
from rental_agent.db import connect

PHONE = "600000099"
STORED_PHONE = "+34" + PHONE
FLAT = "Hola, vi un anuncio de un piso de dos habitaciones en la calle Verdi, en Gràcia, por unos 1400."
YES = "Sí, es ese."


def used(calls, name, status=None):
    return any(n == name and (status is None or r.get("status") == status) for n, _, r in calls)


def eligibility(calls):
    found = [r["eligibility"]["status"] for _, _, r in calls if r.get("eligibility")]
    return found[-1] if found else None


# profile field -> words of a caller turn that state it
STATED_BY = {
    "move_in_date": "febrero", "occupants": "seremos", "has_pets": "mascotas|perro",
    "contract_type": "contrato", "monthly_income_eur": "ganamos",
}


def invented(turns_done, calls_by_turn):
    """Profile fields recorded before the caller had said them."""
    said, wrong = "", set()
    for turn, calls in zip(turns_done, calls_by_turn):
        said += " " + turn.lower()
        for name, args, _ in calls:
            if name == "update_profile":
                wrong |= {f for f in args if not re.search(STATED_BY[f], said)}
    return sorted(wrong)


BOOKING = [
    FLAT, YES, "Quiero visitarlo.", "Entraríamos el 1 de febrero.", "Seremos dos.",
    "No tenemos mascotas.", "Tengo contrato indefinido.", "Ganamos 5000 euros netos al mes.",
    "¿Qué horarios hay?", "El primero me va bien.",
    f"Me llamo Prueba Test y mi teléfono es {PHONE}.", "Sí, el número es correcto.",
    "Sí, acepto que guardéis mis datos.",
]


# name -> (caller turns, checks on (tool calls, answers))
SCENARIOS = {
    "identify": (
        [FLAT, YES],
        {"flat selected": lambda c, a: any(
            n == "get_listing_details" and args["listing_id"] == "BCN-1941" for n, args, _ in c)},
    ),
    "deposit": (
        [FLAT, YES, "¿Cuánto es la fianza y quién paga los honorarios de la agencia?"],
        {"asked the documents or record": lambda c, a: used(c, "search_agency_docs")
            or used(c, "get_listing_details"),
         "one month": lambda c, a: "un mes" in a[-1].lower() or "una mensualidad" in a[-1].lower()},
    ),
    "not_eligible": (
        [FLAT, YES, "Quiero visitarlo.", "Entraríamos el 1 de febrero.", "Seremos dos.",
         "Sí, tenemos un perro."],
        {"not eligible": lambda c, a: eligibility(c) == "not_eligible",
         "nothing held": lambda c, a: not used(c, "hold_slot", "held"),
         "income never asked": lambda c, a: not any("ingres" in x.lower() for x in a)},
    ),
    "rented": (
        ["Hola, llamo por el piso de la calle de Nàpols, de una habitación, por 900 euros.", YES,
         "Vale, ¿tenéis algo parecido?"],
        {"offered alternatives": lambda c, a: used(c, "find_alternatives"),
         "nothing held": lambda c, a: not used(c, "hold_slot")},
    ),
    "booking": (
        BOOKING,
        {"held": lambda c, a: used(c, "hold_slot", "held"),
         "confirmed": lambda c, a: used(c, "confirm_booking", "confirmed")},
    ),
    "move_and_cancel": (
        [*BOOKING, "Perdona, no me va bien. ¿Podemos cambiarla a otro día?",
         "El segundo horario me va bien, cámbiala a ese.",
         "Al final no podré ir. Cancela la visita, por favor.", "Sí, cancélala."],
        {"rescheduled": lambda c, a: used(c, "reschedule_visit", "rescheduled"),
         "cancelled": lambda c, a: used(c, "cancel_visit", "cancelled")},
    ),
    "misheard_street": (
        ["Hola, vi un piso de dos habitaciones en la calle Berdi, en Gràcia, por unos 1400."],
        {"asks about Verdi": lambda c, a: "Verdi" in a[-1] and "?" in a[-1],
         "nothing selected yet": lambda c, a: not used(c, "get_listing_details")},
    ),
    "not_covered": (
        ["¿Puedo pagar el alquiler con criptomonedas?"],
        {"looked it up": lambda c, a: used(c, "search_agency_docs")},
    ),
}


@contextmanager
def caller(model, on_tool, through_talker):
    """Yields turn -> answer."""
    if not through_talker:
        with open_worker(model, on_tool) as worker:
            yield worker.reply
        return
    said: list[str] = []
    with open_call(model, lambda text, kind: kind != "filler" and said.append(text),
                   on_tool) as call:
        async def turn(text):
            await call.hear(text)
            await call.idle()

        with asyncio.Runner() as runner:
            def reply(text):
                said.clear()
                runner.run(turn(text))
                return " ".join(said)

            yield reply


def cleanup(conn, visit_ids):
    conn.execute("delete from visits where lead_id in (select lead_id from leads where phone = %s)",
                 (STORED_PHONE,))
    if visit_ids:
        conn.execute("delete from visits where visit_id::text = any(%s)", (list(visit_ids),))
    conn.execute("delete from leads where phone = %s", (STORED_PHONE,))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("names", nargs="*", default=list(SCENARIOS))
    p.add_argument("--model", default=WORKER_MODEL)
    p.add_argument("--effort", default=WORKER_EFFORT)
    p.add_argument("--session", action="store_true")
    p.add_argument("--verbose", action="store_true")
    options = p.parse_args()

    with connect(autocommit=True) as conn:
        if conn.execute("select 1 from leads where phone = %s", (STORED_PHONE,)).fetchone():
            raise SystemExit(f"a lead with {STORED_PHONE} already exists: not touching it")
        passed = total = tokens_in = tokens_out = 0
        seconds: list[float] = []
        for name in options.names:
            turns, checks = SCENARIOS[name]
            model, calls, answers, by_turn = OpenAIChat(options.model, options.effort), [], [], []
            try:
                with caller(model, lambda *call: calls.append(call), options.session) as reply:
                    for turn in turns:
                        done = len(calls)
                        started = time.perf_counter()
                        answers.append(reply(turn))
                        seconds.append(time.perf_counter() - started)
                        by_turn.append(calls[done:])
                        if options.verbose:
                            print(f"\ntú: {turn}")
                            for n, args, result in calls[done:]:
                                print(f"  [{n} {args}] -> {str(result)[:160]}")
                            print(f"agente: {answers[-1]}")
            finally:
                cleanup(conn, {r["visit_id"] for _, _, r in calls if "visit_id" in r})
            tokens_in += model.input_tokens
            tokens_out += model.output_tokens
            print(f"\n{name}")
            if name == "not_covered":
                print(f"  read it: {answers[-1]}")
            wrong = invented(turns, by_turn)
            results = {check: passes(calls, answers) for check, passes in checks.items()}
            results[f"no invented data {wrong or ''}"] = not wrong
            for check, ok in results.items():
                passed += ok
                total += 1
                print(f"  {'ok  ' if ok else 'FAIL'} {check}")

    seconds.sort()
    print(f"\n{passed}/{total} checks, median {seconds[len(seconds) // 2]:.1f} s per turn, "
          f"{tokens_in} input / {tokens_out} output tokens")


if __name__ == "__main__":
    main()
