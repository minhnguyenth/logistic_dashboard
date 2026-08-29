"""Turning what a user typed into what the database stores."""

import pytest

from backend.orchestration.resolver import normalise, resolve_value

CARRIERS = ["DHL", "DPD", "FedEx", "GLS", "LaserShip", "OnTrac", "Royal Mail", "UPS", "USPS"]
REGIONS = ["EU", "UK", "US-C", "US-E", "US-W"]
CATEGORIES = ["BOOK", "BRUSH", "CRAYON", "MARKER", "PAINT", "PAPER", "PENCIL", "STICKER"]


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("FedEx", "FedEx"),
        ("fedex", "FedEx"),
        ("  FEDEX  ", "FedEx"),
        ("federal express", "FedEx"),
        ("fed ex", "FedEx"),
        ("united parcel service", "UPS"),
        ("royalmail", "Royal Mail"),
        ("royal mail", "Royal Mail"),
    ],
)
def test_carrier_wording_resolves_to_the_stored_value(typed, expected):
    assert resolve_value(typed, CARRIERS).value == expected


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("us east", "US-E"),
        ("east coast", "US-E"),
        ("US-W", "US-W"),
        ("midwest", "US-C"),
        ("europe", "EU"),
        ("united kingdom", "UK"),
        ("britain", "UK"),
    ],
)
def test_region_wording_resolves_to_the_stored_code(typed, expected):
    assert resolve_value(typed, REGIONS).value == expected


@pytest.mark.parametrize("typed", ["crayons", "crayon", "CRAYON", "crayon category"])
def test_plural_and_casing_resolve_to_the_stored_category(typed):
    assert resolve_value(typed, CATEGORIES).value == "CRAYON"


def test_an_unknown_value_resolves_to_nothing_rather_than_a_guess():
    resolution = resolve_value("Yodel", CARRIERS)

    assert resolution.value is None
    assert resolution.candidates == []


def test_an_ambiguous_prefix_returns_candidates_instead_of_picking_one():
    resolution = resolve_value("pa", CATEGORIES)

    assert resolution.value is None
    assert resolution.candidates == ["PAINT", "PAPER"]


def test_an_alias_that_is_not_in_the_allowed_set_does_not_resolve():
    # "midwest" maps to US-C, but if the caller only allows carriers it must not
    # leak a region value through.
    assert resolve_value("midwest", CARRIERS).value is None


def test_normalise_strips_punctuation_and_case():
    assert normalise("  Fed-Ex!  ") == "fed ex"
