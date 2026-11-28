"""The question each kind of test answers, phrased for a release stakeholder."""

INTENT_QUESTIONS = {
    "release": ("Release check", "Is this release ready at normal traffic?"),
    "peak": ("Peak event", "Will we handle the planned peak?"),
    "breaking_point": ("Breaking point", "How much load can we take before requirements break?"),
    "spike": ("Sudden spike", "Do we survive and recover from a sudden burst?"),
    "endurance": ("Endurance", "Does performance hold steady over a long run?"),
    "rate_limit": ("Rate limits", "Does throttling start where we expect, without other failures?"),
    "smoke": ("Smoke test", "Does the journey work at all?"),
}


def test_question(execution: dict) -> dict | None:
    intent = execution.get("test_intent")
    if intent not in INTENT_QUESTIONS:
        return None
    label, question = INTENT_QUESTIONS[intent]
    return {"intent": intent, "label": label, "question": question}
