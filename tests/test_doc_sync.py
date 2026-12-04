from rental_agent.ingestion.doc_sync import content_hash, plan_sync


def test_classifies_added_updated_unchanged_and_removed():
    plan = plan_sync(
        {"fees": "new", "deposit": "same", "pets": "x"},
        {"fees": "old", "deposit": "same", "faq": "y"},
    )
    assert plan.added == ["pets"]
    assert plan.updated == ["fees"]
    assert plan.unchanged == ["deposit"]
    assert plan.removed == ["faq"]
    assert plan.failed == []


def test_failed_document_is_not_removed():
    plan = plan_sync({"fees": None}, {"fees": "old"})
    assert plan.failed == ["fees"]
    assert plan.removed == []
    assert plan.updated == []


def test_hash_changes_with_content_and_model():
    base = content_hash("m1", ["a", "b"])
    assert base == content_hash("m1", ["a", "b"])
    assert base != content_hash("m1", ["a", "c"])
    assert base != content_hash("m2", ["a", "b"])
    assert base != content_hash("m1", ["ab"])
