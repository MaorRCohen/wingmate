from app.seed_data import PLACEHOLDER_NOTE, PLACEHOLDER_QUESTIONS, PLACEHOLDER_RESEARCH_DOCS


def test_seed_file_has_15_questions_in_order_and_first_10_are_required():
    orders = [question["order"] for question in PLACEHOLDER_QUESTIONS]

    assert orders == list(range(1, 16))
    assert all(question["text"].strip().endswith("?") for question in PLACEHOLDER_QUESTIONS)


def test_seed_research_library_is_3_synthetic_placeholders_without_urls():
    assert len(PLACEHOLDER_RESEARCH_DOCS) == 3
    for doc in PLACEHOLDER_RESEARCH_DOCS:
        assert PLACEHOLDER_NOTE in doc["title"]
        assert doc["publisher"] == PLACEHOLDER_NOTE
        assert doc["evidence_level"] == "placeholder"
        assert doc["url"] is None
        assert PLACEHOLDER_NOTE in doc["chunk_text"]
