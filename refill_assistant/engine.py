"""Session engine that wires interpretation, policy, domain rules, and replies."""

from __future__ import annotations

import os
import threading
import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from refill_assistant.domain import PharmacyDirectory
from refill_assistant.nlg import render
from refill_assistant.nlu import Interpreter
from refill_assistant.policy import DialoguePolicy
from refill_assistant.retrieval import GuideRetriever
from refill_assistant.state import DialogueState

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA = ROOT / "data"
DEFAULT_TODAY = "2026-12-05"


@dataclass
class TurnResult:
    session_id: str
    user_text: str
    response_text: str
    intent: str
    snapshot: dict[str, Any]


class RefillAssistant:
    """Multi-turn refill assistant. One instance owns one in-memory directory."""

    def __init__(self, data_dir: Path | None = None, today: date | None = None):
        self.data_dir = Path(data_dir) if data_dir else DEFAULT_DATA
        if today is None:
            today = date.fromisoformat(os.environ.get("ASSISTANT_TODAY", DEFAULT_TODAY))
        self.today = today
        self.directory = PharmacyDirectory(self.data_dir, today)
        self.retriever = GuideRetriever(self.data_dir / "medication_guide.json")
        self.policy = DialoguePolicy(self.directory, self.retriever, Interpreter())
        self.sessions: dict[str, DialogueState] = {}
        self._lock = threading.Lock()

    def new_session(self) -> tuple[str, str]:
        session_id = f"S-{uuid.uuid4().hex[:8]}"
        state = DialogueState(session_id=session_id)
        state.act = "greet"
        greeting = render(state)
        state.history.append({"role": "assistant", "text": greeting})
        with self._lock:
            self.sessions[session_id] = state
        return session_id, greeting

    def handle(self, session_id: str, text: str) -> TurnResult:
        with self._lock:
            state = self.sessions.get(session_id)
            if state is None:
                raise KeyError(f"Unknown session: {session_id}")
            parsed = self.policy.apply(state, text)
            response = render(state)
            state.history.append({"role": "assistant", "text": response})
            return TurnResult(
                session_id=session_id,
                user_text=text,
                response_text=response,
                intent=parsed.intent,
                snapshot=state.snapshot(),
            )

    def run_turns(self, turns: list[str]) -> tuple[str, str, list[TurnResult]]:
        session_id, greeting = self.new_session()
        results = [self.handle(session_id, turn) for turn in turns]
        return session_id, greeting, results
