"""AI judge for the parts of a drafted plan that fixed checks cannot score.

Fixed checks decide everything they can (grounding, captures, rules, profile, script).
The judge only scores four questions that need judgement, against a fixed guide, each
0, 1 or 2 with a one-sentence reason. The guide never changes between runs, so scores
from different models and different days can be compared.
"""

from __future__ import annotations

import json

from pydantic import BaseModel, Field

from perfagent.contracts.load_model import LoadModel

CRITERIA: dict[str, str] = {
    "journeys_realistic": (
        "Do the journeys follow what a real user of this system does to reach the goal, in a sensible "
        "order? 2: yes for every journey. 1: mostly, with one odd step or order. 0: they do not."
    ),
    "names_clear": (
        "Would a tester understand every journey and step name without reading the paths? "
        "2: all names are plain and specific. 1: some are vague or technical. 0: most are unclear."
    ),
    "load_fits_goal": (
        "Does the load shape, size and length suit the stated goal (for example a sale peak, a soak, "
        "a smoke check)? 2: clearly. 1: workable but not what the goal suggests. 0: it does not suit it."
    ),
    "checks_meaningful": (
        "Do the response checks show the request really worked (a status plus a field or text that "
        "proves success), not only that something answered? 2: yes on the important steps. "
        "1: status codes only. 0: important steps have no checks."
    ),
}
MAX_POINTS = 2 * len(CRITERIA)

JUDGE_SYSTEM_PROMPT = (
    "You are grading a load test plan drafted for a performance tester. Score each criterion with "
    "0, 1 or 2 using exactly the guide given, and give one short sentence of reason. Judge only "
    "what the plan contains; do not suggest new endpoints. Be strict: 2 means nothing to improve.\n\n"
    "Guide:\n" + "\n".join(f"- {key}: {text}" for key, text in CRITERIA.items())
)


class CriterionScore(BaseModel):
    criterion: str
    points: int = Field(ge=0, le=2)
    reason: str = Field(default="", max_length=400)


class JudgeScores(BaseModel):
    scores: list[CriterionScore]


def judge_prompt(model: LoadModel, goal: str) -> str:
    plan = {
        "goal": goal,
        "load_profile": model.load_profile.model_dump(mode="json", exclude_none=True),
        "thresholds": [th.model_dump(mode="json", exclude_none=True) for th in model.thresholds],
        "journeys": [
            {
                "name": sc.name,
                "weight": sc.weight,
                "think_time": sc.think_time.model_dump(mode="json"),
                "steps": [
                    {
                        "name": step.name,
                        "request": f"{step.method.value} {step.path}",
                        "checks": [a.model_dump(mode="json", exclude_none=True) for a in step.assertions or []],
                        "saves": [ex.var for ex in step.extract or []],
                    }
                    for step in sc.steps
                ],
            }
            for sc in model.scenarios
        ],
    }
    return "Plan to grade:\n" + json.dumps(plan, indent=1)[:60_000]


def judge_plan(provider, model: LoadModel, goal: str) -> dict:
    """Score a plan with the AI judge. Unknown or missing criteria count as 0 points."""
    from perfagent import tracing

    tracing.set_step("eval_judge")
    try:
        result = provider.structured(
            response_model=JudgeScores, system=JUDGE_SYSTEM_PROMPT, user=judge_prompt(model, goal)
        )
    finally:
        tracing.set_step("")
    given = {item.criterion: item for item in result.scores if item.criterion in CRITERIA}
    criteria = [
        {
            "criterion": key,
            "points": given[key].points if key in given else 0,
            "reason": given[key].reason if key in given else "not scored by the judge",
        }
        for key in CRITERIA
    ]
    points = sum(item["points"] for item in criteria)
    return {"score": round(points / MAX_POINTS, 3), "points": points, "max": MAX_POINTS, "criteria": criteria}


__all__ = ["CRITERIA", "JUDGE_SYSTEM_PROMPT", "JudgeScores", "judge_plan", "judge_prompt"]
