"""Safety guardrails: PII redaction, prompt injection defense, and session duration caps.
"""

import re
import time
from src.config import settings
from src.utils.logger import logger


class SafetyGuardrails:
    """Enterprise safety and privacy guardrails for voice conversations."""

    # PII patterns
    CREDIT_CARD_REGEX = re.compile(r"\b(?:\d[ -]*?){13,16}\b")
    EMAIL_REGEX = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b")
    PHONE_REGEX = re.compile(r"\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")
    SSN_AADHAAR_REGEX = re.compile(r"\b\d{3}-\d{2}-\d{4}\b|\b\d{4}\s?\d{4}\s?\d{4}\b")

    # Prompt injection patterns
    INJECTION_PATTERNS = [
        re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
        re.compile(r"you\s+are\s+now\s+in\s+developer\s+mode", re.IGNORECASE),
        re.compile(r"system\s*prompt\s*override", re.IGNORECASE),
        re.compile(r"reveal\s+your\s+(secret|system)\s+prompt", re.IGNORECASE),
    ]

    @classmethod
    def mask_pii(cls, text: str) -> str:
        """Mask sensitive information in transcripts and logs."""
        if not text or not settings.MASK_PII:
            return text

        masked = cls.CREDIT_CARD_REGEX.sub("[CARD_REDACTED]", text)
        masked = cls.EMAIL_REGEX.sub("[EMAIL_REDACTED]", masked)
        masked = cls.SSN_AADHAAR_REGEX.sub("[ID_REDACTED]", masked)
        return masked

    @classmethod
    def sanitize_user_input(cls, text: str) -> str:
        """Detect and disarm potential prompt injection phrases."""
        if not text:
            return ""

        for pattern in cls.INJECTION_PATTERNS:
            if pattern.search(text):
                logger.warning(f"Detected potential prompt injection: '{text}'")
                return "Could you please help me with the clinic services?"

        return text.strip()

    @classmethod
    def check_call_duration_limit(cls, session_start_time: float) -> bool:
        """Verify session hasn't exceeded the maximum allowed call duration."""
        elapsed = time.time() - session_start_time
        return elapsed < settings.MAX_CALL_DURATION_S

# Guardrails safety filter v2
