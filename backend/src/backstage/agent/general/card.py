"""The partner card under a reply: the partner the reply proposed or created, read from the steps
saved with it. Plain dictionaries only, so the API can read it without loading the agent."""

import json

FIELDS = ("name", "role", "persona", "scenario", "difficulty", "language", "training_objectives")


def _answers(steps: list[dict] | None) -> list[dict]:
    """manage_agents answers in the steps, newest first."""
    answers = []
    for step in reversed(steps or []):
        if not isinstance(step, dict) or step.get("type") != "tool":
            continue
        data = step.get("data")
        if not isinstance(data, dict) or data.get("name") != "manage_agents":
            continue
        if data.get("status") == "error":
            continue
        try:
            answer = json.loads(data.get("content") or "")
        except (TypeError, ValueError):
            continue
        if isinstance(answer, dict):
            answers.append(answer)
    return answers


def _complete(partner: object) -> bool:
    return isinstance(partner, dict) and all(partner.get(field) for field in FIELDS)


def _partner(source: dict) -> dict:
    """The card's fields. Plans written before looks existed have no avatar."""
    return {**{field: source[field] for field in FIELDS}, "avatar": source.get("avatar")}


def proposed_agent(steps: list[dict] | None) -> dict | None:
    """The plan a reply proposed and the user has not agreed to yet."""
    for answer in _answers(steps):
        if answer.get("created"):
            return None
        if _complete(answer.get("plan")):
            return _partner(answer["plan"])
    return None


def agent_card(steps: list[dict] | None) -> dict | None:
    """The card to show under a reply: a plan to create, or the partner just created."""
    for answer in _answers(steps):
        if answer.get("created") and _complete(answer):
            return {
                "status": "created",
                "agent_id": answer["created"],
                **_partner(answer),
            }
        if _complete(answer.get("plan")):
            return {
                "status": "plan",
                "agent_id": None,
                **_partner(answer["plan"]),
            }
    return None
