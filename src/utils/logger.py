"""Structured logger for real-time voice pipeline with turn tracing and latency metrics.
"""

import logging
import sys
import time
from typing import Any


class VoiceLogger:
    """Enhanced logger providing structured, latency-aware logs."""

    def __init__(self, name: str = "voice-agent"):
        self.logger = logging.getLogger(name)
        if not self.logger.handlers:
            handler = logging.StreamHandler(sys.stdout)
            formatter = logging.Formatter(
                fmt="%(asctime)s | %(levelname)-7s | [%(name)s] %(message)s",
                datefmt="%H:%M:%S"
            )
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)
            self.logger.setLevel(logging.INFO)

    def set_level(self, level: str):
        self.logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    def info(self, msg: str, **kwargs):
        self._log(logging.INFO, msg, **kwargs)

    def debug(self, msg: str, **kwargs):
        self._log(logging.DEBUG, msg, **kwargs)

    def warning(self, msg: str, **kwargs):
        self._log(logging.WARNING, msg, **kwargs)

    def error(self, msg: str, **kwargs):
        self._log(logging.ERROR, msg, **kwargs)

    def _log(self, level: int, msg: str, session_id: str | None = None, **kwargs):
        prefix = f"[{session_id[:8]}] " if session_id else ""
        extra_str = f" | {kwargs}" if kwargs else ""
        self.logger.log(level, f"{prefix}{msg}{extra_str}")

    def log_latency(self, session_id: str, stage: str, duration_ms: float, target_ms: float | None = None):
        status = "🟢"
        if target_ms and duration_ms > target_ms:
            status = "🔴 (Exceeded target)"
        elif target_ms and duration_ms > (target_ms * 0.75):
            status = "🟡 (Close to budget)"
        self.info(
            f"⏱️ LATENCY [{stage.upper()}]: {duration_ms:.1f}ms {status}",
            session_id=session_id
        )


logger = VoiceLogger()

# Logger v2
