"""Voice AI provider factory."""

from app.config import Settings
from app.providers.base import VoiceProvider
from app.providers.gemini_live import GeminiLiveProvider


def create_voice_provider(settings: Settings) -> VoiceProvider:
    """Instantiate the configured voice provider."""
    provider_name = settings.voice_provider.strip().lower()
    if provider_name == "gemini_live":
        return GeminiLiveProvider(settings)
    raise ValueError(
        f"Unsupported VOICE_PROVIDER '{settings.voice_provider}'. "
        "Supported providers: gemini_live."
    )
