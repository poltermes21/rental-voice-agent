"""What can be said without the worker. Fixed phrases only: the talker never states facts."""
from rental_agent.tools.zones import normalize

GREETING = "Hola, Urban Nest Barcelona. ¿En qué puedo ayudarte?"
LISTENING = "Sí, te oigo."
WAITING = "Claro, sin prisa."
GOODBYE = "Gracias por llamar. ¡Hasta luego!"
APOLOGY = "Perdona, ha habido un problema. ¿Me lo puedes repetir?"
TOO_SLOW = "Perdona, está tardando más de lo normal. Dame un momento."
FILLERS = {
    "find_listing": "Un momento, busco el piso.",
    "find_alternatives": "Un momento, miro opciones parecidas.",
    "get_availability": "Un momento, miro los horarios.",
    "hold_slot": "Un momento, te guardo ese horario.",
    "confirm_booking": "Un momento, lo estoy confirmando.",
    "search_agency_docs": "Un momento, lo consulto.",
}
FILLER = "Un momento, lo miro."
STILL_WORKING = "Sigo en ello."

# the whole utterance has to match, so that "hola, vi un piso" still reaches the worker
_PHRASES = {
    "greeting": {"hola", "buenas", "buenos dias", "buenas tardes", "buenas noches", "diga"},
    "hearing": {"me oyes", "me escuchas", "estas ahi", "hola me oyes", "sigues ahi"},
    "wait": {"espera", "un momento", "un segundo", "dame un momento", "dame un segundo",
             "espera un momento", "espera un segundo"},
    "repeat": {"como", "perdona", "que has dicho", "puedes repetir", "repite", "repitelo",
               "me lo puedes repetir", "no te he oido", "no te he entendido"},
    "goodbye": {"adios", "hasta luego", "adios gracias", "gracias adios", "gracias hasta luego"},
}
# said while the agent is working, these do not change what was asked
_BACKCHANNEL = {"vale", "ok", "aja", "si", "mhm", "perfecto", "gracias", "de acuerdo"}


def quick_reply(text: str, last_said: str | None) -> str | None:
    """The answer if no worker is needed, else None."""
    said = normalize(text)
    if said in _PHRASES["repeat"]:
        return last_said
    for intent, reply in (("greeting", GREETING), ("hearing", LISTENING),
                          ("wait", WAITING), ("goodbye", GOODBYE)):
        if said in _PHRASES[intent]:
            return reply
    return None


def is_backchannel(text: str) -> bool:
    return normalize(text) in _BACKCHANNEL
