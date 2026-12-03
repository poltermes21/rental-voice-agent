from rental_agent.tools.search_agency_docs import search_agency_docs


class FakeRepo:
    def __init__(self, *distances):
        self.rows = [{"distance": d} for d in distances]

    def nearest(self, query_vector, limit):
        return self.rows[:limit]


def test_unrelated_passages_are_dropped():
    result = search_agency_docs("deposit?", FakeRepo(0.4, 0.70, 0.71), lambda t: [0.0])
    assert [p["distance"] for p in result] == [0.4, 0.70]


def test_nothing_relevant_gives_an_empty_list():
    assert search_agency_docs("weather?", FakeRepo(0.8, 0.9), lambda t: [0.0]) == []


def test_blank_question_does_not_call_the_embedding_model():
    def fail(text):
        raise AssertionError("should not embed")

    assert search_agency_docs("  ", FakeRepo(0.1), fail) == []
