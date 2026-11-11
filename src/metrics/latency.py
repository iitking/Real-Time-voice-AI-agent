"""Stage-wise latency profiler measuring Time-To-First-Audio (TTFA) and per-component timings.
"""

import time
from dataclasses import dataclass, field
from src.config import settings
from src.utils.logger import logger


@dataclass
class TurnLatencyMetrics:
    """Detailed timing records for a single conversational turn."""
    turn_id: int
    user_speech_start_time: float = 0.0
    user_speech_end_time: float = 0.0
    stt_final_time: float = 0.0
    llm_first_token_time: float = 0.0
    tts_first_chunk_time: float = 0.0
    audio_stream_start_time: float = 0.0

    # Computed durations in milliseconds
    vad_eou_latency_ms: float = 0.0
    stt_latency_ms: float = 0.0
    llm_ttft_ms: float = 0.0
    tts_ttfb_ms: float = 0.0
    ttfa_ms: float = 0.0  # Time To First Audio (from user silence to agent first audio chunk)

    def finalize_timings(self):
        """Compute latency metrics once audio streaming begins."""
        if self.user_speech_end_time > 0 and self.audio_stream_start_time > 0:
            self.ttfa_ms = max(0.0, (self.audio_stream_start_time - self.user_speech_end_time) * 1000.0)

        if self.user_speech_end_time > 0 and self.stt_final_time > 0:
            self.stt_latency_ms = max(0.0, (self.stt_final_time - self.user_speech_end_time) * 1000.0)

        if self.stt_final_time > 0 and self.llm_first_token_time > 0:
            self.llm_ttft_ms = max(0.0, (self.llm_first_token_time - self.stt_final_time) * 1000.0)

        if self.llm_first_token_time > 0 and self.tts_first_chunk_time > 0:
            self.tts_ttfb_ms = max(0.0, (self.tts_first_chunk_time - self.llm_first_token_time) * 1000.0)

    def to_dict(self) -> dict:
        return {
            "turn_id": self.turn_id,
            "ttfa_ms": round(self.ttfa_ms, 1),
            "stt_latency_ms": round(self.stt_latency_ms, 1),
            "llm_ttft_ms": round(self.llm_ttft_ms, 1),
            "tts_ttfb_ms": round(self.tts_ttfb_ms, 1),
            "target_ms": settings.TARGET_TTFA_MS,
            "budget_met": self.ttfa_ms <= settings.TARGET_TTFA_MS if self.ttfa_ms > 0 else True
        }

# Metrics latency v2
