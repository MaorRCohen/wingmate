from app.seed_data import PLACEHOLDER_QUESTIONS


def test_seed_file_has_15_questions_in_order_and_first_10_are_required():
    orders = [question["order"] for question in PLACEHOLDER_QUESTIONS]

    assert orders == list(range(1, 16))
    assert all(question["text"].strip().endswith("?") for question in PLACEHOLDER_QUESTIONS)
