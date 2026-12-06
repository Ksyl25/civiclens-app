"""Suggest an incident category from an Azure Vision result and a description."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class Category(StrEnum):
    WASTE = "dechets"
    ROAD = "chaussee"
    LIGHTING = "eclairage"
    SIDEWALK = "trottoir"


DESCRIPTION_TERMS = {
    Category.WASTE: ("dechets", "depot sauvage", "ordures", "encombrants"),
    Category.ROAD: ("nid de poule", "nids de poule", "trou dans la route", "chaussee degradee"),
    Category.LIGHTING: ("lampadaire en panne", "lampadaire eteint", "eclairage en panne"),
    Category.SIDEWALK: ("trottoir casse", "dalle soulevee", "trottoir endommage"),
}

VISION_TERMS = {
    Category.WASTE: frozenset({"garbage", "trash", "litter", "dumping"}),
    Category.ROAD: frozenset({"pothole", "road damage"}),
    Category.LIGHTING: frozenset(),
    Category.SIDEWALK: frozenset({"broken sidewalk", "damaged sidewalk"}),
}


@dataclass(frozen=True)
class VisionTag:
    name: str
    confidence: float


@dataclass(frozen=True)
class Suggestion:
    category: Category
    evidence: tuple[str, ...]


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(re.findall(r"\w+", without_accents))


def suggest_category(description: str, tags: Iterable[VisionTag]) -> Suggestion | None:
    description_words = f" {normalize(description)} "
    matches = {category: [] for category in Category}

    for category, terms in DESCRIPTION_TERMS.items():
        matches[category].extend(
            term for term in terms if f" {term} " in description_words
        )

    for tag in tags:
        normalized_tag = normalize(tag.name)
        if tag.confidence >= 0.75:
            for category, terms in VISION_TERMS.items():
                if normalized_tag in terms:
                    matches[category].append(tag.name)

    candidates = [
        Suggestion(category, tuple(dict.fromkeys(evidence)))
        for category, evidence in matches.items()
        if evidence
    ]
    return candidates[0] if len(candidates) == 1 else None
