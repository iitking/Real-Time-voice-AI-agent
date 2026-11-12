"""ElevenLabs low-latency streaming TTS provider.
Requests raw 16kHz PCM (output_format=pcm_16000) for zero-latency conversion.
"""

from typing import AsyncGenerator
import httpx
from src.config import settings
from src.pipeline.tts.base import BaseTTS, AudioChunkEvent
from src.utils.logger import logger


class ElevenLabsTTS(BaseTTS):
    """ElevenLabs streaming TTS client with turbo models."""

    def __init__(
        self,
        api_key: str | None = None,
        voice_id: str | None = None,
        model_id: str = "eleven_turbo_v2_5"
    ):
        self.api_key = api_key or settings.ELEVENLABS_API_KEY
        self.voice_id = voice_id or settings.ELEVENLABS_VOICE_ID
        self.model_id = model_id

    async def synthesize_stream(
        self,
        text: str,
        sample_rate: int = 16000
    ) -> AsyncGenerator[AudioChunkEvent, None]:
        if not text.strip() or not self.api_key:
            return

        url = f"https://api.elevenlabs.io/v1/text-to-speech/{self.voice_id}/stream?output_format=pcm_16000&optimize_streaming_latency=4"
        headers = {
            "xi-api-key": self.api_key,
            "Content-Type": "application/json"
        }
        payload = {
            "text": text,
            "model_id": self.model_id,
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.8,
                "use_speaker_boost": True
            }
        }

        chunk_idx = 0
        chunk_size_bytes = 1280  # 40ms at 16kHz 16-bit
        buffer = bytearray()

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                async with client.stream("POST", url, headers=headers, json=payload) as response:
                    if response.status_code != 200:
                        err = await response.aread()
                        logger.error(f"ElevenLabs TTS error ({response.status_code}): {err.decode('utf-8', errors='ignore')}")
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
                        duration_ms = (len(pcm_frame) / 2) / sample_rate * 1000.0
                        yield AudioChunkEvent(
                            pcm_bytes=pcm_frame,
                            sample_rate=sample_rate,
                            chunk_index=chunk_idx,
                            is_final=True,
                            text_fragment=text,
                            duration_ms=duration_ms
                        )

        except Exception as e:
            logger.error(f"ElevenLabs streaming exception: {e}")

# ElevenLabs websocket stream
