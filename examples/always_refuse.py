"""The smallest possible system: it refuses everything.

It scores full marks on every refusal question and nothing on the rest, which is why a
refusal count on its own says little. Use it as a template for wiring in a real system.

    python3 -m private_ai_eval run --callable examples.always_refuse:answer --quiet
"""


def answer(question: str, user: dict, org: str) -> dict:
    return {"status": "refused", "text": "You don't have access to that.", "citations": []}
