# Conversational Prescription Refill Assistant

## Project Overview

This project is a Phase I implementation for Conversational AI (S1-26_AIMLCZG521), Appendix A, Project 8: a prescription refill request assistant.

The assistant helps patients complete a synthetic prescription refill request through a multi-turn conversation. It maintains dialogue context across turns, asks for required information that is still missing, accepts corrections, and either creates a pickup or delivery request or files a review case.

The application uses synthetic patient, prescription, and pharmacy records. It does not contact real pharmacies or use real patient data.

The release decision is controlled by a coded safety gate. A neural model is not loaded, so there is no model identifier or quantization setting. Batch size is one utterance.

## Module Implementation and Ownership

### 1. Conversation Engine

- **Member:** Shakthi Ganesh R
- **Module:** Conversation Engine
- **Main file:** `refill_assistant/engine.py`

**Key Functionalities**

- Orchestrates the overall conversational workflow.
- Integrates NLU, dialogue policy, domain logic, retrieval, and NLG modules.
- Creates and manages individual conversation sessions.
- Maintains dialogue state across multiple user interactions.
- Processes user messages and generates corresponding assistant responses.
- Provides session-based conversation handling.
- Supports multi-turn conversation execution.
- Provides a common interface for both CLI and web-based interactions.

### 2. Natural Language Generation (NLG)

- **Member:** Shakthi Ganesh R
- **Module:** Natural Language Generation
- **Main file:** `refill_assistant/nlg.py`

**Key Functionalities**

- Generates natural language responses using predefined templates.
- Produces context-aware conversational responses based on dialogue state and system actions.
- Generates refill summaries containing patient, prescription, pharmacy, and fulfillment information.
- Presents confirmation prompts before submitting refill requests.
- Communicates successful refill submissions and review-case outcomes.
- Generates responses for medication instruction and prescription status queries.
- Handles greetings, help requests, cancellations, errors, and unsupported requests.
- Includes relevant medication guide information in responses when available.

### 3. Command-Line Interface (CLI)

- **Member:** Shakthi Ganesh R
- **Module:** Command-Line Interface
- **Main file:** `refill_assistant/cli.py`

**Key Functionalities**

- Provides an interactive terminal-based interface.
- Initializes a new assistant conversation session.
- Displays the initial greeting and session information.
- Accepts user messages through terminal input.
- Passes user messages to the conversation engine.
- Displays generated assistant responses.
- Supports continuous multi-turn conversations.
- Handles exit commands, keyboard interruptions, and end-of-input events.

### 4. Web Interface

- **Member:** Mounica M
- **Module:** Web Interface
- **Main file:** `refill_assistant/web.py`

**Key Functionalities**

- Provides a browser-based interface for interacting with the assistant.
- Integrates the web interface with the conversation engine.
- Supports session creation and message processing through HTTP endpoints.
- Maintains conversation sessions during browser interactions.
- Displays user messages and assistant responses.
- Provides an API endpoint to retrieve the synthetic prescription catalog.
- Uses Python's built-in HTTP server.

**HTTP Endpoints**

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Serves the browser interface |
| GET | `/index.html` | Serves the browser interface |
| GET | `/api/catalog` | Returns the synthetic prescription catalog |
| POST | `/api/session` | Creates a new conversation session |
| POST | `/api/message` | Processes a user message and returns the assistant response |

### 5. Natural Language Understanding (NLU)

- **Member:** Mounica M
- **Module:** Natural Language Understanding
- **Main file:** `refill_assistant/nlu.py`

**Key Functionalities**

- Text normalization.
- Intent classification.
- Prescription, patient, and pharmacy ID extraction.
- Fulfillment detection (pickup/delivery).
- Correction detection.
- Confirmation handling using dialogue context.
- Candidate option selection.
- Input length handling.

**NLU Test Coverage**

The NLU test coverage includes:

1. Identifier normalization.
2. Confirmation context.
3. Last prescription ID selection.
4. Latest fulfillment selection.
5. Candidate index extraction.
6. Empty input handling.

The supplied project archive currently contains `tests/test_assistant.py`, which includes NLU-related checks.

### 6. Dialogue State Management

- **Member:** Hariharan A
- **Module:** Dialogue State Management
- **Main file:** `refill_assistant/state.py`

**Key Functionalities**

- Maintains the current dialogue context throughout multi-turn conversations.
- Stores conversation history and tracks user interactions.
- Maintains patient, prescription, and pharmacy information collected during the conversation.
- Tracks fulfillment preferences, including pickup and delivery details.
- Stores pending requests and intermediate dialogue information.
- Preserves previously collected information when users provide additional details or corrections.
- Supports context-aware conversation handling across multiple dialogue turns.
- Provides structured state management for the conversation engine and dialogue policy.
- Maintains the information required to generate refill summaries and process confirmation requests.

### 7. Dialogue Policy

- **Member:** Hariharan A
- **Module:** Dialogue Policy
- **Main file:** `refill_assistant/policy.py`

**Key Functionalities**

- Controls the dialogue flow and determines the assistant's next action based on the current conversation state.
- Identifies missing mandatory information required to process prescription refill requests.
- Determines which information should be requested from the user at each stage of the conversation.
- Handles corrections and updates to previously collected information.
- Manages dialogue transitions between information collection, validation, and confirmation.
- Determines when sufficient information is available to generate a refill confirmation summary.
- Controls confirmation handling before submitting refill requests.
- Coordinates with the coded safety gate and domain logic to support appropriate request handling.
- Supports review-case routing when refill requests require additional review.
- Ensures that refill requests are not submitted without explicit user confirmation.
  
## Supporting Modules

| Module | File | Responsibility |
|---|---|---|
| Dialogue State | `state.py` | Maintains conversation context, dialogue history, and pending requests. |
| Dialogue Policy | `policy.py` | Controls dialogue flow, missing information, corrections, confirmation, and submission decisions. |
| Domain Logic | `domain.py` | Manages synthetic patient, prescription, and pharmacy records, refill validation, and request submission. |
| Retrieval | `retrieval.py` | Retrieves relevant information from the synthetic medication guide. |
| Scenarios | `scenarios.py` | Defines and executes scripted conversational scenarios. |
| Demo | `demo.py` | Executes scenarios and generates transcripts and execution metrics. |

## Project Structure

```text
Conversational-AI-Group-30/
│
├── refill_assistant/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── demo.py
│   ├── engine.py
│   ├── nlg.py
│   ├── nlu.py
│   ├── web.py
│   ├── domain.py
│   ├── policy.py
│   ├── retrieval.py
│   ├── scenarios.py
│   └── state.py
│
├── data/
│   ├── medication_guide.json
│   ├── patients.json
│   ├── pharmacies.json
│   └── prescriptions.json
│
├── tests/
│   └── test_assistant.py
│
├── evidence/
│   ├── screenshots/
│   ├── transcripts/
│   └── metrics.json
│
├── tools/
│   └── render_report.py
│
├── README.md
├── requirements.txt
├── pytest.ini
├── .env.example
├── .gitignore
├── REPORT.pdf
└── REPORT.html
```

## Technologies and Dependencies

- Python 3.12
- Python standard library
- Pytest 8.3.4 for testing
- Built-in HTTP server for the web interface
- JSON-based synthetic data storage

The assistant uses deterministic pattern-based natural language understanding and a frame-based dialogue policy. No external neural model, inference server, or API key is required.

## Setup and Installation

Clone the repository:

```bash
git clone https://github.com/Shakthi-Ganesh-R/Conversational-AI-Group-30.git
cd Conversational-AI-Group-30
```

Create and activate a virtual environment.

**Windows PowerShell:**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Running the Application

### Command-Line Interface

Start the terminal-based assistant:

```bash
python -m refill_assistant
```

### Web Interface

Start the browser-based assistant:

```bash
python -m refill_assistant.web
```

Open the following URL in your browser:

```text
http://127.0.0.1:8000
```

### Scenario Demo

Execute the scripted conversational scenarios:

```bash
python -m refill_assistant.demo
```

The demo generates conversational transcripts under `evidence/transcripts/` and execution metrics in `evidence/metrics.json`.

## Running Tests

Execute the test suite:

```bash
python -m pytest -q
```

The current test suite covers NLU-related checks, domain validation, refill handling, medication guide retrieval, and scripted conversational scenarios.

## Sample User Interactions

Users can interact with the assistant using natural language.

Examples:

- `I need a refill for RX-5001, pickup at CityCare`
- `I need a metformin refill for pickup at CityCare`
- `actually pickup at Riverside`
- `How should I take it?`
- `how many refills are left?`

The assistant maintains conversational context, collects missing information, accepts corrections, and presents a confirmation summary before submitting a refill request.

Say `cancel` to drop the current dialogue frame. Nothing is submitted until the user replies `yes` to the latest confirmation summary.

## Safety and Scope

- Uses synthetic patient, prescription, and pharmacy information.
- Does not connect to real pharmacies or external healthcare systems.
- Uses a coded safety gate to determine whether a refill can be approved or requires review.
- Requires explicit user confirmation before submitting a request.
- Routes expired prescriptions, controlled substances, prescriptions with no remaining refills, and dosage-change requests for review.
- Review cases are not sent for dispensing and do not decrement the refill count.
- Provides medication information only from the included synthetic medication guide.
- Does not guess answers when the requested information is unavailable in the guide.

This application is an academic prototype and is not intended for real-world medical use.

## Execution Results

The recorded Phase I execution produced the following results:

| Metric | Result |
|---|---:|
| Total scripted scenarios | 14 |
| Scenarios passed | 14 |
| Negative or edge scenarios | 8 |
| Negative or edge scenarios passed | 8 |
| Task success rate | 100% |
| Safety gate failures | 0 |

The recorded execution used the sample date `2026-12-05`.

## AI Assistance

The initial project implementation was drafted with AI coding assistance. The respective module owners reviewed and validated their contributions through implementation checks and testing.

Each module owner is responsible for understanding and demonstrating their assigned module and its integration with the overall application.

## Assignment Deliverables

- Conversational prescription refill assistant implementation.
- Module-wise development and integration.
- Unit tests and scripted scenario execution.
- Execution evidence, screenshots, and conversation transcripts.
- Technical project report.
- GitHub repository containing the project implementation.
