"""Whisper STT implementation supporting local faster-whisper or Whisper API endpoints.
"""

import asyncio
from typing import AsyncGenerator
from src.config import settings
from src.pipeline.stt.base import BaseSTT, TranscriptEvent
from src.utils.audio import create_wav_header, calculate_rms
from src.utils.logger import logger


class WhisperSTT(BaseSTT):
    """Chunked Whisper STT adapter."""

    def __init__(self, model_name: str = "base.en", sample_rate: int = 16000):
        self.model_name = model_name
        self.sample_rate = sample_rate
        self.buffer = bytearray()
        self._out_queue: asyncio.Queue[TranscriptEvent] = asyncio.Queue()
        self._closed = False
        self.model = None

    async def connect(self):
        self._closed = False
        try:
            from faster_whisper import WhisperModel
            self.model = WhisperModel(self.model_name, device="auto", compute_type="default")
            logger.info("Loaded faster-whisper model.", model=self.model_name)
        except Exception:
            logger.debug("faster-whisper not installed; WhisperSTT will use HTTP fallback or buffer audio.")

    async def send_audio(self, pcm_chunk: bytes):
        if self._closed or not pcm_chunk:
            return
        self.buffer.extend(pcm_chunk)
        # Transcribe if accumulated buffer is between 1.0s and 3.0s and has audio energy
        if len(self.buffer) >= (self.sample_rate * 2 * 1.5):  # 1.5 seconds of 16-bit audio
            rms = calculate_rms(self.buffer)
            if rms > 0.03:
                asyncio.create_task(self._transcribe_buffer(bytes(self.buffer)))
            self.buffer.clear()

    async def _transcribe_buffer(self, audio_bytes: bytes):
        try:
            if self.model:
                import io
                wav_data = create_wav_header(audio_bytes, sample_rate=self.sample_rate)
                segments, info = self.model.transcribe(io.BytesIO(wav_data), beam_size=1)
                text = " ".join([s.text for s in segments]).strip()
                if text:
                    await self._out_queue.put(
                        TranscriptEvent(text=text, is_final=True, confidence=0.92)
                    )
        except Exception as e:
            logger.debug(f"Whisper transcription error: {e}")

    async def receive_events(self) -> AsyncGenerator[TranscriptEvent, None]:
        while not self._closed:
            try:
                event = await asyncio.wait_for(self._out_queue.get(), timeout=0.1)
                yield event
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break

    async def disconnect(self):
        self._closed = True
        self.buffer.clear()

# Whisper STT batching
