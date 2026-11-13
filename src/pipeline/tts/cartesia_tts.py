"""Cartesia Sonic streaming TTS client.
Produces ultra-low TTFB audio chunks over WebSocket/HTTP.
"""

from typing import AsyncGenerator
import httpx
from src.config import settings
from src.pipeline.tts.base import BaseTTS, AudioChunkEvent
from src.utils.logger import logger


class CartesiaTTS(BaseTTS):
    """Cartesia streaming TTS client."""

    def __init__(self, api_key: str | None = None, voice_id: str | None = None):
        self.api_key = api_key or settings.CARTESIA_API_KEY
        self.voice_id = voice_id or settings.CARTESIA_VOICE_ID

    async def synthesize_stream(
        self,
        text: str,
        sample_rate: int = 16000
    ) -> AsyncGenerator[AudioChunkEvent, None]:
        if not text.strip() or not self.api_key:
            return

        url = "https://api.cartesia.ai/tts/bytes"
        headers = {
            "X-API-Key": self.api_key,
            "Cartesia-Version": "2024-06-10",
            "Content-Type": "application/json"
        }
        payload = {
            "model_id": "sonic-english",
            "transcript": text,
            "voice": {"mode": "id", "id": self.voice_id},
            "output_format": {
                "container": "raw",
                "encoding": "pcm_s16le",
                "sample_rate": sample_rate
            }
        }

        chunk_idx = 0
        chunk_size_bytes = 1280
        buffer = bytearray()

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                async with client.stream("POST", url, headers=headers, json=payload) as response:
                    if response.status_code != 200:
                        err = await response.aread()
                        logger.error(f"Cartesia error ({response.status_code}): {err.decode('utf-8', errors='ignore')}")
                        return

                    async for chunk in response.aiter_bytes():
                        buffer.extend(chunk)
                        while len(buffer) >= chunk_size_bytes:
                            pcm_frame = bytes(buffer[:chunk_size_bytes])
                            buffer = buffer[chunk_size_bytes:]
                            duration_ms = (len(pcm_frame) / 2) / sample_rate * 1000.0

                            yield AudioChunkEvent(
                                pcm_bytes=pcm_frame,
                                sample_rate=sample_rate,
                                chunk_index=chunk_idx,
                                is_final=False,
                                text_fragment=text,
                                duration_ms=duration_ms
                            )
                            chunk_idx += 1

                    if buffer:
                        pcm_frame = bytes(buffer)
                        yield AudioChunkEvent(
                            pcm_bytes=pcm_frame,
                            sample_rate=sample_rate,
                            chunk_index=chunk_idx,
                            is_final=True,
                            text_fragment=text,
                            duration_ms=(len(pcm_frame) / 2) / sample_rate * 1000.0
                        )

        except Exception as e:
            logger.error(f"Cartesia streaming error: {e}")

# Cartesia latency optimisation
