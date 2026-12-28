from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    supabase_url: str
    frontend_url: str = "http://localhost:3000"
    livekit_url: str = ""
    livekit_api_key: str = ""
    livekit_api_secret: str = ""
    openrouter_api_key: str = ""
    openrouter_chat_model: str = "meta/muse-ember-1.1"
    groq_api_key: str = ""
    groq_chat_model: str = "openai/gpt-oss-120b"
    tavily_api_key: str = ""
    speechmatics_api_key: str = ""
    tts_model: str = "cartesia/sonic-3"
    tts_voice: str = "a167e0f3-df7e-4d52-a9c3-f949145efdab"
    tts_arabic_language: str = "ar"
    role_play_model: str = "google/gemini-3.8-live"
    # Without an endpoint, tracing is off.
    otel_exporter_otlp_endpoint: str = ""
    otel_exporter_otlp_headers: str = ""
    # Without a key, nothing goes to LangSmith.
    langsmith_api_key: str = ""
    langsmith_project: str = "backstage"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
