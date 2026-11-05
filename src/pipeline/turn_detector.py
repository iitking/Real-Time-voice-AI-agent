"""Semantic Turn Detector & End-of-Utterance (EOU) classifier.
Combines silence duration with semantic language cues to prevent cutting off the user mid-sentence.
"""

from enum import Enum
import time
import re
from src.utils.logger import logger


class TurnEvent(str, Enum):
    IDLE = "IDLE"
    SPEECH_STARTED = "SPEECH_STARTED"
    SPEECH_CONTINUING = "SPEECH_CONTINUING"
    TURN_COMPLETED = "TURN_COMPLETED"
    MAX_DURATION_REACHED = "MAX_DURATION_REACHED"


class TurnDetector:
    """Detects conversational turn boundaries using acoustic silence and semantic hints."""

    # Words that strongly indicate the user hasn't finished their thought
    CONTINUATION_WORDS = {
        # English
        "and", "or", "but", "so", "because", "if", "when", "with", "that", "to",
        "for", "at", "by", "from", "as", "um", "umm", "uh", "uhh", "like", "well",
        # Hindi / Hinglish
        "aur", "ya", "lekin", "par", "kyunki", "toh", "to", "ki", "matlab",
        "jaise", "phir", "fir", "bhi", "agar"
    }

    # Punctuation or phrases indicating a completed question or statement
    TERMINAL_PUNCTUATION = {".", "?", "!", "।"}

    def __init__(
        self,
        base_silence_ms: int = 400,
        min_speech_duration_ms: int = 120,
        max_turn_duration_s: float = 20.0,
        enable_semantic: bool = True,
    ):
        self.base_silence_ms = base_silence_ms
        self.min_speech_duration_ms = min_speech_duration_ms
        self.max_turn_duration_s = max_turn_duration_s
        self.enable_semantic = enable_semantic

        self.is_speech_active = False
        self.speech_start_time: float | None = None
        self.last_speech_time: float | None = None
        self.accumulated_silence_ms: float = 0.0
        self.total_speech_duration_ms: float = 0.0

    def reset(self):
        """Reset turn detector state for a new turn."""
        self.is_speech_active = False
        self.speech_start_time = None
        self.last_speech_time = None
        self.accumulated_silence_ms = 0.0
        self.total_speech_duration_ms = 0.0

    def calculate_required_silence(self, transcript: str) -> int:
        """Dynamically compute silence threshold using semantic grammar inspection."""
        if not self.enable_semantic or not transcript:
            return self.base_silence_ms

        cleaned = transcript.strip().lower()
        if not cleaned:
            return self.base_silence_ms

        # Check for definitive terminal punctuation
        if any(cleaned.endswith(p) for p in self.TERMINAL_PUNCTUATION):
            # Safe to cut early (<300ms) for ultra-low latency response
            return max(250, self.base_silence_ms - 100)

        # Tokenize last words
        words = re.findall(r"[\w']+", cleaned)
        if not words:
            return self.base_silence_ms

        last_word = words[-1]

        # If user ends on a conjunction or filler, give them extra breathing room (+300ms)
        if last_word in self.CONTINUATION_WORDS:
            return self.base_silence_ms + 300

        # If transcript is very short (< 3 words), give slight safety cushion
        if len(words) <= 2:
            return self.base_silence_ms + 100

        return self.base_silence_ms

    def process_frame(
        self,
        is_speech: bool,
        frame_duration_ms: int = 20,
        interim_transcript: str = ""
    ) -> TurnEvent:
        """Process an audio frame and evaluate turn state."""
        now = time.time()

        if is_speech:
            self.accumulated_silence_ms = 0.0
            self.total_speech_duration_ms += frame_duration_ms
            self.last_speech_time = now

            if not self.is_speech_active:
                if self.total_speech_duration_ms >= self.min_speech_duration_ms:
                    self.is_speech_active = True
                    self.speech_start_time = now
                    return TurnEvent.SPEECH_STARTED
                return TurnEvent.IDLE
            else:
                # Check max speech duration
                if self.speech_start_time and (now - self.speech_start_time) >= self.max_turn_duration_s:
                    self.reset()
                    return TurnEvent.MAX_DURATION_REACHED
                return TurnEvent.SPEECH_CONTINUING

        else:
            # Silence frame
            if self.is_speech_active:
                self.accumulated_silence_ms += frame_duration_ms
                required_silence = self.calculate_required_silence(interim_transcript)

                if self.accumulated_silence_ms >= required_silence:
                    # User finished speaking turn!
                    self.is_speech_active = False
                    return TurnEvent.TURN_COMPLETED
                return TurnEvent.SPEECH_CONTINUING
            else:
                self.total_speech_duration_ms = max(0.0, self.total_speech_duration_ms - frame_duration_ms)
                return TurnEvent.IDLE

# Semantic turn detector v2
