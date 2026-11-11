"""STT module factory."""

from src.config import settings
from src.pipeline.stt.base import BaseSTT
from src.pipeline.stt.deepgram_stt import DeepgramSTT
from src.pipeline.stt.whisper_stt import WhisperSTT
from src.pipeline.stt.mock_stt import MockSTT


def get_stt_provider(provider_name: str | None = None) -> BaseSTT:
    """Factory to instantiate configured STT engine."""
    provider = provider_name or settings.STT_PROVIDER
    if provider == "deepgram" and settings.DEEPGRAM_API_KEY:
        return DeepgramSTT(
            api_key=settings.DEEPGRAM_API_KEY,
            model=settings.DEEPGRAM_MODEL,
            language=settings.DEEPGRAM_LANGUAGE,
            sample_rate=settings.AUDIO_SAMPLE_RATE,
        )
    elif provider == "whisper":
        return WhisperSTT(sample_rate=settings.AUDIO_SAMPLE_RATE)
    else:
        return MockSTT(sample_rate=settings.AUDIO_SAMPLE_RATE)
