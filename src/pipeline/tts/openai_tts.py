"""OpenAI TTS streaming provider.
Streams raw PCM audio at 24kHz and resamples to 16kHz with minimal latency.
"""

import asyncio
from typing import AsyncGenerator
import httpx
from src.config import settings
from src.pipeline.tts.base import BaseTTS, AudioChunkEvent
from src.utils.audio import resample_audio
from src.utils.logger import logger


class OpenAITTS(BaseTTS):
    """OpenAI TTS-1 low-latency streaming client."""

    def __init__(
        self,
        api_key: str | None = None,
        voice: str = "alloy",
        model: str = "tts-1",
        base_url: str | None = None
    ):
        self.api_key = api_key or settings.OPENAI_API_KEY
        self.voice = voice or settings.OPENAI_TTS_VOICE
        self.model = model
        self.base_url = (base_url or settings.OPENAI_BASE_URL or "https://api.openai.com/v1").rstrip("/")

    async def synthesize_stream(
        self,
        text: str,
        sample_rate: int = 16000
    ) -> AsyncGenerator[AudioChunkEvent, None]:
        if not text.strip() or not self.api_key:
            return

        url = f"{self.base_url}/audio/speech"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": self.model,
            "voice": self.voice,
            "input": text,
            "response_format": "pcm"  # 24kHz 16-bit PCM raw bytes
        }

        chunk_idx = 0
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                async with client.stream("POST", url, headers=headers, json=payload) as response:
                    if response.status_code != 200:
                        err_text = await response.aread()
                        logger.error(f"OpenAI TTS error ({response.status_code}): {err_text.decode('utf-8', errors='ignore')}")
                        return

                    # Buffer 24kHz PCM chunks (e.g. 1920 bytes = 40ms at 24kHz)
                    chunk_size_24k = 1920
                    buffer = bytearray()

                    async for raw_bytes in response.aiter_bytes():
                        buffer.extend(raw_bytes)
                        while len(buffer) >= chunk_size_24k:
                            raw_chunk = bytes(buffer[:chunk_size_24k])
                            buffer = buffer[chunk_size_24k:]
                            # Resample from 24000Hz to 16000Hz
                            resampled_chunk = resample_audio(raw_chunk, 24000, sample_rate)
                            duration_ms = (len(resampled_chunk) / 2) / sample_rate * 1000.0

                            yield AudioChunkEvent(
                                pcm_bytes=resampled_chunk,
                                sample_rate=sample_rate,
                                chunk_index=chunk_idx,
                                is_final=False,
                                text_fragment=text,
                                duration_ms=duration_ms
                            )
                            chunk_idx += 1

                    # Remaining buffer
                    if buffer:
                        remainder = bytes(buffer)
                        resampled_chunk = resample_audio(remainder, 24000, sample_rate)
                        duration_ms = (len(resampled_chunk) / 2) / sample_rate * 1000.0
                        yield AudioChunkEvent(
                            pcm_bytes=resampled_chunk,
                            sample_rate=sample_rate,
                            chunk_index=chunk_idx,
                            is_final=True,
                            text_fragment=text,
                            duration_ms=duration_ms
                        )

        except Exception as e:
            logger.error(f"OpenAI TTS stream exception: {e}")

# openai_tts v2
