"""Interactive terminal interface."""

from __future__ import annotations

from refill_assistant.engine import RefillAssistant


def main() -> None:
    assistant = RefillAssistant()
    session_id, greeting = assistant.new_session()
    print(greeting)
    print(f"\nSession {session_id}. Sample date {assistant.today.isoformat()}. Type 'quit' to exit.\n")
    while True:
        try:
            text = input("You: ")
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return
        if text.strip().lower() in {"quit", "exit"}:
            print("Goodbye.")
            return
        result = assistant.handle(session_id, text)
        print(f"\nRefillDesk: {result.response_text}\n")
