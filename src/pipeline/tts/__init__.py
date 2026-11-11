"""TTS module factory."""

from src.config import settings
from src.pipeline.tts.base import BaseTTS
from src.pipeline.tts.elevenlabs_tts import ElevenLabsTTS
from src.pipeline.tts.cartesia_tts import CartesiaTTS
from src.pipeline.tts.openai_tts import OpenAITTS
from src.pipeline.tts.edge_tts_adapter import EdgeTTSAdapter
from src.pipeline.tts.mock_tts import MockTTS
from src.utils.logger import logger


def get_tts_provider(provider_name: str | None = None) -> BaseTTS:
    """Factory to instantiate configured TTS engine with automatic fallback."""
    provider = provider_name or settings.TTS_PROVIDER

    if provider == "elevenlabs" and settings.ELEVENLABS_API_KEY:
        return ElevenLabsTTS(
            api_key=settings.ELEVENLABS_API_KEY,
            voice_id=settings.ELEVENLABS_VOICE_ID
        )
    elif provider == "cartesia" and settings.CARTESIA_API_KEY:
        return CartesiaTTS(
            api_key=settings.CARTESIA_API_KEY,
            voice_id=settings.CARTESIA_VOICE_ID
        )
    elif provider == "openai" and settings.OPENAI_API_KEY:
        return OpenAITTS(
            api_key=settings.OPENAI_API_KEY,
            voice=settings.OPENAI_TTS_VOICE,
            base_url=settings.OPENAI_BASE_URL
        )
    elif provider == "edge_tts":
        return EdgeTTSAdapter(voice=settings.EDGE_TTS_VOICE)
    else:
        if provider != "mock":
            logger.info(f"TTS provider '{provider}' requested without active credentials. Using MockTTS.")
        return MockTTS(sample_rate=settings.AUDIO_SAMPLE_RATE)
