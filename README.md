
# Prescription Refill Assistant — NLU Module

## Project Overview
This module implements Natural Language Understanding (NLU)
for a conversational prescription refill assistant.

It interprets user messages, identifies intents, extracts
entities, and detects conversational context.

## Module Owner
- Member: Mounica M
- Module: Natural Language Understanding
- Main file: `refill_assistant/nlu.py`

## Key Functionalities
- Text normalization
- Intent classification
- Prescription, patient and pharmacy ID extraction
- Fulfillment detection (pickup/delivery)
- Correction detection
- Confirmation handling using dialogue context
- Candidate option selection
- Input length handling

## Tests
NLU test coverage is maintained in:

`tests/test_nlu.py`

The tests cover:
1. Identifier normalization
2. Confirmation context
3. Last prescription ID selection
4. Latest fulfillment selection
5. Candidate index extraction
6. Empty input handling

## Dependencies
This module integrates with the main Prescription Refill
Assistant application and requires its supporting modules.

## AI Assistance
The initial project implementation was drafted with
AI coding assistance. The module owner reviewed and
validated the contribution through testing.
