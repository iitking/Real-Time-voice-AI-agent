"""Mock and simulated STT provider for offline development, integration tests, and CI.
"""

import asyncio
import time
from typing import AsyncGenerator
from src.pipeline.stt.base import BaseSTT, TranscriptEvent
from src.utils.audio import calculate_rms
from src.utils.logger import logger


class MockSTT(BaseSTT):
    """Simulated streaming STT that generates transcripts based on audio energy or injected prompts."""

    DEFAULT_DIALOGUES = [
        "Hi, I want to book an appointment with Dr. Sharma tomorrow afternoon.",
        "Yes, 3:00 PM works perfectly for me. My name is Rahul Verma.",
        "Could you tell me the consultation fee and what documents I need to bring?",
        "Wait, can I reschedule that to Friday instead?",
        "Thank you so much for your help. Bye!",
    ]

    def __init__(self, sample_rate: int = 16000, simulated_latency_ms: float = 75.0):
        self.sample_rate = sample_rate
        self.simulated_latency_ms = simulated_latency_ms
        self._out_queue: asyncio.Queue[TranscriptEvent] = asyncio.Queue()
        self._closed = False
        self._dialogue_idx = 0
        self._accumulated_bytes = bytearray()
        self._injected_text: str | None = None
        self._is_speaking = False

    def inject_transcript(self, text: str):
        """Pre-set the next transcript text for deterministic testing."""
        self._injected_text = text

    async def connect(self):
        self._closed = False
        logger.info("Mock STT initialized.")

    async def send_audio(self, pcm_chunk: bytes):
        """Simulate processing audio. When sufficient speech audio arrives, emit interim and final text."""
        if self._closed or not pcm_chunk:
            return

        rms = calculate_rms(pcm_chunk)
        if rms > 0.05:
            self._accumulated_bytes.extend(pcm_chunk)
            if not self._is_speaking and len(self._accumulated_bytes) > 3200:  # ~100ms
                self._is_speaking = True
                # Pick text
                text = self._injected_text or self.DEFAULT_DIALOGUES[self._dialogue_idx % len(self.DEFAULT_DIALOGUES)]
                words = text.split()
                # Emit interim word
                interim_text = " ".join(words[:max(1, len(words) // 2)])
                await self._out_queue.put(
                    TranscriptEvent(text=interim_text, is_final=False, confidence=0.88)
                )

        else:
            # Silence: if we had accumulated speech audio, finish the turn
            if self._is_speaking and len(self._accumulated_bytes) > 8000:
                await asyncio.sleep(self.simulated_latency_ms / 1000.0)
                text = self._injected_text or self.DEFAULT_DIALOGUES[self._dialogue_idx % len(self.DEFAULT_DIALOGUES)]
                self._injected_text = None
                self._dialogue_idx += 1
                self._accumulated_bytes.clear()
                self._is_speaking = False

                await self._out_queue.put(
                    TranscriptEvent(
                        text=text,
                        is_final=True,
                        confidence=0.98,
                        speech_final=True
                    )
                )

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
