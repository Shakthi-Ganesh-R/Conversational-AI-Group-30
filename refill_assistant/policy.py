"""Dialogue policy.

The policy updates the frame, decides which slot to ask for, and is the only
component allowed to call `submit`. Submission happens after the user accepts
the summary currently stored in `state.pending`. Slot changes discard that
summary so an earlier "yes" cannot confirm a later, different request.
"""

from __future__ import annotations

from typing import Any

from refill_assistant.domain import PharmacyDirectory, Resolution
from refill_assistant.nlu import Interpreter, Parse
from refill_assistant.retrieval import GuideRetriever
from refill_assistant.state import DialogueState


class DialoguePolicy:
    def __init__(self, directory: PharmacyDirectory, retriever: GuideRetriever, interpreter: Interpreter):
        self.directory = directory
        self.retriever = retriever
        self.interpreter = interpreter

    def apply(self, state: DialogueState, raw_text: str) -> Parse:
        parsed = self.interpreter.parse(raw_text, state, self.directory)
        state.turn += 1
        state.payload = {"truncated": parsed.truncated}
        state.history.append({"role": "user", "text": raw_text or ""})

        if parsed.intent == "empty":
            state.act = "empty"
            return parsed
        if parsed.intent == "help":
            state.act = "help"
            return parsed
        if parsed.intent == "goodbye":
            state.act = "goodbye"
            state.stage = "done"
            return parsed
        if parsed.intent == "cancel":
            state.clear_task()
            state.act = "cancelled"
            return parsed
        if parsed.intent == "thanks":
            state.act = "thanks"
            return parsed
        if parsed.intent == "confirm_yes":
            self._submit_pending(state)
            return parsed
        if parsed.intent == "confirm_no":
            state.act = "ask_change"
            return parsed
        if self._consume_candidate(state, parsed):
            return parsed

        self._update_slots(state, parsed)
        if parsed.intent in {"request_refill"} or "fulfillment" in parsed.entities:
            state.flags["mode"] = "refill"
        elif parsed.intent == "ask_instructions" and state.flags.get("mode") != "refill":
            state.flags["mode"] = "info"
        elif parsed.intent == "check_status" and state.flags.get("mode") != "refill":
            state.flags["mode"] = "status"

        if parsed.intent == "ask_instructions":
            self._answer_instructions(state, parsed)
            return parsed
        if parsed.intent == "check_status":
            self._answer_status(state)
            return parsed
        if parsed.yes and not state.awaiting:
            state.act = "no_pending"
            return parsed
        if parsed.intent == "out_of_scope" and not parsed.has_slot_entity:
            state.act = "oos_hold" if self._task_open(state) else "oos"
            return parsed
        self._pursue_refill(state, parsed)
        return parsed

    def _task_open(self, state: DialogueState) -> bool:
        return bool(state.awaiting or state.pending or state.slots)

    def _consume_candidate(self, state: DialogueState, parsed: Parse) -> bool:
        if state.awaiting not in {"patient", "medication"}:
            return False
        if parsed.intent in {"help", "cancel", "goodbye", "ask_instructions", "check_status"}:
            return False
        if state.awaiting == "patient":
            narrowed = self.directory.narrow_patients(state.candidates, parsed.text, parsed.candidate_index)
            if len(narrowed) == 1:
                state.slots["patient_id"] = narrowed[0]["patient_id"]
                state.slots.pop("patient_options", None)
                state.slots.pop("rx_id", None)
                state.candidates = []
                state.awaiting = None
                state.pending = None
                return False
        else:
            narrowed = self.directory.narrow_prescriptions(state.candidates, parsed.text, parsed.candidate_index)
            if len(narrowed) == 1:
                state.slots["rx_id"] = narrowed[0]["rx_id"]
                state.slots["medication"] = narrowed[0]["medication"]
                state.slots.pop("patient_options", None)
                state.candidates = []
                state.awaiting = None
                state.pending = None
                return False
        if parsed.has_slot_entity or parsed.correction:
            state.awaiting = None
            return False
        state.act = "ask_patient" if state.awaiting == "patient" else "ask_medication"
        state.payload.update({"retry": True, "candidates": state.candidates, "truncated": parsed.truncated})
        patient = self.directory.get_patient(state.slots.get("patient_id", ""))
        if patient:
            state.payload["resolution"] = {"patient": self.directory.public_patient(patient)}
        return True

    def _update_slots(self, state: DialogueState, parsed: Parse) -> None:
        entities = parsed.entities
        changed = False
        if entities.get("rx_id") and state.slots.get("rx_id") != entities["rx_id"]:
            state.slots["rx_id"] = entities["rx_id"]
            state.slots.pop("medication", None)
            changed = True
        if entities.get("patient_id") and state.slots.get("patient_id") != entities["patient_id"]:
            state.slots["patient_id"] = entities["patient_id"]
            state.slots.pop("patient_options", None)
            if "rx_id" not in entities:
                state.slots.pop("rx_id", None)
            changed = True
        elif entities.get("patient_options") and not entities.get("patient_id"):
            state.slots["patient_options"] = entities["patient_options"]
            state.slots.pop("patient_id", None)
            if "rx_id" not in entities:
                state.slots.pop("rx_id", None)
            changed = True
        if entities.get("medication") and state.slots.get("medication") != entities["medication"]:
            state.slots["medication"] = entities["medication"]
            if "rx_id" not in entities:
                current = self.directory.get_rx(state.slots.get("rx_id", ""))
                if current is None or current["medication"].lower() != entities["medication"].lower():
                    state.slots.pop("rx_id", None)
            changed = True
        if entities.get("fulfillment") and state.slots.get("fulfillment") != entities["fulfillment"]:
            state.slots["fulfillment"] = entities["fulfillment"]
            changed = True
        if entities.get("pharmacy_id") and state.slots.get("pharmacy_id") != entities["pharmacy_id"]:
            state.slots["pharmacy_id"] = entities["pharmacy_id"]
            state.slots.pop("use_preferred_pharmacy", None)
            changed = True
        elif state.awaiting == "pharmacy" and parsed.candidate_index and not entities.get("pharmacy_id"):
            narrowed = self.directory.narrow_pharmacies(state.candidates, parsed.text, parsed.candidate_index)
            if len(narrowed) == 1 and state.slots.get("pharmacy_id") != narrowed[0]["pharmacy_id"]:
                state.slots["pharmacy_id"] = narrowed[0]["pharmacy_id"]
                changed = True
        if entities.get("use_preferred_pharmacy"):
            state.slots["use_preferred_pharmacy"] = True
            changed = True
        if parsed.dose_change:
            state.flags["dose_change"] = True
            changed = True
        if parsed.dose_keep:
            state.flags["dose_change"] = False
            changed = True
        if changed:
            state.pending = None

    def _answer_instructions(self, state: DialogueState, parsed: Parse) -> None:
        identified = self.directory.identify(state.slots)
        medication = state.slots.get("medication")
        if identified.rx:
            medication = identified.rx["medication"]
        if not medication and not identified.rx:
            self._apply_resolution(state, identified)
            state.payload["purpose"] = "instructions"
            return
        hit = self.retriever.search(parsed.raw, medication)
        state.act = "instructions"
        state.payload.update(
            {
                "rx": identified.rx,
                "medication": medication,
                "guide": None
                if hit is None
                else {"doc_id": hit.doc_id, "title": hit.title, "text": hit.text, "score": hit.score},
                "truncated": parsed.truncated,
            }
        )
        if identified.status == "ambiguous_patient":
            self._remember_choices(state, identified)

    def _answer_status(self, state: DialogueState) -> None:
        identified = self.directory.identify(state.slots)
        rx = identified.rx
        if rx is None and state.last_outcome and not state.slots.get("rx_id"):
            stored = self.directory.get_rx(state.last_outcome["rx_id"])
            if stored:
                rx = self.directory.public_rx(stored)
        if rx is None:
            self._apply_resolution(state, identified)
            state.payload["purpose"] = "status"
            return
        related = [item for item in self.directory.requests if item["rx_id"] == rx["rx_id"]]
        state.act = "status"
        state.payload.update({"rx": rx, "requests": related, "truncated": state.payload.get("truncated", False)})

    def _pursue_refill(self, state: DialogueState, parsed: Parse) -> None:
        resolution = self.directory.resolve(state.slots, state.flags)
        if resolution.status == "need_fulfillment" and state.flags.get("mode") == "info":
            hit = self.retriever.search(f"how to take {resolution.rx['medication']}", resolution.rx["medication"])
            state.act = "instructions"
            state.stage = "start"
            state.awaiting = None
            state.payload.update(
                {
                    "rx": resolution.rx,
                    "medication": resolution.rx["medication"],
                    "guide": None
                    if hit is None
                    else {"doc_id": hit.doc_id, "title": hit.title, "text": hit.text, "score": hit.score},
                }
            )
            return
        self._apply_resolution(state, resolution)
        if parsed.truncated:
            state.payload["truncated"] = True

    def _remember_choices(self, state: DialogueState, resolution: Resolution) -> None:
        state.stage = "collect"
        state.awaiting = resolution.missing_slot
        state.candidates = list(resolution.candidates)
        if resolution.status == "ambiguous_patient":
            state.slots["patient_options"] = [item["patient_id"] for item in resolution.candidates]
            state.slots.pop("patient_id", None)

    def _apply_resolution(self, state: DialogueState, resolution: Resolution) -> None:
        state.payload["resolution"] = resolution.as_dict()
        state.payload["candidates"] = resolution.candidates
        if resolution.rx and resolution.status in {"found", "need_fulfillment", "need_pharmacy", "delivery_unavailable", "ready", "pharmacy_not_found"}:
            state.slots["rx_id"] = resolution.rx["rx_id"]
            state.slots["medication"] = resolution.rx["medication"]
            state.slots["patient_id"] = resolution.rx["patient_id"]
            state.slots.pop("patient_options", None)
        if resolution.status == "ambiguous_patient":
            self._remember_choices(state, resolution)
        if resolution.status == "ready":
            pending = resolution.as_dict()
            pending["fulfillment"] = state.slots.get("fulfillment")
            state.pending = pending
            state.stage = "confirm"
            state.awaiting = "confirm"
            state.act = "summary"
            state.candidates = []
            state.payload["pending"] = pending
            return

        state.pending = None
        state.stage = "collect" if resolution.status != "found" else state.stage
        state.candidates = list(resolution.candidates or resolution.alternatives)
        state.act = _ACT_FOR_STATUS.get(resolution.status, "error")
        if resolution.status in {"need_pharmacy", "pharmacy_not_found", "delivery_unavailable"}:
            state.awaiting = "pharmacy"
            if resolution.alternatives:
                state.candidates = list(resolution.alternatives)
                state.payload["candidates"] = state.candidates
        elif resolution.status == "ambiguous_medication":
            state.awaiting = "medication"
            state.candidates = list(resolution.candidates)
        elif resolution.status == "need_fulfillment":
            state.awaiting = "fulfillment"
        elif resolution.status in {"need_identifier", "rx_not_found", "patient_not_found", "medication_not_found"}:
            state.awaiting = "identifier" if resolution.status == "need_identifier" else resolution.missing_slot or "identifier"
        elif resolution.status == "ambiguous_patient":
            state.awaiting = "patient"
        else:
            state.awaiting = resolution.missing_slot

    def _submit_pending(self, state: DialogueState) -> None:
        pending: dict[str, Any] | None = state.pending
        if not pending or pending.get("status") != "ready":
            state.act = "no_pending"
            state.payload = {"truncated": state.payload.get("truncated", False)}
            return
        pending = dict(pending)
        pending["fulfillment"] = state.slots.get("fulfillment")
        try:
            outcome = self.directory.submit(pending)
        except ValueError:
            state.act = "error"
            state.payload = {"truncated": False}
            return
        state.last_outcome = outcome
        state.clear_task()
        state.stage = "done"
        state.act = "submitted"
        state.payload = {"outcome": outcome}


_ACT_FOR_STATUS = {
    "need_identifier": "ask_identifier",
    "rx_not_found": "rx_not_found",
    "patient_not_found": "patient_not_found",
    "medication_not_found": "medication_not_found",
    "ambiguous_patient": "ask_patient",
    "ambiguous_medication": "ask_medication",
    "need_fulfillment": "ask_fulfillment",
    "need_pharmacy": "ask_pharmacy",
    "pharmacy_not_found": "pharmacy_not_found",
    "delivery_unavailable": "delivery_unavailable",
    "found": "ask_identifier",
}
