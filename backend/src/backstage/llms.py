"""The chat models, and for each job, which one answers and which one backs it up."""

from functools import cache

from langchain.chat_models import init_chat_model

from backstage.config import settings
from backstage.telemetry import trace_agents

MUSE = {
    "model": settings.openrouter_chat_model,
    "model_provider": "openai",
    "base_url": "https://openrouter.ai/api/v1",
    "api_key": settings.openrouter_api_key,
    "max_tokens": 4096,
    "timeout": 25,
    "max_retries": 0,
}
GROQ = {
    "model": settings.groq_chat_model,
    "model_provider": "groq",
    "api_key": settings.groq_api_key,
    "reasoning_effort": "low",
    "max_tokens": 4096,
    "timeout": 20,
    "max_retries": 0,
}
MODELS = {
    "muse_low": {**MUSE, "extra_body": {"reasoning": {"effort": "low"}}},
    "muse_minimal": {**MUSE, "extra_body": {"reasoning": {"effort": "minimal"}}},
    "groq": GROQ,
}

# The first model answers, and the next one takes over if it fails.
CHAT = ["muse_low", "groq"]
# Groq first keeps these off OpenRouter's request limit.
TITLES_AND_SUMMARIES = ["groq", "muse_low"]
# Minimal reasoning gives the same findings as low with about a fifth of the reasoning tokens.
REPORTS = ["muse_minimal", "groq"]


@cache
def load_model(name: str):
    trace_agents()
    return init_chat_model(**MODELS[name])


def with_backup(names: list[str], schema=None):
    """With a schema, each model answers in its shape."""
    models = [load_model(name) for name in names]
    if schema is not None:
        models = [model.with_structured_output(schema) for model in models]
    return models[0].with_fallbacks(models[1:])
