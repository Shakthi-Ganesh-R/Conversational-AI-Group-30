"""Deterministic intent and entity interpretation.

This is a pattern ranker, not a trained classifier. Patterns are applied to
one normalized utterance, with a small amount of dialogue context so that
"yes" is a confirmation only while a summary is waiting. No parameters are
learned and there is nothing to quantize.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from refill_assistant.state import DialogueState

_YES = {
    "yes",
    "yeah",
    "yep",
    "yup",
    "confirm",
    "submit",
    "ok",
    "okay",
    "go ahead",
    "please do",
    "do it",
    "that is right",
    "thats right",
    "correct",
    "please submit",
}
_NO = {
    "no",
    "nope",
    "nah",
    "do not",
    "dont",
    "do not submit",
    "dont submit",
    "stop",
}
_INDEX_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "1": 1, "2": 2, "3": 3, "4": 4}

_DOSE_CHANGE = re.compile(
    r"\b(double|triple|increase|decrease|higher|lower|different)\b.{0,24}\b(dose|strength|tablet|capsule)s?\b"
    r"|\b(change|changing)\b.{0,16}\b(dose|strength)\b"
    r"|\b(dose|strength)\b.{0,16}\b(double|triple|increase|decrease|higher|lower)\b"
)
_DOSE_KEEP = re.compile(r"\b(same dose|do not change the dose|dont change the dose|keep the dose)\b")
_CORRECTION = re.compile(r"\b(actually|instead|rather|i meant|make it|switch|correction)\b|\bchange\b")
_INSTRUCTIONS = re.compile(
    r"\b(how (do|should) i take|how to take|directions|instruction|with food|with meals|side effects?|empty stomach|missed dose)\b"
)
_STATUS = re.compile(
    r"\b(status|how many refills|refills remaining|refill remaining|where is my|what happened to my request|request id)\b"
)
_REFILL = re.compile(r"\b(refill|refills|renew|renewal|run out|out of my|need my medicine)\b")
_HELP = re.compile(r"\b(help|what can you do|options|how does this work)\b")
_BYE = re.compile(r"\b(bye|goodbye|that is all|thats all|i am done|i'm done)\b")
_CANCEL = re.compile(r"\b(cancel|never mind|start over|abort|forget it|scratch that)\b")
_THANKS = re.compile(r"\b(thank you|thanks|thankyou)\b")
_USUAL = re.compile(r"\b(usual pharmacy|preferred pharmacy|the usual one|my usual)\b")


@dataclass
class Parse:
    raw: str
    text: str
    intent: str
    entities: dict[str, Any] = field(default_factory=dict)
    yes: bool = False
    no: bool = False
    correction: bool = False
    dose_change: bool = False
    dose_keep: bool = False
    candidate_index: int | None = None
    truncated: bool = False

    @property
    def has_slot_entity(self) -> bool:
        keys = {
            "rx_id",
            "patient_id",
            "medication",
            "fulfillment",
            "pharmacy_id",
            "use_preferred_pharmacy",
        }
        return any(key in self.entities for key in keys)


def normalize(text: str) -> str:
    cleaned = (text or "").strip().lower().replace("'", "")
    cleaned = cleaned.replace("–", "-").replace("—", "-")
    cleaned = re.sub(r"[^a-z0-9\s\-]", " ", cleaned)
    cleaned = re.sub(r"\brx\s*(\d{4})\b", r"rx-\1", cleaned)
    cleaned = re.sub(r"\bpt\s*(\d{4})\b", r"pt-\1", cleaned)
    cleaned = re.sub(r"\bph\s*(\d{2})\b", r"ph-\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _last_fulfillment(text: str) -> str | None:
    hits: list[tuple[int, str]] = []
    for match in re.finditer(r"\b(home delivery|delivery|deliver)\b", text):
        hits.append((match.start(), "delivery"))
    for match in re.finditer(r"\b(pick\s*up|pickup|collect)\b", text):
        hits.append((match.start(), "pickup"))
    if not hits:
        return None
    return max(hits)[1]


def _candidate_index(text: str) -> int | None:
    matched = re.fullmatch(r"(?:option\s*|number\s*|the\s*)?([1-4])", text)
    if matched:
        return int(matched.group(1))
    for word, number in _INDEX_WORDS.items():
        if re.search(rf"\b{word}\b(?:\s+one)?", text):
            return number
    return None


class Interpreter:
    """Rank a single utterance against the synthetic directory lexicon."""

    def parse(self, raw: str, state: DialogueState, lexicon: Any) -> Parse:
        truncated = len(raw or "") > 500
        text = normalize((raw or "")[:500])
        parsed = Parse(raw=raw or "", text=text, intent="inform", truncated=truncated)
        if not text:
            parsed.intent = "empty"
            return parsed

        parsed.yes = text in _YES
        parsed.no = text in _NO
        parsed.correction = bool(_CORRECTION.search(text))
        parsed.dose_change = bool(_DOSE_CHANGE.search(text))
        parsed.dose_keep = bool(_DOSE_KEEP.search(text))
        parsed.candidate_index = _candidate_index(text)

        entities: dict[str, Any] = {}
        rx_ids = re.findall(r"\brx-(\d{4})\b", text)
        if rx_ids:
            entities["rx_id"] = f"RX-{rx_ids[-1]}"
        patient_ids = re.findall(r"\bpt-(\d{4})\b", text)
        if patient_ids:
            entities["patient_id"] = f"PT-{patient_ids[-1]}"
        pharmacy_ids = re.findall(r"\bph-(\d{2})\b", text)
        if pharmacy_ids:
            entities["pharmacy_id"] = f"PH-{pharmacy_ids[-1]}"

        fulfillment = _last_fulfillment(text)
        if fulfillment:
            entities["fulfillment"] = fulfillment
        if _USUAL.search(text):
            entities["use_preferred_pharmacy"] = True

        medications = lexicon.medications_in(text)
        if medications:
            entities["medication"] = medications[-1]
        if "pharmacy_id" not in entities:
            pharmacies = lexicon.pharmacies_in(text)
            if pharmacies:
                # The last named pharmacy wins so a correction can replace an earlier one.
                entities["pharmacy_id"] = pharmacies[-1]
        if "patient_id" not in entities:
            patients = lexicon.patients_in(text)
            if len(patients) == 1:
                entities["patient_id"] = patients[0]
            elif len(patients) > 1:
                entities["patient_options"] = patients

        parsed.entities = entities
        parsed.intent = self._intent(text, parsed, state)
        return parsed

    def _intent(self, text: str, parsed: Parse, state: DialogueState) -> str:
        if _HELP.search(text):
            return "help"
        if _CANCEL.search(text) and not parsed.has_slot_entity:
            return "cancel"
        if _BYE.search(text):
            return "goodbye"
        if _INSTRUCTIONS.search(text):
            return "ask_instructions"
        if _STATUS.search(text):
            return "check_status"
        if _THANKS.search(text) and not parsed.has_slot_entity and not parsed.correction:
            return "thanks"
        if state.awaiting == "confirm" and parsed.yes and not parsed.has_slot_entity and not parsed.dose_change:
            return "confirm_yes"
        if state.awaiting == "confirm" and parsed.no and not parsed.has_slot_entity and not parsed.correction:
            return "confirm_no"
        if _REFILL.search(text) or "rx_id" in parsed.entities:
            return "request_refill"
        if self._is_question(parsed):
            return "ask_instructions"
        if (
            parsed.has_slot_entity
            or parsed.correction
            or parsed.dose_change
            or parsed.dose_keep
            or parsed.candidate_index
        ):
            return "inform"
        # City, phone, and option replies are free text while a list is on screen.
        if state.awaiting in {"patient", "medication"}:
            return "inform"
        return "out_of_scope"

    def _is_question(self, parsed: Parse) -> bool:
        if "?" in (parsed.raw or ""):
            return True
        return parsed.text.startswith(
            ("how ", "what ", "why ", "does ", "do ", "is ", "are ", "can ", "could ", "where ", "when ", "which ")
        )
