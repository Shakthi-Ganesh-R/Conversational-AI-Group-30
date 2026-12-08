
"""Local browser interface. It binds to loopback unless ASSISTANT_HOST is set."""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from refill_assistant.engine import RefillAssistant


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>RefillDesk</title>
  <style>
    :root {
      color-scheme: light;
      --ink: #1c2b2a;
      --muted: #5c6f6d;
      --line: #d5e2df;
      --paper: #f4f7f6;
      --teal: #0f6e6b;
      --teal-dark: #0b5553;
      --card: #ffffff;
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      font-family: "Segoe UI", sans-serif;
      color: var(--ink);
      background: var(--paper);
    }

    header {
      padding: 20px 28px;
      background: var(--teal-dark);
      color: white;
    }

    header h1 { margin: 0 0 4px; font-size: 1.4rem; }
    header p { margin: 0; color: #d5efed; }

    main {
      display: grid;
      grid-template-columns: 280px 1fr;
      min-height: calc(100vh - 92px);
    }

    aside {
      border-right: 1px solid var(--line);
      padding: 18px;
      background: white;
    }

    aside h2 { font-size: 0.95rem; margin: 0 0 8px; }
    aside p, aside li { color: var(--muted); font-size: 0.86rem; }
    aside ul { padding-left: 18px; }

    section {
      display: flex;
      flex-direction: column;
      min-width: 0;
    }

    #log {
      flex: 1;
      overflow: auto;
      padding: 22px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }

    .bubble {
      max-width: 720px;
      padding: 12px 14px;
      border-radius: 12px;
      white-space: pre-wrap;
      line-height: 1.45;
    }

    .user {
      align-self: flex-end;
      background: var(--teal);
      color: white;
    }

    .assistant {
      align-self: flex-start;
      background: var(--card);
      border: 1px solid var(--line);
    }

    form {
      display: flex;
      gap: 8px;
      padding: 14px;
      border-top: 1px solid var(--line);
      background: white;
    }

    input {
      flex: 1;
      font: inherit;
      padding: 12px;
      border: 1px solid var(--line);
      border-radius: 8px;
    }

    button {
      font: inherit;
      background: var(--teal);
      color: white;
      border: 0;
      border-radius: 8px;
      padding: 0 16px;
      cursor: pointer;
    }

    button:hover { background: var(--teal-dark); }

    @media (max-width: 800px) {
      main { grid-template-columns: 1fr; }
      aside {
        border-right: 0;
        border-bottom: 1px solid var(--line);
      }
    }
  </style>
</head>

<body>
  <header>
    <h1>RefillDesk</h1>
    <p>Synthetic prescription refill assistant. Nothing on this screen is a real patient record.</p>
  </header>

  <main>
    <aside>
      <h2>Sample directory</h2>
      <p id="date"></p>
      <ul id="directory"></ul>

      <h2>Try one of these</h2>
      <p>Use the chat to send them one turn at a time.</p>

      <ul>
        <li>I need a refill for RX-5001, pickup at CityCare</li>
        <li>I need a metformin refill for pickup at CityCare</li>
        <li>How should I take it?</li>
      </ul>
    </aside>

    <section>
      <div id="log" aria-live="polite"></div>

      <form id="chat">
        <label for="text" class="sr"
          style="position:absolute;left:-999px">Message</label>
        <input id="text" name="text" autocomplete="off"
          placeholder="Ask for a refill, a correction, or directions">
        <button type="submit">Send</button>
      </form>
    </section>
  </main>

  <script>
    const log = document.getElementById("log");
    const directory = document.getElementById("directory");
    let sessionId = null;

    function add(role, text) {
      const node = document.createElement("div");
      node.className = "bubble " + role;
      node.textContent = text;
      log.appendChild(node);
      log.scrollTop = log.scrollHeight;
    }

    // Improvement 4: Handle directory loading failures.
    async function loadDirectory() {
      try {
        const response = await fetch("/api/catalog");

        if (!response.ok) {
          throw new Error("Unable to load catalog.");
        }

        const catalog = await response.json();

        document.getElementById("date").textContent =
          "Sample date " + catalog.today + ".";

        directory.replaceChildren();

        catalog.prescriptions.forEach((item) => {
          const node = document.createElement("li");

          node.textContent =
            item.rx_id + " " +
            item.medication + " " +
            item.strength + " (" +
            item.patient_id + ", refills " +
            item.refills_remaining + ")";

          directory.appendChild(node);
        });

      } catch (error) {
        directory.replaceChildren();

        const node = document.createElement("li");
        node.textContent =
          "Prescription directory is currently unavailable.";

        directory.appendChild(node);

        document.getElementById("date").textContent =
          "Directory loading failed.";

        console.error("Catalog loading failed:", error);
      }
    }

    // Initialize the assistant session.
    async function start() {
      await loadDirectory();

      try {
        const response = await fetch("/api/session", {
          method: "POST"
        });

        if (!response.ok) {
          throw new Error("Unable to start session.");
        }

        const session = await response.json();

        sessionId = session.session_id;
        add("assistant", session.greeting);

      } catch (error) {
        add(
          "assistant",
          "Unable to start the assistant. Please refresh the page."
        );

        console.error("Session initialization failed:", error);
      }
    }

    document.getElementById("chat").addEventListener(
      "submit",
      async (event) => {
        event.preventDefault();

        const input = document.getElementById("text");
        const text = input.value.trim();

        // Improvement 1: Prevent empty messages.
        if (!text) {
          add(
            "assistant",
            "Please enter a message before sending."
          );

          input.focus();
          return;
        }

        if (!sessionId) {
          add(
            "assistant",
            "The session is not ready. Please refresh the page."
          );
          return;
        }

        input.value = "";
        add("user", text);

        // Improvement 2: Handle frontend API errors.
        try {
          const response = await fetch("/api/message", {
            method: "POST",
            headers: {
              "Content-Type": "application/json"
            },
            body: JSON.stringify({
              session_id: sessionId,
              text: text
            })
          });

          const body = await response.json();

          if (!response.ok) {
            throw new Error(
              body.error || "Unable to process your message."
            );
          }

          add(
            "assistant",
            body.reply || "No response received."
          );

          await loadDirectory();

        } catch (error) {
          add(
            "assistant",
            "Sorry, something went wrong. Please try again."
          );

          console.error("Message request failed:", error);
        }
      }
    );

    start();
  </script>
</body>
</html>
"""


class App:
    def __init__(self):
        self.assistant = RefillAssistant()

    def catalog(self) -> dict:
        directory = self.assistant.directory

        return {
            "today": self.assistant.today.isoformat(),
            "synthetic": True,
            "prescriptions": [
                {
                    "rx_id": rx["rx_id"],
                    "patient_id": rx["patient_id"],
                    "medication": rx["medication"],
                    "strength": rx["strength"],
                    "refills_remaining": directory.refills_remaining(
                        rx["rx_id"]
                    ),
                    "controlled": rx["controlled"],
                }
                for rx in directory.prescriptions.values()
            ],
        }


def make_handler(app: App):

    class Handler(BaseHTTPRequestHandler):

        def log_message(self, fmt: str, *args) -> None:
            print("[web]", fmt % args)

        def _send(
            self,
            code: int,
            payload: dict | str,
            content_type: str
        ) -> None:
            body = (
                payload
                if isinstance(payload, str)
                else json.dumps(payload)
            )

            data = body.encode("utf-8")

            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802

            if self.path == "/api/catalog":
                try:
                    self._send(
                        200,
                        app.catalog(),
                        "application/json"
                    )
                except Exception:
                    self._send(
                        500,
                        {"error": "Unable to load prescription catalog."},
                        "application/json"
                    )
                return

            if self.path in {"/", "/index.html"}:
                self._send(
                    200,
                    PAGE,
                    "text/html; charset=utf-8"
                )
                return

            self._send(
                404,
                {"error": "Not found"},
                "application/json"
            )

        def do_POST(self) -> None:  # noqa: N802

            length = int(self.headers.get("Content-Length", "0"))
            raw = (
                self.rfile.read(length).decode("utf-8")
                if length
                else "{}"
            )

            try:
                body = json.loads(raw or "{}")
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._send(
                    400,
                    {"error": "Send valid JSON."},
                    "application/json"
                )
                return

            # Ensure the request body is a JSON object.
            if not isinstance(body, dict):
                self._send(
                    400,
                    {"error": "Request body must be a JSON object."},
                    "application/json"
                )
                return

            if self.path == "/api/session":
                session_id, greeting = app.assistant.new_session()

                self._send(
                    200,
                    {
                        "session_id": session_id,
                        "greeting": greeting
                    },
                    "application/json"
                )
                return

            if self.path == "/api/message":

                # Improvement 3: Validate required API fields.
                session_id = body.get("session_id")
                text = body.get("text")

                if not isinstance(session_id, str) or not session_id.strip():
                    self._send(
                        400,
                        {"error": "A valid session_id is required."},
                        "application/json"
                    )
                    return

                if not isinstance(text, str) or not text.strip():
                    self._send(
                        400,
                        {"error": "Message text cannot be empty."},
                        "application/json"
                    )
                    return

                try:
                    result = app.assistant.handle(
                        session_id,
                        text
                    )

                except KeyError:
                    self._send(
                        404,
                        {
                            "error":
                            "Unknown session. Refresh the page."
                        },
                        "application/json"
                    )
                    return

                self._send(
                    200,
                    {
                        "reply": result.response_text,
                        "intent": result.intent,
                        "state": result.snapshot
                    },
                    "application/json"
                )
                return

            self._send(
                404,
                {"error": "Not found"},
                "application/json"
            )

    return Handler


def main() -> None:
    host = os.environ.get("ASSISTANT_HOST", "127.0.0.1")
    port = int(os.environ.get("ASSISTANT_PORT", "8000"))

    server = ThreadingHTTPServer(
        (host, port),
        make_handler(App())
    )

    print(f"RefillDesk is at http://{host}:{port}")
    print("Sample data only. Press Ctrl+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
