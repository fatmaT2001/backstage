"""Use the same Muse settings as Sarjy. Fall back only during generation, never tool execution."""

from functools import lru_cache

from backstage.config import settings


@lru_cache
def _muse(effort: str):
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=settings.openrouter_chat_model,
        api_key=settings.openrouter_api_key,
        base_url="https://openrouter.ai/api/v1",
        max_tokens=4096,
        timeout=25,
        max_retries=0,
        extra_body={"reasoning": {"effort": effort}},
    )


@lru_cache
def _model(provider: str):
    if provider == "muse":
        llm = _muse("low")
    elif provider == "groq":
        from langchain_groq import ChatGroq

        llm = ChatGroq(
            model=settings.groq_chat_model,
            api_key=settings.groq_api_key,
            reasoning_effort="low",
            max_tokens=4096,
            timeout=20,
            max_retries=0,
        )
    else:
        from langchain_google_genai import ChatGoogleGenerativeAI

        llm = ChatGoogleGenerativeAI(
            model=settings.gemini_chat_model,
            api_key=settings.gemini_api_key,
            reasoning_effort="minimal",
            timeout=20,
            max_retries=1,
        )
    return llm


def configured_models():
    return [
        _model(provider)
        for provider, key in (
            ("muse", settings.openrouter_api_key),
            ("groq", settings.groq_api_key),
            ("gemini", settings.gemini_api_key),
        )
        if key
    ]


def _first_with_fallbacks(models, schema):
    """With a schema, each model answers in its shape."""
    if schema is not None:
        models = [model.with_structured_output(schema) for model in models]
    if not models:
        raise RuntimeError("No chat model configured")
    return models[0].with_fallbacks(models[1:]) if len(models) > 1 else models[0]


def single_call_model(schema=None):
    """For single calls outside the agent loop, such as titles and summaries. Groq first keeps them
    off OpenRouter's request limit."""
    models = [
        _model(provider)
        for provider, key in (
            ("groq", settings.groq_api_key),
            ("gemini", settings.gemini_api_key),
            ("muse", settings.openrouter_api_key),
        )
        if key
    ]
    return _first_with_fallbacks(models, schema)


def report_model(schema):
    """For session reports: Muse first, with minimal reasoning, which gives the same findings as
    low with about a fifth of the reasoning tokens."""
    models = [_muse("minimal")] if settings.openrouter_api_key else []
    models += [
        _model(provider)
        for provider, key in (
            ("groq", settings.groq_api_key),
            ("gemini", settings.gemini_api_key),
        )
        if key
    ]
    return _first_with_fallbacks(models, schema)
