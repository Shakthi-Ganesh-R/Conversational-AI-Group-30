import unittest

from refill_assistant.domain import PharmacyDirectory
from refill_assistant.engine import DEFAULT_DATA, RefillAssistant
from refill_assistant.nlu import Interpreter, normalize
from refill_assistant.scenarios import SCENARIOS, run_scenario
from refill_assistant.state import DialogueState


class NormalizationTests(unittest.TestCase):
    def test_identifiers_are_canonicalized(self):
        self.assertEqual(normalize("Please refill RX 5001 for PT1002."), "please refill rx-5001 for pt-1002")

    def test_intent_uses_confirmation_context(self):
        assistant = RefillAssistant()
        state = DialogueState("S-test")
        state.awaiting = "confirm"
        parsed = Interpreter().parse("yes", state, assistant.directory)
        self.assertEqual(parsed.intent, "confirm_yes")
        idle = Interpreter().parse("yes", DialogueState("S-idle"), assistant.directory)
        self.assertNotEqual(idle.intent, "confirm_yes")


class DomainRuleTests(unittest.TestCase):
    def setUp(self):
        self.assistant = RefillAssistant()
        self.directory: PharmacyDirectory = self.assistant.directory

    def test_incomplete_resolution_cannot_be_submitted(self):
        with self.assertRaises(ValueError):
            self.directory.submit({"status": "need_fulfillment", "decision": "approve"})

    def test_review_does_not_decrement_refills(self):
        before = self.directory.refills_remaining("RX-5002")
        _, _, results = self.assistant.run_turns(["Refill RX-5002 for pickup at CityCare", "yes"])
        self.assertIn("not sent for dispensing", results[-1].response_text)
        self.assertEqual(self.directory.refills_remaining("RX-5002"), before)
        self.assertEqual(len(self.directory.requests), 1)
        self.assertFalse(self.directory.requests[0]["sent_for_dispensing"])

    def test_second_approval_gets_the_next_id(self):
        self.assistant.run_turns(["Refill RX-5001 pickup at CityCare", "yes"])
        _, _, results = self.assistant.run_turns(["Refill RX-5003 pickup at Riverside", "yes"])
        self.assertIn("RF-0002", results[-1].response_text)
        self.assertEqual(self.directory.refills_remaining("RX-5001"), 1)

    def test_guide_search_cites_a_document_and_rejects_unknown_topics(self):
        hit = self.assistant.retriever.search("How should I take it with meals?", "Metformin")
        self.assertIsNotNone(hit)
        self.assertEqual(hit.doc_id, "GUIDE-MET-01")
        self.assertIsNone(self.assistant.retriever.search("does insurance cover this?", "Metformin"))

    def test_data_directory_is_the_repository_data(self):
        self.assertEqual(self.assistant.data_dir, DEFAULT_DATA)


class ScenarioTests(unittest.TestCase):
    def test_every_scripted_scenario(self):
        failures = []
        for scenario in SCENARIOS:
            outcome = run_scenario(scenario)
            if not outcome["passed"]:
                failures.append(
                    f"{scenario.sid} missing={outcome['missing']} forbidden={outcome['forbidden']}\n{outcome['final']}"
                )
            if scenario.sid == "UC14":
                self.assertEqual(outcome["requests"], [])
            if scenario.sid == "UC4":
                self.assertEqual(outcome["assistant"].directory.refills_remaining("RX-5002"), 0)
        self.assertEqual(failures, [])

    def test_long_and_symbolic_input_does_not_submit(self):
        assistant = RefillAssistant()
        _, _, results = assistant.run_turns(["%" * 20, "z" * 600])
        self.assertIn("didn't catch any text", results[0].response_text)
        self.assertIn("first 500 characters", results[1].response_text)
        self.assertEqual(assistant.directory.requests, [])


if __name__ == "__main__":
    unittest.main()
