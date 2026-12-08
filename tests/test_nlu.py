
import unittest

from refill_assistant.engine import RefillAssistant
from refill_assistant.nlu import Interpreter, normalize
from refill_assistant.state import DialogueState


class NormalizationTests(unittest.TestCase):

    def test_identifiers_are_canonicalized(self):
        self.assertEqual(
            normalize("Please refill RX 5001 for PT1002."),
            "please refill rx-5001 for pt-1002"
        )

    def test_intent_uses_confirmation_context(self):
        assistant = RefillAssistant()
        state = DialogueState("S-test")
        state.awaiting = "confirm"

        parsed = Interpreter().parse("yes", state, assistant.directory)
        self.assertEqual(parsed.intent, "confirm_yes")

        idle = Interpreter().parse(
            "yes", DialogueState("S-idle"), assistant.directory
        )
        self.assertNotEqual(idle.intent, "confirm_yes")

    def test_last_prescription_id_is_selected(self):
        assistant = RefillAssistant()
        state = DialogueState("S-test")

        parsed = Interpreter().parse(
            "Please refill RX 5001 instead RX 5002",
            state,
            assistant.directory
        )

        self.assertEqual(parsed.entities["rx_id"], "RX-5002")

    def test_latest_fulfillment_choice_is_selected(self):
        assistant = RefillAssistant()
        state = DialogueState("S-test")

        parsed = Interpreter().parse(
            "I want delivery, actually pickup",
            state,
            assistant.directory
        )

        self.assertEqual(parsed.entities["fulfillment"], "pickup")

    def test_candidate_index_from_ordinal(self):
        assistant = RefillAssistant()
        state = DialogueState("S-test")

        parsed = Interpreter().parse(
            "I choose the third one",
            state,
            assistant.directory
        )

        self.assertEqual(parsed.candidate_index, 3)

    def test_empty_input_is_handled(self):
        assistant = RefillAssistant()
        state = DialogueState("S-test")

        parsed = Interpreter().parse(
            "",
            state,
            assistant.directory
        )

        self.assertIsNotNone(parsed)
        self.assertEqual(parsed.text, "")
        self.assertEqual(parsed.intent, "empty")
    
    def test_dose_keep_detects_without_apostrophe(self):
        assistant = RefillAssistant()
        state = DialogueState("S-test")

        parsed = Interpreter().parse(
            "dont change the dose",
            state,
            assistant.directory
        )

        self.assertTrue(parsed.dose_keep)

    def test_side_effects_are_detected(self):
        assistant = RefillAssistant()
        state = DialogueState("S-test")

        parsed = Interpreter().parse(
            "What are the side effects?",
            state,
            assistant.directory
        )

        self.assertEqual(parsed.intent, "ask_instructions")



if __name__ == "__main__":
    unittest.main()
