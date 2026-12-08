"""Dialogue state for one refill session.

The state is a frame: slots hold the task arguments, `awaiting` names the
slot the policy is trying to fill, and `pending` is the last resolution the
user has been shown. A request is created only from `pending` after an
explicit confirmation of that same frame.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class DialogueState:
    session_id: str
    stage: str = "start"
    act: str = "greet"
    awaiting: str | None = None
    slots: dict[str, Any] = field(default_factory=dict)
    flags: dict[str, Any] = field(default_factory=dict)
    candidates: list[dict[str, Any]] = field(default_factory=list)
    pending: dict[str, Any] | None = None
    last_outcome: dict[str, Any] | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    history: list[dict[str, str]] = field(default_factory=list)
    turn: int = 0

    def clear_task(self) -> None:
        self.stage = "start"
        self.awaiting = None
        self.slots = {}
        self.flags = {}
        self.candidates = []
        self.pending = None
        self.payload = {}

    def snapshot(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "act": self.act,
            "awaiting": self.awaiting,
            "slots": dict(self.slots),
            "flags": dict(self.flags),
            "candidate_ids": [
                item.get("rx_id") or item.get("patient_id") or item.get("pharmacy_id")
                for item in self.candidates
            ],
            "pending_rx": (self.pending or {}).get("rx", {}).get("rx_id"),
            "pending_decision": (self.pending or {}).get("decision"),
            "last_request": (self.last_outcome or {}).get("request_id"),
        }
