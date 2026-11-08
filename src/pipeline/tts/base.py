"""Abstract base class and chunk events for streaming Text-to-Speech (TTS).
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import AsyncGenerator


@dataclass
class AudioChunkEvent:
    pcm_bytes: bytes
    sample_rate: int = 16000
    chunk_index: int = 0
    is_final: bool = False
    text_fragment: str = ""
    duration_ms: float = 0.0


class BaseTTS(ABC):
    """Abstract interface for low-latency streaming TTS providers."""

    @abstractmethod
    async def synthesize_stream(
        self,
        text: str,
        sample_rate: int = 16000
    ) -> AsyncGenerator[AudioChunkEvent, None]:
        """Stream synthesized PCM16 audio chunks for the given text fragment."""
        pass

# TTS base v2
