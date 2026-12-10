"""Keyword retrieval over the sample medication guide.

Each guide entry is a small document. The score is the size of the token
overlap with the question, plus a bonus when the document is about the
medication already in the dialogue frame. The returned document id is the
citation. There is no embedding model.

Empty or non-text queries return no hit. A few everyday paraphrases
(food/meals, night/bedtime, forgot/missed) are expanded before scoring.
When a medication is already known, a different medicine's guide is not
returned in its place.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

_STOP = {
    "a",
    "an",
    "the",
    "i",
    "me",
    "my",
    "you",
    "your",
    "it",
    "this",
    "that",
    "to",
    "of",
    "for",
    "and",
    "or",
    "with",
    "how",
    "should",
    "do",
    "does",
    "please",
    "can",
    "could",
    "what",
    "is",
    "are",
    "be",
    "on",
    "in",
    "about",
}


# Query words that do not appear in the guide, mapped to the words that do.
_EXPANSIONS = {
    "food": "meals",
    "foods": "meals",
    "meal": "meals",
    "night": "bedtime",
    "evening": "bedtime",
    "nightly": "bedtime",
    "forget": "missed",
    "forgot": "missed",
    "forgotten": "missed",
    "pill": "dose",
    "pills": "dose",
    "tablet": "dose",
    "tablets": "dose",
    "capsule": "dose",
    "capsules": "dose",
    "nausea": "upset",
    "nauseous": "upset",
}


def _tokens(text: str) -> set[str]:
    if not isinstance(text, str):
        return set()
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {word for word in words if len(word) > 2 and word not in _STOP}


def _query_tokens(text: str) -> set[str]:
    tokens = _tokens(text)
    expanded = set(tokens)
    for token in tokens:
        extra = _EXPANSIONS.get(token)
        if extra:
            expanded.add(extra)
    return expanded


@dataclass(frozen=True)
class GuideHit:
    doc_id: str
    title: str
    medication: str
    text: str
    score: int


class GuideRetriever:
    def __init__(self, path: Path):
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Missing medication guide: {path}")
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Medication guide is not valid JSON: {path}") from exc
        if not isinstance(raw, list):
            raise ValueError(f"Expected a list of guide entries in {path}")
        self.docs = []
        seen: set[str] = set()
        for number, item in enumerate(raw, start=1):
            if not isinstance(item, dict):
                raise ValueError(f"Guide entry {number} is not an object")
            for field in ("id", "title", "medication", "text"):
                value = item.get(field)
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"Guide entry {number} is missing {field}")
            if item["id"] in seen:
                raise ValueError(f"Duplicate guide id: {item['id']}")
            seen.add(item["id"])
            self.docs.append(
                {
                    **item,
                    "tokens": _tokens(item["title"] + " " + item["text"]),
                }
            )

    def search(self, query: str, medication: str | None = None) -> GuideHit | None:
        if not isinstance(query, str) or not query.strip():
            return None
        if isinstance(medication, str) and medication.strip():
            selected = medication.strip().lower()
        else:
            selected = None
        raw_tokens = _tokens(query)
        query_tokens = _query_tokens(query)
        if not query_tokens:
            return None
        best: GuideHit | None = None
        for doc in self.docs:
            doc_medication = doc["medication"].lower()
            # Keep the policy note available, but do not answer with another medicine.
            # Paraphrases apply to medication guides only, so a synonym such as
            # "pill" does not latch onto the word "dose" in the release policy.
            if selected and doc_medication not in {selected, "policy"}:
                continue
            tokens = raw_tokens if doc_medication == "policy" else query_tokens
            overlap = len(tokens & doc["tokens"])
            if overlap == 0:
                continue
            score = overlap + (2 if selected and doc_medication == selected else 0)
            hit = GuideHit(doc["id"], doc["title"], doc["medication"], doc["text"], score)
            if best is None or hit.score > best.score:
                best = hit
        return best
