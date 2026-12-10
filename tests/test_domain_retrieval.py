"""Tests for directory lookup, record validation, and medication-guide retrieval."""

import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from refill_assistant.domain import PharmacyDirectory
from refill_assistant.retrieval import GuideRetriever

DATA = Path(__file__).resolve().parents[1] / "data"
TODAY = date(2026, 12, 5)

PATIENT = {
    "patient_id": "PT-1001",
    "name": "Asha Raman",
    "dob": "1988-04-12",
    "phone_last4": "4421",
    "address": "12 Lake View Road, Hyderabad",
    "preferred_pharmacy": "PH-01",
}
PHARMACY = {
    "pharmacy_id": "PH-01",
    "name": "CityCare Pharmacy",
    "area": "Banjara Hills",
    "hours": "08:00-21:00",
    "delivery": True,
}
PRESCRIPTION = {
    "rx_id": "RX-5001",
    "patient_id": "PT-1001",
    "medication": "Metformin",
    "strength": "500 mg",
    "sig": "Take one tablet twice daily with meals.",
    "refills_remaining": 2,
    "status": "active",
    "controlled": False,
    "expires": "2027-03-01",
    "prescriber": "Dr. N. Kapoor",
    "aliases": ["glucophage"],
}


def write_directory(root, patients=None, pharmacies=None, prescriptions=None):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    (root / "patients.json").write_text(json.dumps(patients if patients is not None else [PATIENT]), encoding="utf-8")
    (root / "pharmacies.json").write_text(
        json.dumps(pharmacies if pharmacies is not None else [PHARMACY]), encoding="utf-8"
    )
    (root / "prescriptions.json").write_text(
        json.dumps(prescriptions if prescriptions is not None else [PRESCRIPTION]), encoding="utf-8"
    )
    return root


class DirectoryLookupTests(unittest.TestCase):
    def setUp(self):
        self.directory = PharmacyDirectory(DATA, TODAY)

    def test_ids_match_with_different_spacing_and_case(self):
        self.assertEqual(self.directory.get_rx("rx 5001")["medication"], "Metformin")
        self.assertEqual(self.directory.get_rx("RX5001")["rx_id"], "RX-5001")
        self.assertEqual(self.directory.get_patient("pt1002")["name"], "Rahul Mehta")
        self.assertEqual(self.directory.get_pharmacy("ph 01")["name"], "CityCare Pharmacy")
        self.assertEqual(self.directory.refills_remaining("rx-5001"), 2)
        self.assertEqual(self.directory.prescriptions_for("pt 1001")[0]["rx_id"], "RX-5001")

    def test_missing_and_invalid_ids_are_not_found(self):
        self.assertIsNone(self.directory.get_rx("RX-9999"))
        self.assertIsNone(self.directory.get_rx(None))
        self.assertIsNone(self.directory.get_patient(""))
        self.assertIsNone(self.directory.get_patient("not-a-patient"))
        self.assertIsNone(self.directory.get_pharmacy("PH-99"))
        self.assertEqual(self.directory.prescriptions_for("nope"), [])
        self.assertEqual(self.directory.patients_with_medication(""), [])
        self.assertEqual(self.directory.patients_with_medication(None), [])
        with self.assertRaises(KeyError):
            self.directory.refills_remaining("RX-0000")
        with self.assertRaises(KeyError):
            self.directory.refills_remaining("")

    def test_identify_reports_missing_records_and_blank_requests(self):
        found = self.directory.identify({"rx_id": "rx 5001"})
        self.assertEqual(found.status, "found")
        self.assertEqual(found.rx["medication"], "Metformin")
        self.assertEqual(found.patient["patient_id"], "PT-1001")
        self.assertEqual(self.directory.identify({"rx_id": "RX-9999"}).status, "rx_not_found")
        self.assertEqual(self.directory.identify({"rx_id": "   "}).status, "rx_not_found")
        self.assertEqual(self.directory.identify({"patient_id": "PT-0000"}).status, "patient_not_found")
        self.assertEqual(self.directory.identify({"patient_options": ["PT-0000"]}).status, "patient_not_found")
        self.assertEqual(self.directory.identify({}).status, "need_identifier")

    def test_missing_linked_patient_does_not_crash_lookup(self):
        del self.directory.patients["PT-1001"]
        resolution = self.directory.identify({"rx_id": "RX-5001"})
        self.assertEqual(resolution.status, "patient_not_found")
        self.assertIsNone(resolution.rx)

    def test_known_refill_still_resolves_for_pickup(self):
        resolution = self.directory.resolve(
            {"rx_id": "RX-5001", "fulfillment": "pickup", "pharmacy_id": "PH-01"},
            {},
        )
        self.assertEqual(resolution.status, "ready")
        self.assertEqual(resolution.decision, "approve")
        self.assertEqual(resolution.reasons, [])


class DirectoryValidationTests(unittest.TestCase):
    def test_incomplete_prescription_is_rejected(self):
        broken = dict(PRESCRIPTION)
        del broken["sig"]
        with TemporaryDirectory() as folder:
            write_directory(folder, prescriptions=[broken])
            with self.assertRaises(ValueError) as caught:
                PharmacyDirectory(Path(folder), TODAY)
        self.assertIn("sig", str(caught.exception))

    def test_duplicate_patient_is_rejected(self):
        with TemporaryDirectory() as folder:
            write_directory(folder, patients=[PATIENT, dict(PATIENT)])
            with self.assertRaises(ValueError) as caught:
                PharmacyDirectory(Path(folder), TODAY)
        self.assertIn("Duplicate patient_id", str(caught.exception))

    def test_prescription_for_unknown_patient_is_rejected(self):
        broken = dict(PRESCRIPTION, patient_id="PT-1009")
        with TemporaryDirectory() as folder:
            write_directory(folder, prescriptions=[broken])
            with self.assertRaises(ValueError) as caught:
                PharmacyDirectory(Path(folder), TODAY)
        self.assertIn("unknown patient PT-1009", str(caught.exception))

    def test_unknown_preferred_pharmacy_is_rejected(self):
        broken = dict(PATIENT, preferred_pharmacy="PH-09")
        with TemporaryDirectory() as folder:
            write_directory(folder, patients=[broken])
            with self.assertRaises(ValueError) as caught:
                PharmacyDirectory(Path(folder), TODAY)
        self.assertIn("unknown pharmacy PH-09", str(caught.exception))

    def test_negative_refill_count_and_invalid_json_are_rejected(self):
        broken = dict(PRESCRIPTION, refills_remaining=-1)
        with TemporaryDirectory() as folder:
            write_directory(folder, prescriptions=[broken])
            with self.assertRaises(ValueError) as caught:
                PharmacyDirectory(Path(folder), TODAY)
            self.assertIn("refills_remaining", str(caught.exception))
            (Path(folder) / "patients.json").write_text("{", encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                PharmacyDirectory(Path(folder), TODAY)
            self.assertIn("Invalid JSON", str(caught.exception))

    def test_missing_data_file_is_reported(self):
        with TemporaryDirectory() as folder:
            with self.assertRaises(FileNotFoundError):
                PharmacyDirectory(Path(folder), TODAY)


class GuideRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.retriever = GuideRetriever(DATA / "medication_guide.json")

    def test_meal_instructions_cite_the_metformin_guide(self):
        hit = self.retriever.search("How should I take it with meals?", "Metformin")
        self.assertIsNotNone(hit)
        self.assertEqual(hit.doc_id, "GUIDE-MET-01")
        follow_up = self.retriever.search("How should I take it?", "Metformin")
        self.assertEqual(follow_up.doc_id, "GUIDE-MET-01")

    def test_everyday_phrasings_reach_the_matching_guide(self):
        with_food = self.retriever.search("Can I take it with food?", "Metformin")
        self.assertIsNotNone(with_food)
        self.assertEqual(with_food.doc_id, "GUIDE-MET-01")
        at_night = self.retriever.search("Should I take it at night?", "Atorvastatin")
        self.assertEqual(at_night.doc_id, "GUIDE-ATO-01")
        missed = self.retriever.search("I forgot a pill", "Metformin")
        self.assertEqual(missed.doc_id, "GUIDE-MET-01")

    def test_unmatched_queries_do_not_borrow_another_medicine(self):
        self.assertIsNone(self.retriever.search("does insurance cover this?", "Metformin"))
        self.assertIsNone(self.retriever.search("I forgot a pill", "Atorvastatin"))
        self.assertIsNone(self.retriever.search("what is the weather today?", "Lisinopril"))

    def test_empty_and_invalid_queries_return_no_hit(self):
        self.assertIsNone(self.retriever.search("", "Metformin"))
        self.assertIsNone(self.retriever.search("   ", "Metformin"))
        self.assertIsNone(self.retriever.search("???", "Metformin"))
        self.assertIsNone(self.retriever.search(None, "Metformin"))
        meals = self.retriever.search("with meals", None)
        self.assertEqual(meals.doc_id, "GUIDE-MET-01")

    def test_invalid_guide_file_is_rejected(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "medication_guide.json"
            with self.assertRaises(FileNotFoundError):
                GuideRetriever(Path(folder) / "missing.json")
            path.write_text("{", encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                GuideRetriever(path)
            self.assertIn("not valid JSON", str(caught.exception))
            path.write_text(json.dumps([{"id": "GUIDE-1", "title": "Title", "medication": "Metformin"}]), encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                GuideRetriever(path)
            self.assertIn("missing text", str(caught.exception))
            entry = {"id": "GUIDE-1", "title": "Title", "medication": "Metformin", "text": "Take with meals."}
            path.write_text(json.dumps([entry, dict(entry)]), encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                GuideRetriever(path)
            self.assertIn("Duplicate guide id", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
