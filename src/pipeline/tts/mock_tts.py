"""Mock TTS generator producing rhythmic synthetic PCM audio chunks with realistic speech timing.
"""

import asyncio
from typing import AsyncGenerator
from src.pipeline.tts.base import BaseTTS, AudioChunkEvent
from src.utils.audio import generate_sine_wave


class MockTTS(BaseTTS):
    """Simulates low-latency TTS by synthesizing melodic speech-like harmonic chunks."""

    def __init__(self, sample_rate: int = 16000, simulated_ttfb_ms: float = 60.0):
        self.sample_rate = sample_rate
        self.simulated_ttfb_ms = simulated_ttfb_ms

    async def synthesize_stream(
        self,
        text: str,
        sample_rate: int = 16000
    ) -> AsyncGenerator[AudioChunkEvent, None]:
        if not text.strip():
            return

        # Simulate provider network latency before first byte
        if self.simulated_ttfb_ms > 0:
            await asyncio.sleep(self.simulated_ttfb_ms / 1000.0)

        # Estimate duration based on word count (~150 words per minute -> 400ms per word)
        words = text.split()
        word_count = max(1, len(words))
        # Total duration roughly 250ms per word
        total_duration_ms = min(3500, max(400, word_count * 220))
        chunk_duration_ms = 40  # 40ms chunks = 640 samples = 1280 bytes at 16kHz
        num_chunks = int(total_duration_ms / chunk_duration_ms)

        base_freqs = [220.0, 260.0, 330.0, 392.0]  # Pleasant chord frequencies

        for idx in range(num_chunks):
            freq = base_freqs[idx % len(base_freqs)]
            pcm = generate_sine_wave(freq_hz=freq, duration_ms=chunk_duration_ms, sample_rate=sample_rate)
            is_final = (idx == num_chunks - 1)

            yield AudioChunkEvent(
                pcm_bytes=pcm,
                sample_rate=sample_rate,
                chunk_index=idx,
                is_final=is_final,
                text_fragment=text,
                duration_ms=chunk_duration_ms
            )
            # Yield with real-time audio playback pacing
            await asyncio.sleep(chunk_duration_ms / 1000.0 * 0.4)
