"""Resolve user wording to stored values.

Value linking is its own failure mode: a question naming "Federal Express" or
"the east coast" is answerable, but only once it is mapped to `FedEx` and
`US-E`. Resolution is separate from execution so an unresolvable value becomes a
clarification rather than a filter that silently matches nothing.

Anything that cannot be resolved returns nothing. Guessing is what produces a
confident answer to the wrong question.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

#: Only where stored values differ from common wording. Exact and
#: case-insensitive matching is handled generically, so those need no entries.
ALIASES: dict[str, str] = {
    "us east": "US-E",
    "east us": "US-E",
    "east coast": "US-E",
    "us west": "US-W",
    "west us": "US-W",
    "west coast": "US-W",
    "us central": "US-C",
    "central us": "US-C",
    "midwest": "US-C",
    "europe": "EU",
    "european union": "EU",
    "united kingdom": "UK",
    "great britain": "UK",
    "britain": "UK",
    "federal express": "FedEx",
    "fed ex": "FedEx",
    "united parcel service": "UPS",
    "royalmail": "Royal Mail",
    "usps mail": "USPS",
}

_PUNCTUATION = re.compile(r"[^a-z0-9]+")
_TRAILING_NOUNS = (" category", " categories", " carrier", " region", " warehouse")


@dataclass(frozen=True)
class Resolution:
    value: str | None = None
    candidates: list[str] = field(default_factory=list)


def normalise(raw: str) -> str:
    return _PUNCTUATION.sub(" ", raw.strip().lower()).strip()


def _singular(value: str) -> str:
    return value[:-1] if len(value) > 3 and value.endswith("s") else value


def resolve_value(raw: str, allowed: list[str]) -> Resolution:
    """Map `raw` onto one of `allowed`, or report why it could not be."""
    if not raw:
        return Resolution()

    by_normal = {normalise(value): value for value in allowed}
    text = normalise(raw)

    for suffix in _TRAILING_NOUNS:
        if text.endswith(normalise(suffix)):
            text = text[: -len(normalise(suffix))].strip()

    if text in by_normal:
        return Resolution(value=by_normal[text])

    # An alias only counts when its target is one of the values on offer.
    alias = ALIASES.get(text)
    if alias and alias in allowed:
        return Resolution(value=alias)

    singular = _singular(text)
    if singular in by_normal:
        return Resolution(value=by_normal[singular])

    prefixed = sorted(v for n, v in by_normal.items() if n.startswith(singular))
    if len(prefixed) == 1:
        return Resolution(value=prefixed[0])
    if len(prefixed) > 1:
        return Resolution(candidates=prefixed)

    return Resolution()
