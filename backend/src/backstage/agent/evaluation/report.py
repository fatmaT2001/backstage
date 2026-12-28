"""The Evaluation Agent: one model call turns a session's transcript into its report."""

from collections.abc import Sequence

from pydantic import BaseModel, Field

from backstage.data.models import TrainingAgent
from backstage.llms import REPORTS, with_backup

from .prompt import build_prompt


class Assessment(BaseModel):
    title: str = Field(description="The objective, as given.")
    what_worked: str | None = Field(
        description="One or two sentences. Null when nothing the user did served the objective."
    )
    what_to_improve: str | None = Field(
        description="One or two sentences. Null when the objective was done fully or never came up."
    )
    you_said: str | None = Field(
        description="One of the user's lines, word for word from the transcript. Null when there "
        "is no line to rewrite."
    )
    try_instead: str | None = Field(
        description="The same line, said better. Null when you_said is null."
    )
    score: int | None = Field(
        description="0 to 100, or null when the call never reached the objective."
    )


class Evaluation(BaseModel):
    training_objectives: list[Assessment] = Field(
        description="One assessment per objective, in the order given."
    )
    summary: str = Field(description="Two or three sentences.")
    recommendations: list[str] = Field(
        description="Two or three, the most important first, one sentence each."
    )


def overall_score(scores: Sequence[int | None]) -> int | None:
    """The rounded average of the scores given, or None when none were."""
    given = [score for score in scores if score is not None]
    return round(sum(given) / len(given)) if given else None


def to_report(objectives: Sequence[dict], evaluation: Evaluation) -> dict:
    """The report as the API returns it. Each objective keeps its own title, and one the model
    skipped is not assessed."""
    assessments = []
    for index, objective in enumerate(objectives):
        assessment = {
            "title": objective["title"],
            "score": None,
            "what_worked": None,
            "what_to_improve": None,
            "you_said": None,
            "try_instead": None,
        }
        if index < len(evaluation.training_objectives):
            given = evaluation.training_objectives[index]
            assessment["what_worked"] = given.what_worked
            assessment["what_to_improve"] = given.what_to_improve
            # The page shows the pair together, so half of one is dropped.
            if given.you_said and given.try_instead:
                assessment["you_said"] = given.you_said
                assessment["try_instead"] = given.try_instead
            if given.score is not None:
                assessment["score"] = max(0, min(100, given.score))
        assessments.append(assessment)
    return {
        "summary": evaluation.summary,
        "training_objectives": assessments,
        "recommendations": evaluation.recommendations[:3],
        "overall_score": overall_score([assessment["score"] for assessment in assessments]),
    }


def transcript_text(agent: TrainingAgent, lines: Sequence[tuple[str, str]]) -> str:
    return "\n".join(f"{'User' if role == 'user' else agent.name}: {text}" for role, text in lines)


async def write_report(agent: TrainingAgent, lines: Sequence[tuple[str, str]]) -> dict:
    prompt = build_prompt(agent, transcript_text(agent, lines))
    evaluation = await with_backup(REPORTS, Evaluation).ainvoke(prompt, {"run_name": "report"})
    return to_report(agent.training_objectives, evaluation)
