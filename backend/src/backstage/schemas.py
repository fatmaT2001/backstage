"""Schemas the agent and the API share."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
)

from backstage.data.models import Avatar, Difficulty, TrainingAgent

Detail = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]

AVATAR = (
    "The partner's look. Pick the one that fits their name, gender and age: mona (woman, bun and "
    "glasses), layla (woman in a headscarf), nour (young woman, long hair), huda (older woman, "
    "grey hair), tarek (man, beard, blazer), yousef (young man, curly hair), omar (older man, grey "
    "hair), adam (man in his 30s, stubble)."
)
Look = Annotated[Avatar, Field(description=AVATAR)]


class Objective(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


def distinct(objectives: list[Objective]) -> list[Objective]:
    if len({objective.title.casefold() for objective in objectives}) != len(objectives):
        raise ValueError("Use distinct training objectives.")
    return objectives


Objectives = Annotated[list[Objective], Field(min_length=1, max_length=5), AfterValidator(distinct)]


class Partner(BaseModel):
    """A role-play partner."""

    name: Detail
    role: Detail
    persona: Detail
    scenario: Detail
    difficulty: Difficulty
    language: Detail
    avatar: Look
    training_objectives: Objectives


class PartnerChanges(BaseModel):
    """Only the fields of a partner that change."""

    name: Detail | None = None
    role: Detail | None = None
    persona: Detail | None = None
    scenario: Detail | None = None
    difficulty: Difficulty | None = None
    language: Detail | None = None
    avatar: Look | None = None
    training_objectives: Annotated[
        Objectives | None, Field(description="The whole new list, when any objective changes.")
    ] = None


class AgentCard(Partner):
    """A saved partner as its tool answers with it. The app shows it in the partner panel."""

    agent_id: UUID
    status: Literal["created", "updated", "deleted"]
    # Partners made before looks existed have none.
    avatar: Avatar | None = None

    @classmethod
    def of(cls, agent: TrainingAgent, status: str) -> "AgentCard":
        fields = {name: getattr(agent, name) for name in Partner.model_fields}
        return cls(**fields, agent_id=agent.id, status=status)

    @classmethod
    def from_answer(cls, answer: str) -> "AgentCard | None":
        """The card in a tool's answer. None for any other answer."""
        try:
            return cls.model_validate_json(answer)
        except ValidationError:
            return None
