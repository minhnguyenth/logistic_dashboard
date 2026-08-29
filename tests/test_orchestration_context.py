"""Prompt and guard construction."""

from datetime import date

import pytest

from backend.analytics.metrics import DEFINITIONS
from backend.analytics.timewindow import DatasetBounds
from backend.orchestration.context import (
    build_system_prompt,
    detect_ambiguity,
    detect_unsupported,
)

BOUNDS = DatasetBounds(first_order_date=date(2025, 1, 1), last_order_date=date(2025, 12, 30))
VALUES = {"carrier": ["DHL", "USPS"], "region": ["EU", "UK"]}


def test_prompt_takes_the_anchor_from_the_data_not_a_literal():
    other = DatasetBounds(first_order_date=date(2024, 1, 1), last_order_date=date(2024, 6, 30))

    assert "2025-12-30" in build_system_prompt(BOUNDS, VALUES)
    assert "2024-06-30" in build_system_prompt(other, VALUES)
    assert "2025-12-30" not in build_system_prompt(other, VALUES)


def test_prompt_lists_every_shipped_metric_rather_than_a_copy():
    prompt = build_system_prompt(BOUNDS, VALUES)

    for definition in DEFINITIONS.values():
        assert definition.key.value in prompt


def test_prompt_states_that_question_text_is_untrusted():
    assert "untrusted" in build_system_prompt(BOUNDS, VALUES)


@pytest.mark.parametrize(
    ("question", "fragment"),
    [
        ("Which carrier violated SLA?", "SLA"),
        ("What is the promised delivery date?", "promised-delivery"),
        ("Show profit by category", "cost"),
        ("What is our inventory on hand?", "inventory"),
        ("Warehouse capacity by region", "capacity"),
        ("Revenue after discount by month", "gross"),
    ],
)
def test_unsupported_concepts_are_named_with_a_reason(question, fragment):
    reason = detect_unsupported(question)

    assert reason is not None and fragment.lower() in reason.lower()


def test_an_answerable_question_is_not_flagged_unsupported():
    assert detect_unsupported("Which carrier has the highest delay rate?") is None


def test_vague_questions_ask_rather_than_pick_a_metric():
    reason, options = detect_ambiguity("Who is the best carrier?")

    assert "best" in reason.lower()
    assert any("delay rate" in option for option in options)


def test_a_specific_question_is_not_flagged_ambiguous():
    assert detect_ambiguity("Which carrier has the highest delay rate?") is None
