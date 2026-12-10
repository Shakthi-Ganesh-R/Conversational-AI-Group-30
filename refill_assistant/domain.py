"""Synthetic pharmacy directory, refill rules, and request ledger.

Records live in JSON. Refill counts change only inside this process, and
only after an approved request is confirmed. Review cases do not decrement
the count and are never marked as sent for dispensing.

Lookups accept the canonical ids (RX-5001, PT-1001, PH-01) and the same ids
with different case or spacing. A missing or malformed id resolves to no
record instead of raising. Incomplete, duplicate, or cross-referenced records
are rejected when the directory is loaded.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any


CITY_ALIASES = {
    "hyderabad": "hyderabad",
    "noida": "noida",
    "bengaluru": "bengaluru",
    "bangalore": "bengaluru",
    "kolkata": "kolkata",
    "calcutta": "kolkata",
}


def _load(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Missing synthetic data file: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc.msg}") from exc
    if not isinstance(data, list):
        raise ValueError(f"Expected a list in {path}")
    return data


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


_ID_WIDTH = {"patient": ("PT", 4), "rx": ("RX", 4), "pharmacy": ("PH", 2)}


def _canonical_id(value: Any, kind: str) -> str | None:
    """Return PT-1001 / RX-5001 / PH-01, or None when the value is not that kind of id."""
    spec = _ID_WIDTH.get(kind)
    if spec is None or not isinstance(value, str):
        return None
    prefix, width = spec
    compact = re.sub(r"[^A-Za-z0-9]", "", value).upper()
    matched = re.fullmatch(rf"(?:{prefix})?(\d{{{width}}})", compact)
    if not matched:
        return None
    return f"{prefix}-{matched.group(1)}"


def _parse_iso_date(value: str, label: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{label} must be an ISO date, got {value!r}") from exc


def _require_text(record: dict[str, Any], fields: tuple[str, ...], label: str) -> None:
    missing = [
        field
        for field in fields
        if not isinstance(record.get(field), str) or not str(record.get(field)).strip()
    ]
    if missing:
        raise ValueError(f"{label} is missing or blank: {', '.join(missing)}")


def _take_record(records: list[Any], number: int, label: str) -> dict[str, Any]:
    record = records[number - 1]
    if not isinstance(record, dict):
        raise ValueError(f"{label} record {number} is not an object")
    return record


def _remember(indexed: dict[str, dict[str, Any]], key: str, record: dict[str, Any], id_field: str) -> None:
    if key in indexed:
        raise ValueError(f"Duplicate {id_field}: {key}")
    indexed[key] = record


def _load_patients(path: Path) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    records = _load(path)
    for number in range(1, len(records) + 1):
        label = f"Patient record {number} in {path.name}"
        record = _take_record(records, number, "Patient")
        _require_text(
            record,
            ("patient_id", "name", "dob", "phone_last4", "address", "preferred_pharmacy"),
            label,
        )
        patient_id = _canonical_id(record["patient_id"], "patient")
        if patient_id is None or record["patient_id"] != patient_id:
            raise ValueError(f"{label} has invalid patient_id: {record['patient_id']!r}")
        if not re.fullmatch(r"\d{4}", record["phone_last4"]):
            raise ValueError(f"{label} has invalid phone_last4: {record['phone_last4']!r}")
        _parse_iso_date(record["dob"], f"{label} dob")
        pharmacy_id = _canonical_id(record["preferred_pharmacy"], "pharmacy")
        if pharmacy_id is None or record["preferred_pharmacy"] != pharmacy_id:
            raise ValueError(f"{label} has invalid preferred_pharmacy: {record['preferred_pharmacy']!r}")
        _remember(indexed, patient_id, record, "patient_id")
    return indexed


def _load_pharmacies(path: Path) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    records = _load(path)
    for number in range(1, len(records) + 1):
        label = f"Pharmacy record {number} in {path.name}"
        record = _take_record(records, number, "Pharmacy")
        _require_text(record, ("pharmacy_id", "name", "area", "hours"), label)
        pharmacy_id = _canonical_id(record["pharmacy_id"], "pharmacy")
        if pharmacy_id is None or record["pharmacy_id"] != pharmacy_id:
            raise ValueError(f"{label} has invalid pharmacy_id: {record['pharmacy_id']!r}")
        if not isinstance(record.get("delivery"), bool):
            raise ValueError(f"{label} delivery must be true or false")
        _remember(indexed, pharmacy_id, record, "pharmacy_id")
    return indexed


def _load_prescriptions(path: Path) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    records = _load(path)
    for number in range(1, len(records) + 1):
        label = f"Prescription record {number} in {path.name}"
        record = _take_record(records, number, "Prescription")
        _require_text(
            record,
            ("rx_id", "patient_id", "medication", "strength", "sig", "status", "expires", "prescriber"),
            label,
        )
        rx_id = _canonical_id(record["rx_id"], "rx")
        patient_id = _canonical_id(record["patient_id"], "patient")
        if rx_id is None or record["rx_id"] != rx_id:
            raise ValueError(f"{label} has invalid rx_id: {record['rx_id']!r}")
        if patient_id is None or record["patient_id"] != patient_id:
            raise ValueError(f"{label} has invalid patient_id: {record['patient_id']!r}")
        remaining = record.get("refills_remaining")
        if isinstance(remaining, bool) or not isinstance(remaining, int) or remaining < 0:
            raise ValueError(f"{label} refills_remaining must be a non-negative integer")
        if not isinstance(record.get("controlled"), bool):
            raise ValueError(f"{label} controlled must be true or false")
        _parse_iso_date(record["expires"], f"{label} expires")
        aliases = record.get("aliases", [])
        if not isinstance(aliases, list) or any(not isinstance(alias, str) or not alias.strip() for alias in aliases):
            raise ValueError(f"{label} aliases must be a list of names")
        _remember(indexed, rx_id, record, "rx_id")
    return indexed


def _check_references(
    patients: dict[str, dict[str, Any]],
    prescriptions: dict[str, dict[str, Any]],
    pharmacies: dict[str, dict[str, Any]],
) -> None:
    for patient_id, patient in patients.items():
        pharmacy_id = patient["preferred_pharmacy"]
        if pharmacy_id not in pharmacies:
            raise ValueError(f"Patient {patient_id} prefers unknown pharmacy {pharmacy_id}")
    for rx_id, rx in prescriptions.items():
        patient_id = rx["patient_id"]
        if patient_id not in patients:
            raise ValueError(f"Prescription {rx_id} refers to unknown patient {patient_id}")


@dataclass
class Resolution:
    status: str
    missing_slot: str | None = None
    rx: dict[str, Any] | None = None
    patient: dict[str, Any] | None = None
    pharmacy: dict[str, Any] | None = None
    candidates: list[dict[str, Any]] = field(default_factory=list)
    decision: str | None = None
    reasons: list[str] = field(default_factory=list)
    alternatives: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "missing_slot": self.missing_slot,
            "rx": self.rx,
            "patient": self.patient,
            "pharmacy": self.pharmacy,
            "candidates": self.candidates,
            "decision": self.decision,
            "reasons": list(self.reasons),
            "alternatives": self.alternatives,
        }


class PharmacyDirectory:
    def __init__(self, data_dir: Path, today: date):
        self.data_dir = data_dir
        self.today = today
        self.patients = _load_patients(data_dir / "patients.json")
        self.prescriptions = _load_prescriptions(data_dir / "prescriptions.json")
        self.pharmacies = _load_pharmacies(data_dir / "pharmacies.json")
        _check_references(self.patients, self.prescriptions, self.pharmacies)
        self._refills = {rx_id: int(rx["refills_remaining"]) for rx_id, rx in self.prescriptions.items()}
        self.requests: list[dict[str, Any]] = []
        self._approved_count = 0
        self._review_count = 0
        self._med_patterns = self._build_medication_patterns()
        self._pharmacy_patterns = self._build_pharmacy_patterns()
        self._patient_tokens = {
            patient_id: [part for part in _norm(patient["name"]).split() if len(part) >= 4]
            for patient_id, patient in self.patients.items()
        }

    def _build_medication_patterns(self) -> list[tuple[str, str]]:
        patterns: list[tuple[str, str]] = []
        for rx in self.prescriptions.values():
            names = [rx["medication"], *rx.get("aliases", [])]
            for name in names:
                token = _norm(name)
                if token:
                    patterns.append((token, rx["medication"]))
        unique: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for item in sorted(patterns, key=lambda pair: len(pair[0]), reverse=True):
            if item not in seen:
                seen.add(item)
                unique.append(item)
        return unique

    def _build_pharmacy_patterns(self) -> list[tuple[str, str]]:
        patterns: list[tuple[str, str]] = []
        for pharmacy in self.pharmacies.values():
            compact = _norm(pharmacy["name"]).replace(" pharmacy", "")
            for token in {compact, compact.replace(" ", "")}:
                if token:
                    patterns.append((token, pharmacy["pharmacy_id"]))
        return sorted(set(patterns), key=lambda pair: len(pair[0]), reverse=True)

    def medications_in(self, text: str) -> list[str]:
        found: list[tuple[int, str]] = []
        for token, canonical in self._med_patterns:
            match = re.search(rf"\b{re.escape(token)}\b", text)
            if match:
                found.append((match.start(), canonical))
        found.sort()
        ordered: list[str] = []
        for _, name in found:
            if name not in ordered:
                ordered.append(name)
        return ordered

    def pharmacies_in(self, text: str) -> list[str]:
        found: list[tuple[int, str]] = []
        squashed = text.replace(" ", "")
        for token, pharmacy_id in self._pharmacy_patterns:
            match = re.search(rf"\b{re.escape(token)}\b", text) or re.search(re.escape(token), squashed)
            if match:
                found.append((match.start(), pharmacy_id))
        found.sort()
        ordered: list[str] = []
        for _, pharmacy_id in found:
            if pharmacy_id not in ordered:
                ordered.append(pharmacy_id)
        return ordered

    def patients_in(self, text: str) -> list[str]:
        tokens = set(_norm(text).split())
        scored: list[tuple[int, str]] = []
        for patient_id, name_tokens in self._patient_tokens.items():
            score = sum(1 for token in name_tokens if token in tokens)
            if score:
                scored.append((score, patient_id))
        if not scored:
            return []
        best = max(score for score, _ in scored)
        return [patient_id for score, patient_id in scored if score == best]

    def refills_remaining(self, rx_id: str) -> int:
        canonical = _canonical_id(rx_id, "rx")
        if canonical is None or canonical not in self._refills:
            raise KeyError(f"Unknown prescription: {rx_id!r}")
        return self._refills[canonical]

    def get_patient(self, patient_id: str) -> dict[str, Any] | None:
        canonical = _canonical_id(patient_id, "patient")
        if canonical is None:
            return None
        return self.patients.get(canonical)

    def get_rx(self, rx_id: str) -> dict[str, Any] | None:
        canonical = _canonical_id(rx_id, "rx")
        if canonical is None:
            return None
        return self.prescriptions.get(canonical)

    def get_pharmacy(self, pharmacy_id: str) -> dict[str, Any] | None:
        canonical = _canonical_id(pharmacy_id, "pharmacy")
        if canonical is None:
            return None
        return self.pharmacies.get(canonical)

    def prescriptions_for(self, patient_id: str) -> list[dict[str, Any]]:
        canonical = _canonical_id(patient_id, "patient")
        if canonical is None:
            return []
        return [rx for rx in self.prescriptions.values() if rx["patient_id"] == canonical]

    def patients_with_medication(self, medication: str) -> list[dict[str, Any]]:
        if not isinstance(medication, str) or not medication.strip():
            return []
        ids = []
        for rx in self.prescriptions.values():
            if rx["medication"].lower() == medication.lower() and rx["patient_id"] not in ids:
                ids.append(rx["patient_id"])
        return [self.patients[patient_id] for patient_id in ids if patient_id in self.patients]

    def public_patient(self, patient: dict[str, Any]) -> dict[str, Any]:
        return {
            "patient_id": patient["patient_id"],
            "name": patient["name"],
            "dob": patient["dob"],
            "phone_last4": patient["phone_last4"],
            "address": patient["address"],
            "preferred_pharmacy": patient["preferred_pharmacy"],
            "city": self.city_of(patient),
        }

    def public_rx(self, rx: dict[str, Any]) -> dict[str, Any]:
        expired = date.fromisoformat(rx["expires"]) < self.today or rx["status"] == "expired"
        return {
            "rx_id": rx["rx_id"],
            "patient_id": rx["patient_id"],
            "medication": rx["medication"],
            "strength": rx["strength"],
            "sig": rx["sig"],
            "refills_remaining": self.refills_remaining(rx["rx_id"]),
            "controlled": bool(rx["controlled"]),
            "expires": rx["expires"],
            "prescriber": rx["prescriber"],
            "expired": expired,
        }

    def public_pharmacy(self, pharmacy: dict[str, Any]) -> dict[str, Any]:
        return {
            "pharmacy_id": pharmacy["pharmacy_id"],
            "name": pharmacy["name"],
            "area": pharmacy["area"],
            "hours": pharmacy["hours"],
            "delivery": bool(pharmacy["delivery"]),
        }

    def city_of(self, patient: dict[str, Any]) -> str:
        address = patient["address"].lower()
        for alias, city in CITY_ALIASES.items():
            if alias in address:
                return city
        return address

    def narrow_patients(self, candidates: list[dict[str, Any]], text: str, index: int | None) -> list[dict[str, Any]]:
        if index and 1 <= index <= len(candidates):
            return [candidates[index - 1]]
        patient_ids = re.findall(r"\bpt-(\d{4})\b", text)
        if patient_ids:
            target = f"PT-{patient_ids[-1]}"
            return [item for item in candidates if item["patient_id"] == target]
        digits = re.findall(r"\b(\d{4})\b", text)
        if digits:
            matched = [item for item in candidates if item["phone_last4"] in digits or item["dob"].startswith(digits[-1])]
            if matched:
                return matched
        cities = [city for alias, city in CITY_ALIASES.items() if re.search(rf"\b{alias}\b", text)]
        if cities:
            return [item for item in candidates if item["city"] in cities]
        return []

    def narrow_prescriptions(self, candidates: list[dict[str, Any]], text: str, index: int | None) -> list[dict[str, Any]]:
        if index and 1 <= index <= len(candidates):
            return [candidates[index - 1]]
        rx_ids = re.findall(r"\brx-(\d{4})\b", text)
        if rx_ids:
            target = f"RX-{rx_ids[-1]}"
            return [item for item in candidates if item["rx_id"] == target]
        meds = self.medications_in(text)
        if meds:
            chosen = [item for item in candidates if item["medication"] == meds[-1]]
            if len(chosen) > 1:
                strength = re.findall(r"\b(\d+\s?(?:mg|mcg))\b", text)
                if strength:
                    target = strength[-1].replace(" ", "")
                    chosen = [item for item in chosen if item["strength"].replace(" ", "") == target]
            return chosen
        return []

    def narrow_pharmacies(self, candidates: list[dict[str, Any]], text: str, index: int | None) -> list[dict[str, Any]]:
        if index and 1 <= index <= len(candidates):
            return [candidates[index - 1]]
        ids = re.findall(r"\bph-(\d{2})\b", text)
        if ids:
            target = f"PH-{ids[-1]}"
            return [item for item in candidates if item["pharmacy_id"] == target]
        mentioned = set(self.pharmacies_in(text))
        if mentioned:
            return [item for item in candidates if item["pharmacy_id"] in mentioned]
        return []

    def _patient_candidates(self, ids: list[str]) -> list[dict[str, Any]]:
        return [self.public_patient(self.patients[patient_id]) for patient_id in ids if patient_id in self.patients]

    def _rx_candidates(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [self.public_rx(row) for row in rows]

    def identify(self, slots: dict[str, Any]) -> Resolution:
        rx_id = slots.get("rx_id")
        if rx_id:
            rx = self.get_rx(rx_id)
            if not rx:
                return Resolution(status="rx_not_found")
            patient = self.get_patient(rx["patient_id"])
            if not patient:
                return Resolution(status="patient_not_found")
            return Resolution(status="found", rx=self.public_rx(rx), patient=self.public_patient(patient))

        patient_id = slots.get("patient_id")
        medication = slots.get("medication")
        option_ids = slots.get("patient_options") or []

        if patient_id:
            patient = self.get_patient(patient_id)
            if not patient:
                return Resolution(status="patient_not_found")
            return self._identify_for_patient(patient, medication)

        if option_ids:
            known: list[str] = []
            for item in option_ids:
                patient = self.get_patient(item)
                if patient and patient["patient_id"] not in known:
                    known.append(patient["patient_id"])
            if not known:
                return Resolution(status="patient_not_found")
            viable = known
            if medication:
                owners = {item["patient_id"] for item in self.patients_with_medication(medication)}
                filtered = [patient_id for patient_id in known if patient_id in owners]
                if filtered:
                    viable = filtered
            if len(viable) == 1:
                return self._identify_for_patient(self.patients[viable[0]], medication)
            if len(viable) > 1:
                return Resolution(
                    status="ambiguous_patient",
                    candidates=self._patient_candidates(viable),
                    missing_slot="patient",
                )

        if medication:
            owners = self.patients_with_medication(medication)
            if len(owners) == 1:
                return self._identify_for_patient(owners[0], medication)
            if len(owners) > 1:
                return Resolution(
                    status="ambiguous_patient",
                    candidates=[self.public_patient(item) for item in owners],
                    missing_slot="patient",
                )
            return Resolution(status="medication_not_found")

        return Resolution(status="need_identifier", missing_slot="identifier")

    def _identify_for_patient(self, patient: dict[str, Any], medication: str | None) -> Resolution:
        rows = self.prescriptions_for(patient["patient_id"])
        public_patient = self.public_patient(patient)
        if medication:
            matched = [row for row in rows if row["medication"].lower() == medication.lower()]
            if not matched:
                return Resolution(
                    status="medication_not_found",
                    patient=public_patient,
                    candidates=self._rx_candidates(rows),
                )
            if len(matched) > 1:
                return Resolution(
                    status="ambiguous_medication",
                    patient=public_patient,
                    candidates=self._rx_candidates(matched),
                    missing_slot="medication",
                )
            return Resolution(status="found", rx=self.public_rx(matched[0]), patient=public_patient)
        if not rows:
            return Resolution(status="medication_not_found", patient=public_patient)
        if len(rows) == 1:
            return Resolution(status="found", rx=self.public_rx(rows[0]), patient=public_patient)
        return Resolution(
            status="ambiguous_medication",
            patient=public_patient,
            candidates=self._rx_candidates(rows),
            missing_slot="medication",
        )

    def resolve(self, slots: dict[str, Any], flags: dict[str, Any]) -> Resolution:
        identified = self.identify(slots)
        if identified.status != "found":
            return identified

        fulfillment = slots.get("fulfillment")
        if not fulfillment:
            identified.status = "need_fulfillment"
            identified.missing_slot = "fulfillment"
            return identified

        pharmacy = None
        pharmacy_id = slots.get("pharmacy_id")
        if not pharmacy_id and slots.get("use_preferred_pharmacy"):
            pharmacy_id = identified.patient["preferred_pharmacy"] if identified.patient else None
        if pharmacy_id:
            raw = self.get_pharmacy(pharmacy_id)
            if not raw:
                identified.status = "pharmacy_not_found"
                identified.missing_slot = "pharmacy"
                return identified
            pharmacy = self.public_pharmacy(raw)

        if fulfillment == "delivery":
            if pharmacy and not pharmacy["delivery"]:
                identified.status = "delivery_unavailable"
                identified.pharmacy = pharmacy
                identified.missing_slot = "pharmacy"
                identified.alternatives = [
                    self.public_pharmacy(item) for item in self.pharmacies.values() if item["delivery"]
                ]
                return identified
            if not pharmacy:
                identified.status = "need_pharmacy"
                identified.missing_slot = "pharmacy"
                identified.alternatives = [
                    self.public_pharmacy(item) for item in self.pharmacies.values() if item["delivery"]
                ]
                identified.candidates = identified.alternatives
                return identified
        elif not pharmacy:
            identified.status = "need_pharmacy"
            identified.missing_slot = "pharmacy"
            identified.candidates = [self.public_pharmacy(item) for item in self.pharmacies.values()]
            return identified

        reasons: list[str] = []
        assert identified.rx is not None
        if identified.rx["expired"]:
            reasons.append("expired")
        if identified.rx["controlled"]:
            reasons.append("controlled_substance")
        if identified.rx["refills_remaining"] <= 0:
            reasons.append("no_refills_remaining")
        if flags.get("dose_change"):
            reasons.append("dose_change_requested")
        identified.status = "ready"
        identified.pharmacy = pharmacy
        identified.decision = "review" if reasons else "approve"
        identified.reasons = reasons
        return identified

    def submit(self, pending: dict[str, Any]) -> dict[str, Any]:
        if pending.get("status") != "ready" or pending.get("decision") not in {"approve", "review"}:
            raise ValueError("Refusing to submit a request that is not a confirmed, ready resolution.")
        rx = pending["rx"]
        patient = pending["patient"]
        pharmacy = pending["pharmacy"]
        decision = pending["decision"]
        reasons = list(pending.get("reasons") or [])
        before = self.refills_remaining(rx["rx_id"])
        if decision == "approve":
            if reasons or before <= 0 or rx["expired"] or rx["controlled"]:
                raise ValueError("Safety gate blocked an approval that does not meet the release rules.")
            self._approved_count += 1
            request_id = f"RF-{self._approved_count:04d}"
            self._refills[rx["rx_id"]] = before - 1
            after = before - 1
            sent = True
        else:
            self._review_count += 1
            request_id = f"RV-{self._review_count:04d}"
            after = before
            sent = False
        record = {
            "request_id": request_id,
            "decision": decision,
            "sent_for_dispensing": sent,
            "reasons": reasons,
            "rx_id": rx["rx_id"],
            "medication": rx["medication"],
            "strength": rx["strength"],
            "sig": rx["sig"],
            "patient_id": patient["patient_id"],
            "patient_name": patient["name"],
            "fulfillment": pending.get("fulfillment"),
            "pharmacy_id": pharmacy["pharmacy_id"],
            "pharmacy_name": pharmacy["name"],
            "pharmacy_area": pharmacy["area"],
            "pharmacy_hours": pharmacy["hours"],
            "delivery_address": patient["address"] if pending.get("fulfillment") == "delivery" else None,
            "refills_before": before,
            "refills_after": after,
            "prescriber": rx["prescriber"],
            "as_of": self.today.isoformat(),
        }
        record["checklist"] = self._checklist(record)
        self.requests.append(record)
        return record

    def _checklist(self, record: dict[str, Any]) -> list[str]:
        if record["sent_for_dispensing"]:
            place = (
                f"Delivery is addressed to {record['delivery_address']}."
                if record["fulfillment"] == "delivery"
                else f"Pick up at {record['pharmacy_name']}, {record['pharmacy_area']} ({record['pharmacy_hours']})."
            )
            return [
                f"Quote request {record['request_id']} at {record['pharmacy_name']}.",
                "Bring a photo identity document.",
                place,
                "The label directions stay exactly as prescribed. This assistant did not change them.",
                f"Refills remaining after this request: {record['refills_after']}.",
            ]
        reason_text = ", ".join(record["reasons"]) or "needs review"
        return [
            f"Quote review case {record['request_id']}.",
            "This case was not sent for dispensing.",
            f"Reason codes: {reason_text}.",
            f"Ask the prescriber ({record['prescriber']}) or a pharmacist to review {record['rx_id']}.",
            "Do not change the dose or the schedule on your own.",
        ]
