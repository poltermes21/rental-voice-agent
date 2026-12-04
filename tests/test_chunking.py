from rental_agent.ingestion.chunking import (
    MAX_UNIT_TOKENS,
    MIN_CHUNK_TOKENS,
    OVERLAP_TOKENS,
    TARGET_TOKENS,
    chunk_document,
    chunk_text,
    hard_split,
    n_tokens,
    split_sentences,
)


def sentence(i: int) -> str:
    return f"Sentence number {i} explains one rule of the lease in some detail."


def paragraph(start: int, n: int) -> str:
    return " ".join(sentence(i) for i in range(start, start + n))


def test_empty_text_gives_no_chunks():
    assert chunk_text("") == []
    assert chunk_text("  \n\n  ") == []


def test_short_section_is_a_single_chunk():
    text = "First short paragraph.\n\nSecond short paragraph."
    assert chunk_text(text) == [text]


def test_short_paragraphs_are_packed_together():
    text = "\n\n".join(f"Short paragraph {i} with a few words." for i in range(10))
    assert len(chunk_text(text)) == 1


def test_long_text_is_split_and_nothing_is_lost():
    text = "\n\n".join(paragraph(i * 5, 5) for i in range(12))
    chunks = chunk_text(text)
    assert len(chunks) > 1
    joined = " ".join(chunks)
    assert all(sentence(i) in joined for i in range(60))


def test_chunks_respect_the_size_budget():
    text = "\n\n".join(paragraph(i * 5, 5) for i in range(12))
    for chunk in chunk_text(text):
        assert n_tokens(chunk) <= TARGET_TOKENS + MAX_UNIT_TOKENS


def test_long_paragraph_is_split_on_sentence_boundaries():
    chunks = chunk_text(paragraph(0, 80))
    assert len(chunks) > 1
    for chunk in chunks:
        assert chunk.endswith("detail.")
        assert chunk.startswith("Sentence number")


def test_consecutive_chunks_overlap():
    chunks = chunk_text(paragraph(0, 80))
    for previous, following in zip(chunks, chunks[1:]):
        last_sentence = split_sentences(previous)[-1]
        assert last_sentence in following
        assert n_tokens(last_sentence) <= OVERLAP_TOKENS


def test_tiny_final_chunk_is_merged_into_the_previous_one():
    for n in range(15, 60):
        chunks = chunk_text(paragraph(0, n))
        if len(chunks) > 1:
            first_new = chunks[-1]
            assert n_tokens(first_new) >= MIN_CHUNK_TOKENS


def test_text_without_punctuation_falls_back_to_hard_split():
    text = " ".join(f"word{i}" for i in range(3000))
    chunks = chunk_text(text)
    assert len(chunks) > 1
    assert all(n_tokens(c) <= MAX_UNIT_TOKENS + OVERLAP_TOKENS + TARGET_TOKENS for c in chunks)
    assert len(hard_split(text, MAX_UNIT_TOKENS)) > 1


def test_sentence_splitter_keeps_abbreviations_together():
    assert split_sentences("See art. 36 of the LAU. It applies to leases.") == [
        "See art. 36 of the LAU.",
        "It applies to leases.",
    ]


def test_sentence_splitter_does_not_treat_words_ending_in_no_as_abbreviations():
    assert len(split_sentences("The flat has a piano. The owner agrees.")) == 2


def test_chunk_document_prefixes_title_and_section():
    chunks = chunk_document("Doc Title", [("Section A", "Body text.")])
    assert chunks[0].content == "Doc Title\nSection A\nBody text."
    assert chunks[0].section == "Section A"


def test_chunk_document_without_headings():
    chunks = chunk_document("Doc Title", [(None, "Body text.")])
    assert chunks[0].content == "Doc Title\nBody text."
