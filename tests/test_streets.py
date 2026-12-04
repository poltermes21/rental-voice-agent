from rental_agent.tools.streets import StreetMatch, bare_name, match_street

STREETS = [
    "Carrer de Verdi", "Torrent de l'Olla", "Carrer Gran de Gràcia",
    "Carrer de la Providència", "Avinguda de Gaudí", "Carrer de Sardenya",
]


def test_bare_name_drops_type_and_articles():
    assert bare_name("Carrer de la Providència") == "providencia"
    assert bare_name("Torrent de l'Olla") == "olla"
    assert bare_name("La Rambla") == "rambla"


def test_exact_name_is_certain_with_or_without_type():
    for said in ("Verdi", "calle Verdi", "carrer de Verdi"):
        assert match_street(said, STREETS) == StreetMatch(["Carrer de Verdi"])


def test_resemblance_asks_for_confirmation():
    assert match_street("Berdi", STREETS) == StreetMatch(["Carrer de Verdi"], approximate=True)
    assert match_street("Cerdeña", STREETS) == StreetMatch(["Carrer de Sardenya"], approximate=True)


def test_several_close_names_are_all_offered():
    match = match_street("Martin", ["Carrer de Marti", "Carrer de Marina", "Carrer de Verdi"])
    assert match.approximate
    assert match.streets == ["Carrer de Marti", "Carrer de Marina"]


def test_unrelated_name_is_unknown():
    assert match_street("Melbourne", STREETS) == StreetMatch([])
    assert match_street("", STREETS) == StreetMatch([])
