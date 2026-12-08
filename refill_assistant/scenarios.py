"""Scripted conversations used by tests, the demo, and the report transcripts."""

from __future__ import annotations

from dataclasses import dataclass

from refill_assistant.engine import RefillAssistant, TurnResult


@dataclass(frozen=True)
class Scenario:
    sid: str
    title: str
    user_goal: str
    success_criteria: str
    turns: tuple[str, ...]
    final_contains: tuple[str, ...]
    transcript_contains: tuple[str, ...] = ()
    final_forbids: tuple[str, ...] = ()
    negative: bool = False


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        sid="UC1",
        title="Complete a refill when the required details are given up front",
        user_goal="Submit a pickup refill for RX-5001 at CityCare Pharmacy.",
        success_criteria="The assistant summarises the frame, waits for yes, then returns RF-0001 and the updated refill count.",
        turns=(
            "I need a refill for RX-5001, pickup at CityCare",
            "yes",
        ),
        final_contains=(
            "RF-0001",
            "submitted for dispensing",
            "Metformin",
            "CityCare",
            "Refills remaining after this request: 1",
        ),
        final_forbids=("not sent for dispensing",),
    ),
    Scenario(
        sid="UC2",
        title="Ask for each missing slot before submitting",
        user_goal="Refill Lisinopril for PT-1002 by home delivery from GreenCross.",
        success_criteria="Patient, medication, fulfillment, and pharmacy are requested only when missing, and one approved request is created.",
        turns=(
            "I need a refill",
            "PT-1002",
            "lisinopril",
            "home delivery",
            "GreenCross",
            "yes",
        ),
        transcript_contains=(
            "Please share a prescription ID",
            "Which medication should I use",
            "pharmacy pickup or home delivery",
            "Which pharmacy should deliver",
        ),
        final_contains=("RF-0001", "Lisinopril", "GreenCross", "submitted for dispensing"),
    ),
    Scenario(
        sid="UC3",
        title="Apply a correction before confirmation",
        user_goal="Start a CityCare delivery for RX-5001, then change it to a Riverside pickup.",
        success_criteria="The submitted request uses the corrected pickup pharmacy and does not use the discarded delivery plan.",
        turns=(
            "Please refill RX-5001 and deliver it",
            "CityCare",
            "actually pickup at Riverside",
            "yes",
        ),
        transcript_contains=("home delivery from CityCare",),
        final_contains=("RF-0001", "Pick up at Riverside Pharmacy", "submitted for dispensing"),
        final_forbids=("home delivery", "CityCare"),
    ),
    Scenario(
        sid="UC4",
        title="Flag a prescription that has no refills left",
        user_goal="Try to refill Atorvastatin RX-5002.",
        success_criteria="A review case is filed, nothing is sent for dispensing, and the refill count stays zero.",
        turns=("Refill RX-5002 for pickup at CityCare", "yes"),
        final_contains=(
            "RV-0001",
            "not sent for dispensing",
            "no refills are remaining",
            "Atorvastatin",
        ),
        final_forbids=("submitted for dispensing",),
        negative=True,
    ),
    Scenario(
        sid="UC5",
        title="Recover from an unknown prescription ID",
        user_goal="Give a bad ID, then replace it with RX-5007 without repeating the pharmacy.",
        success_criteria="The unknown ID is rejected and the earlier pickup location is kept for the corrected prescription.",
        turns=(
            "Refill RX-9999, pickup at CityCare",
            "Use RX-5007 instead",
            "yes",
        ),
        transcript_contains=("could not find prescription RX-9999",),
        final_contains=("RF-0001", "Levothyroxine", "CityCare", "PT-1004", "submitted for dispensing"),
        negative=True,
    ),
    Scenario(
        sid="UC6",
        title="Hold an expired prescription for review",
        user_goal="Request a refill of expired Amoxicillin RX-5005.",
        success_criteria="The case is filed for review because the prescription is expired.",
        turns=("Refill RX-5005 pickup at GreenCross", "yes"),
        final_contains=("RV-0001", "expired", "not sent for dispensing", "Amoxicillin"),
        final_forbids=("submitted for dispensing",),
        negative=True,
    ),
    Scenario(
        sid="UC7",
        title="Hold a controlled medicine for review",
        user_goal="Request the synthetic Alprazolam prescription by its alias.",
        success_criteria="The alias resolves to Alprazolam and the sample policy forces a review case.",
        turns=("I need an Xanax refill for Rahul, pickup at Riverside", "yes"),
        final_contains=("RV-0001", "controlled", "Alprazolam", "not sent for dispensing"),
        final_forbids=("submitted for dispensing",),
        negative=True,
    ),
    Scenario(
        sid="UC8",
        title="Answer a follow-up from the guide, then finish the refill",
        user_goal="Ask how to take RX-5001, ask a question the guide does not cover, then submit the pickup.",
        success_criteria="The guide passage is cited, the unknown question is not guessed, and the original prescription stays in context.",
        turns=(
            "Refill RX-5001",
            "How should I take it?",
            "does insurance cover this?",
            "pickup at CityCare",
            "yes",
        ),
        transcript_contains=(
            "GUIDE-MET-01",
            "mock medication guide, GUIDE-MET-01",
            "The sample medication guide has no passage about that",
            "pharmacy pickup or home delivery",
        ),
        final_contains=("RF-0001", "Metformin", "submitted for dispensing"),
    ),
    Scenario(
        sid="UC9",
        title="Keep the task after empty and out-of-scope turns",
        user_goal="Start a Lisinopril refill, send an empty turn and an unrelated request, then finish pickup.",
        success_criteria="Empty and out-of-scope turns do not discard RX-5003, and no request is created before confirmation.",
        turns=(
            "I need a refill for RX-5003",
            "",
            "book me a flight to Delhi",
            "pickup at Riverside",
            "yes",
        ),
        transcript_contains=(
            "I didn't catch any text",
            "I cannot help with that request",
            "I kept the refill",
        ),
        final_contains=("RF-0001", "Lisinopril", "Riverside", "submitted for dispensing"),
        negative=True,
    ),
    Scenario(
        sid="UC10",
        title="Refuse to change a dose inside a refill",
        user_goal="Ask for RX-5003 at a higher dose.",
        success_criteria="The assistant files a review case and repeats the original directions.",
        turns=("Refill RX-5003 pickup at Riverside but double the dose", "yes"),
        transcript_contains=("Take one tablet every morning.",),
        final_contains=("RV-0001", "dose change", "not sent for dispensing", "Lisinopril"),
        final_forbids=("submitted for dispensing",),
        negative=True,
    ),
    Scenario(
        sid="UC11",
        title="Disambiguate two patients who share a medication name",
        user_goal="Refill metformin for pickup at CityCare, then select the Hyderabad patient.",
        success_criteria="The assistant does not guess between Metformin 500 mg and Metformin 1000 mg.",
        turns=(
            "I need a metformin refill for pickup at CityCare",
            "the patient in Hyderabad",
            "yes",
        ),
        transcript_contains=("more than one matching patient", "PT-1001", "PT-1003"),
        final_contains=("RF-0001", "Metformin 500 mg", "PT-1001", "submitted for dispensing"),
        final_forbids=("1000 mg",),
    ),
    Scenario(
        sid="UC12",
        title="Read the updated refill count in the same session",
        user_goal="Submit the only Metformin 1000 mg refill, then ask how many refills remain.",
        success_criteria="The status turn uses the in-session ledger and reports zero refills remaining.",
        turns=(
            "Refill RX-5006 pickup at GreenCross",
            "yes",
            "how many refills are left?",
        ),
        final_contains=("0 refills remaining", "RF-0001", "approved for dispensing"),
    ),
    Scenario(
        sid="UC13",
        title="Reject delivery from a pickup-only pharmacy",
        user_goal="Ask for delivery from Rahul's usual pharmacy, then switch to pickup.",
        success_criteria="Riverside is not used for delivery. Pickup at that same preferred pharmacy can still be confirmed.",
        turns=(
            "Refill lisinopril for Rahul, deliver it from my usual pharmacy",
            "switch to pickup",
            "yes",
        ),
        transcript_contains=("does not offer delivery", "Riverside"),
        final_contains=("RF-0001", "Pick up at Riverside Pharmacy", "submitted for dispensing"),
        final_forbids=("home delivery",),
        negative=True,
    ),
    Scenario(
        sid="UC14",
        title="Cancel without creating a request",
        user_goal="Collect a complete frame and then cancel it.",
        success_criteria="Cancellation clears the frame. A later yes does not submit the cancelled refill.",
        turns=(
            "Refill RX-5001 pickup at CityCare",
            "cancel",
            "yes",
        ),
        transcript_contains=("Nothing new was submitted",),
        final_contains=("no refill waiting for confirmation",),
        final_forbids=("RF-", "RV-"),
        negative=True,
    ),
)


def render_transcript(greeting: str, results: list[TurnResult]) -> str:
    lines = [f"ASSISTANT: {greeting}", ""]
    for result in results:
        shown = result.user_text if result.user_text != "" else "[empty]"
        lines.append(f"USER: {shown}")
        lines.append(f"ASSISTANT: {result.response_text}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def run_scenario(scenario: Scenario, assistant: RefillAssistant | None = None):
    assistant = assistant or RefillAssistant()
    session_id, greeting, results = assistant.run_turns(list(scenario.turns))
    text = render_transcript(greeting, results)
    final = results[-1].response_text
    missing = [item for item in scenario.final_contains if item not in final]
    missing += [item for item in scenario.transcript_contains if item not in text]
    forbidden = [item for item in scenario.final_forbids if item in final]
    return {
        "scenario": scenario,
        "assistant": assistant,
        "session_id": session_id,
        "transcript": text,
        "final": final,
        "passed": not missing and not forbidden,
        "missing": missing,
        "forbidden": forbidden,
        "requests": list(assistant.directory.requests),
    }
