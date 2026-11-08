"""Abstract base class and event definitions for Streaming Speech-to-Text (STT).
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import AsyncGenerator


@dataclass
class TranscriptEvent:
    text: str
    is_final: bool
    confidence: float = 1.0
    start_time_ms: float = 0.0
    duration_ms: float = 0.0
    speech_final: bool = False  # Set when Deepgram or local VAD determines utterance endpoint
    raw: dict = field(default_factory=dict)


class BaseSTT(ABC):
    """Abstract interface for low-latency streaming STT providers."""

    @abstractmethod
    async def connect(self):
        """Establish streaming session."""
        pass

    @abstractmethod
    async def send_audio(self, pcm_chunk: bytes):
        """Send raw PCM16 audio bytes to the STT provider."""
        pass

    @abstractmethod
    async def receive_events(self) -> AsyncGenerator[TranscriptEvent, None]:
        """Yield transcript events (interim and final) as they arrive."""
        pass

    @abstractmethod
    async def disconnect(self):
        """Close STT session and release resources."""
        pass

# STT base v2
