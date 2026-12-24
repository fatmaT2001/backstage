"""The Evaluation Agent: one model call turns a session's transcript into its report."""

from collections.abc import Sequence

from pydantic import BaseModel, Field

from backstage.data.models import TrainingAgent
from backstage.llms import single_call_model

from .prompt import build_prompt


class Assessment(BaseModel):
    title: str = Field(description="The objective, as given.")
    score: int | None = Field(
        description="Out of 100, or null when the call gave no chance to show it."
    )
    feedback: str


class Evaluation(BaseModel):
    summary: str
    training_objectives: list[Assessment]


def overall_score(scores: Sequence[int | None]) -> int | None:
    """The rounded average of the scores given, or None when none were."""
    given = [score for score in scores if score is not None]
    return round(sum(given) / len(given)) if given else None


def to_report(objectives: Sequence[dict], evaluation: Evaluation) -> dict:
    """The report as the API returns it. Each objective keeps its own title, and one the model
    skipped is not assessed."""
    assessments = []
    for index, objective in enumerate(objectives):
        score, feedback = None, "Not assessed in this session."
        if index < len(evaluation.training_objectives):
            assessment = evaluation.training_objectives[index]
            feedback = assessment.feedback
            if assessment.score is not None:
                score = max(0, min(100, assessment.score))
        assessments.append({"title": objective["title"], "score": score, "feedback": feedback})
    return {
        "summary": evaluation.summary,
        "training_objectives": assessments,
        "overall_score": overall_score([assessment["score"] for assessment in assessments]),
    }


async def write_report(agent: TrainingAgent, lines: Sequence[tuple[str, str]]) -> dict:
    transcript = "\n".join(
        f"{'User' if role == 'user' else agent.name}: {text}" for role, text in lines
    )
    evaluation = await single_call_model(Evaluation).ainvoke(build_prompt(agent, transcript))
    return to_report(agent.training_objectives, evaluation)
