import pytest

from rental_agent.tools.zones import match_zone, resolve_zone

CATALOGUE = {
    "Gràcia": ["El Camp d'En Grassot i Gràcia Nova", "El Coll", "Vila de Gràcia"],
    "Ciutat Vella": ["El Gòtic", "El Raval", "Sant Pere - Santa Caterina i la Ribera"],
    "Eixample": ["L'Antiga Esquerra de l'Eixample", "La Dreta de l'Eixample", "Sant Antoni"],
    "Sants-Montjuïc": ["El Poble Sec - Parc de Montjuïc", "Sants", "Sants - Badal"],
    "Sant Martí": ["El Poblenou", "La Vila Olímpica del Poblenou"],
}
GRACIA = ["El Camp d'En Grassot i Gràcia Nova", "El Coll", "Vila de Gràcia"]


@pytest.mark.parametrize("query", ["Gràcia", "gracia", "GRACIA", "in the Gracia area"])
def test_district_ignores_accents_case_and_fillers(query):
    assert resolve_zone(query, CATALOGUE) == GRACIA


def test_exact_neighbourhood_wins_over_partial_matches():
    assert resolve_zone("Sants", CATALOGUE) == ["Sants"]
    assert resolve_zone("Raval", CATALOGUE) == ["El Raval"]


def test_part_of_a_name_matches_every_neighbourhood_containing_it():
    assert resolve_zone("Esquerra Eixample", CATALOGUE) == ["L'Antiga Esquerra de l'Eixample"]
    assert resolve_zone("Montjuic", CATALOGUE) == sorted(CATALOGUE["Sants-Montjuïc"])


@pytest.mark.parametrize("query, expected", [
    ("the Gothic Quarter", "El Gòtic"),
    ("El Born", "Sant Pere - Santa Caterina i la Ribera"),
    ("Olympic Village", "La Vila Olímpica del Poblenou"),
])
def test_aliases(query, expected):
    assert resolve_zone(query, CATALOGUE) == [expected]


def test_transcription_errors_are_tolerated():
    assert resolve_zone("Grassia", CATALOGUE) == GRACIA
    assert resolve_zone("Poble Nou", CATALOGUE) == ["El Poblenou"]


@pytest.mark.parametrize("query", ["Madrid", "", "the area", "xyz"])
def test_unknown_places_return_nothing(query):
    assert resolve_zone(query, CATALOGUE) == []


@pytest.mark.parametrize("query", ["Gràcia", "gracia", "El Born", "Raval", "Montjuic"])
def test_certain_matches_need_no_confirmation(query):
    assert match_zone(query, CATALOGUE).approximate is None


@pytest.mark.parametrize("query, expected", [
    ("Pobla Sec", "El Poble Sec - Parc de Montjuïc"),
    ("borne", "Sant Pere - Santa Caterina i la Ribera"),
])
def test_resemblance_matches_are_flagged_for_confirmation(query, expected):
    match = match_zone(query, CATALOGUE)
    assert match.neighbourhoods == [expected]
    assert match.approximate


def test_silent_h_beats_a_closer_spelling():
    catalogue = {"D": ["Horta", "Porta", "Les Corts"]}
    assert match_zone("Orta", catalogue).neighbourhoods == ["Horta"]
    assert resolve_zone("Las Corts", catalogue) == ["Les Corts"]
