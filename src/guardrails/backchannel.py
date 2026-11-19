"""Backchannel detector to prevent short affirmations ("mm-hmm", "haan", "ok")
from triggering false barge-in interruptions.
"""

import re


class BackchannelFilter:
    """Filters short non-interruptive acknowledgements."""

    BACKCHANNEL_PHRASES = {
        # English
        "uh-huh", "uh huh", "mhm", "mm-hmm", "mm hmm", "yeah", "yes", "ok",
        "okay", "right", "sure", "got it", "i see",
        # Hindi / Hinglish
        "haan", "han", "hmm", "theek hai", "sahi hai", "achha", "acha", "accha", "ji"
    }

    @classmethod
    def is_backchannel(cls, transcript: str, duration_ms: float) -> bool:
        """Evaluate if the utterance is just a backchannel acknowledgement."""
        if not transcript:
            return False

        # If speech was longer than 600ms, it is likely a full sentence, not just a backchannel
        if duration_ms > 600:
            return False

        cleaned = transcript.strip().lower()
        cleaned = re.sub(r"[^\w\s-]", "", cleaned)

        if cleaned in cls.BACKCHANNEL_PHRASES:
            return True

        words = cleaned.split()
        if len(words) <= 2 and all(w in cls.BACKCHANNEL_PHRASES for w in words):
            return True

        return False

# Backchannel filler list
