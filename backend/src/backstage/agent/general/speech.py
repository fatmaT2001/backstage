from livekit.plugins import speechmatics

from backstage.config import settings


def make_stt() -> speechmatics.STT:
    """Preserve Speechmatics' bilingual pack identifier through language normalization."""
    model = speechmatics.STT(api_key=settings.speechmatics_api_key, language="ar_en")
    model._stt_options.language = "ar_en"
    return model
