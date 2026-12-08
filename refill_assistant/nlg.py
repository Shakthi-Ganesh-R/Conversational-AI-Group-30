"""Template responses.

Templates keep every reply traceable to a slot, a policy reason, or a guide
document id. The generator does not add clinical advice beyond those sources.
"""

from __future__ import annotations

from typing import Any

from refill_assistant.state import DialogueState

_REASON_TEXT = {
    "expired": "the prescription is expired",
    "controlled_substance": "the medicine is controlled in the sample policy",
    "no_refills_remaining": "no refills are remaining",
    "dose_change_requested": "a dose change was requested",
}


def _prefix(state: DialogueState) -> str:
    if state.payload.get("truncated"):
        return "I used only the first 500 characters. "
    return ""


def _numbered(items: list[dict[str, Any]], line) -> str:
    return "\n".join(f"{index}. {line(item)}" for index, item in enumerate(items, start=1))


def _patient_line(item: dict[str, Any]) -> str:
    return (
        f"{item['name']}, {item['patient_id']}, {item['city'].title()}, "
        f"phone ending {item['phone_last4']}"
    )


def _rx_line(item: dict[str, Any]) -> str:
    return f"{item['medication']} {item['strength']} ({item['rx_id']})"


def _pharmacy_line(item: dict[str, Any]) -> str:
    delivery = "delivery available" if item["delivery"] else "pickup only"
    return f"{item['name']}, {item['area']} ({item['pharmacy_id']}, {delivery})"


def _summary(pending: dict[str, Any]) -> str:
    rx = pending["rx"]
    patient = pending["patient"]
    pharmacy = pending["pharmacy"]
    fulfillment = pending.get("fulfillment")
    if fulfillment == "delivery":
        place = f"home delivery from {pharmacy['name']} to {patient['address']}"
    else:
        place = f"pickup at {pharmacy['name']}, {pharmacy['area']}"
    reasons = pending.get("reasons") or []
    if reasons:
        because = "; ".join(_REASON_TEXT.get(reason, reason) for reason in reasons)
        head = (
            "I cannot send this for dispensing. I can file it for review. "
            f"Reasons: {because}."
        )
        action = "Reply yes to file the review case, or tell me what to change."
    else:
        head = "Please confirm this refill before I submit it."
        action = "Reply yes to submit, or tell me what to change."
    return (
        f"{head} Medication: {rx['medication']} {rx['strength']} ({rx['rx_id']}). "
        f"Patient: {patient['name']} ({patient['patient_id']}). "
        f"Refills remaining now: {rx['refills_remaining']}. "
        f"Fulfillment: {place}. "
        f"Directions on the label stay the same: {rx['sig']} "
        f"{action}"
    )


def _resume(state: DialogueState) -> str:
    if state.awaiting == "confirm" and state.pending:
        return " " + _summary(state.pending)
    if state.awaiting == "fulfillment":
        return " How should this refill be fulfilled: pharmacy pickup or home delivery?"
    if state.awaiting == "patient":
        return " I still need you to choose the matching patient."
    if state.awaiting == "medication":
        return " I still need you to choose the medication."
    if state.awaiting == "pharmacy":
        return " I still need the pharmacy for this refill."
    if state.awaiting == "identifier":
        return " I still need a prescription ID, or a patient ID and medication name."
    return ""


def render(state: DialogueState) -> str:
    text = _prefix(state) + _body(state)
    if state.act in {"instructions", "status", "thanks", "oos_hold", "help"}:
        text += _resume(state)
    return text


def _body(state: DialogueState) -> str:
    act = state.act
    payload = state.payload
    if act == "greet":
        return (
            "Hello. I am RefillDesk, a synthetic prescription refill assistant. "
            "I can check a mock prescription, submit a pickup or delivery request when the sample rules allow it, "
            "or file a review case when they do not. I will ask for anything missing, and I will ask you to confirm "
            "before I submit. How can I help?"
        )
    if act == "empty":
        return "I didn't catch any text. You can ask for a refill, check a request, or ask how to take a medication."
    if act == "help":
        return (
            "You can say: refill RX-5001 for pickup at CityCare; change it to delivery; "
            "how do I take it; how many refills are left. Say cancel to start over. "
            "The directory is synthetic and this assistant does not contact a real pharmacy."
        )
    if act == "goodbye":
        return "Goodbye. If a request was submitted in this session, keep the request ID for the pharmacy counter."
    if act == "thanks":
        return "You're welcome. I can check status, read the sample directions, or start another refill."
    if act == "cancelled":
        return "I cancelled the current refill. Nothing new was submitted. Tell me if you want to start another request."
    if act == "oos":
        return (
            "I can help with prescription refills, request status, and medication directions from the sample guide. "
            "I cannot help with that request."
        )
    if act == "oos_hold":
        return (
            "I cannot help with that request. I kept the refill that is already in progress."
        )
    if act == "no_pending":
        return "There is no refill waiting for confirmation. Tell me the prescription you want to refill, or ask for a status."
    if act == "error":
        return "I could not complete that step, and I did not submit a request. Please repeat the last detail."
    if act == "ask_identifier":
        purpose = payload.get("purpose")
        if purpose == "instructions":
            return "Tell me the prescription ID or medication name, and I will read the matching sample directions."
        if purpose == "status":
            return "Tell me the prescription ID and I will read the refill count and any request from this session."
        return "Please share a prescription ID such as RX-5001, or a patient ID and medication name."
    if act == "rx_not_found":
        rx_id = state.slots.get("rx_id", "that ID")
        return (
            f"I could not find prescription {rx_id}. "
            "Please check the ID, or give a patient ID and medication name."
        )
    if act == "patient_not_found":
        return f"I could not find patient {state.slots.get('patient_id')}. Please check the patient ID."
    if act == "ask_patient":
        lead = "I could not narrow that down. " if payload.get("retry") else ""
        return (
            lead
            + "I found more than one matching patient. Reply with the patient ID, the city, the option number, "
            + "or the last four digits of the phone.\n"
            + _numbered(payload.get("candidates") or state.candidates, _patient_line)
        )
    if act == "ask_medication":
        patient = (payload.get("resolution") or {}).get("patient") or {}
        who = f" for {patient['name']} ({patient['patient_id']})" if patient else ""
        lead = "I could not narrow that down. " if payload.get("retry") else ""
        return (
            f"{lead}Which medication should I use{who}?\n"
            + _numbered(payload.get("candidates") or state.candidates, _rx_line)
        )
    if act == "medication_not_found":
        resolution = payload.get("resolution") or {}
        patient = resolution.get("patient") or {}
        med = state.slots.get("medication", "That medication")
        extra = ""
        if resolution.get("candidates"):
            extra = "\nPrescriptions on file:\n" + _numbered(resolution["candidates"], _rx_line)
        who = f" for {patient.get('name', 'that patient')}" if patient else ""
        return f"I could not find {med}{who}.{extra}"
    if act == "ask_fulfillment":
        rx = (payload.get("resolution") or {}).get("rx") or {}
        label = f" for {rx['medication']} {rx['strength']} ({rx['rx_id']})" if rx else ""
        return f"How should this refill be fulfilled{label}: pharmacy pickup or home delivery?"
    if act == "ask_pharmacy":
        delivery = state.slots.get("fulfillment") == "delivery"
        lead = "Which pharmacy should deliver? These locations offer delivery:" if delivery else "Which pharmacy should prepare the pickup?"
        return lead + "\n" + _numbered(payload.get("candidates") or state.candidates, _pharmacy_line)
    if act == "pharmacy_not_found":
        names = ", ".join(item["name"] for item in state.candidates) or "CityCare Pharmacy, Riverside Pharmacy, GreenCross Pharmacy, MetroMed Pharmacy"
        return f"I could not match that pharmacy. Choose one of: {names}."
    if act == "delivery_unavailable":
        pharmacy = (payload.get("resolution") or {}).get("pharmacy") or {}
        options = _numbered(payload.get("candidates") or state.candidates, _pharmacy_line)
        return (
            f"{pharmacy.get('name', 'That pharmacy')} does not offer delivery. "
            "Choose a delivery pharmacy, or switch to pickup.\n"
            + options
        )
    if act == "summary":
        return _summary(payload.get("pending") or state.pending or {})
    if act == "ask_change":
        return "I have not submitted it. What should I change: the prescription, pickup or delivery, or the pharmacy?"
    if act == "submitted":
        return _submitted(payload["outcome"])
    if act == "instructions":
        return _instructions(payload)
    if act == "status":
        return _status(payload)
    return "I did not understand that step, and I did not submit a request."


def _submitted(outcome: dict[str, Any]) -> str:
    checklist = " ".join(outcome["checklist"])
    who = f"{outcome['medication']} {outcome['strength']} for {outcome['patient_name']} ({outcome['patient_id']})"
    if outcome["sent_for_dispensing"]:
        return (
            f"Refill request {outcome['request_id']} is submitted for dispensing. "
            f"Medication: {who}. {checklist}"
        )
    reasons = ", ".join(_REASON_TEXT.get(reason, reason) for reason in outcome["reasons"])
    return (
        f"Review case {outcome['request_id']} is filed and was not sent for dispensing. "
        f"Reasons: {reasons}. Medication: {who}. Prescription {outcome['rx_id']}. {checklist}"
    )


def _instructions(payload: dict[str, Any]) -> str:
    rx = payload.get("rx") or {}
    medication = payload.get("medication") or rx.get("medication") or "this medicine"
    guide = payload.get("guide")
    if rx:
        head = (
            f"{rx['medication']} {rx['strength']} directions on the prescription: {rx['sig']}"
        )
    else:
        head = f"I do not yet have a single prescription selected for {medication}."
    if guide:
        source = (
            f"From the sample guide {guide['doc_id']} ({guide['title']}): {guide['text']} "
            f"Source: mock medication guide, {guide['doc_id']}."
        )
    else:
        source = "The sample medication guide has no passage about that. I will not guess an answer."
    return f"{head} {source}"


def _status(payload: dict[str, Any]) -> str:
    rx = payload["rx"]
    requests = payload.get("requests") or []
    base = (
        f"{rx['rx_id']} {rx['medication']} {rx['strength']} has {rx['refills_remaining']} "
        f"refill{'s' if rx['refills_remaining'] != 1 else ''} remaining as of the sample date. "
        f"Expired: {'yes' if rx['expired'] else 'no'}. Controlled: {'yes' if rx['controlled'] else 'no'}."
    )
    if not requests:
        return base + " There is no request for it in this session."
    latest = requests[-1]
    sent = "approved for dispensing" if latest["sent_for_dispensing"] else "filed for review and not dispensed"
    return base + f" Latest request in this session: {latest['request_id']} ({sent})."
