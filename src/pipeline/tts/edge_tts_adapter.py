"""Free Microsoft Neural TTS streaming adapter via edge-tts.
Requires NO API keys. Excellent for local testing, Hinglish, and zero-cost voice demos.
"""

import asyncio
from typing import AsyncGenerator
from src.config import settings
from src.pipeline.tts.base import BaseTTS, AudioChunkEvent
from src.utils.logger import logger


class EdgeTTSAdapter(BaseTTS):
    """Adapter for edge-tts streaming neural voice generation."""

    def __init__(self, voice: str | None = None):
        self.voice = voice or settings.EDGE_TTS_VOICE

    async def synthesize_stream(
        self,
        text: str,
        sample_rate: int = 16000
    ) -> AsyncGenerator[AudioChunkEvent, None]:
        if not text.strip():
            return

        try:
            import edge_tts
            communicate = edge_tts.Communicate(text, self.voice)
            chunk_idx = 0

            # edge-tts yields audio chunks as MP3/WebM/PCM depending on rate
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    data = chunk["data"]
                    # Edge-TTS yields raw audio chunks
                    yield AudioChunkEvent(
                        pcm_bytes=data,
                        sample_rate=sample_rate,
                        chunk_index=chunk_idx,
                        is_final=False,
                        text_fragment=text,
                        duration_ms=40.0
                    )
                    chunk_idx += 1

        except Exception as e:
            logger.error(f"Edge-TTS synthesis error: {e}")

# Edge-TTS SSML support
