"""Voice Activity Detection (VAD) engine.
Supports adaptive spectral-energy VAD with dynamic noise floor tracking,
and optional Silero VAD model integration.
"""

import math
import numpy as np
from src.utils.audio import pcm16_to_float32, calculate_rms
from src.utils.logger import logger


class AdaptiveEnergyVAD:
    """Fast, robust real-time VAD using spectral energy, zero-crossing rate,
    and adaptive noise floor estimation with dual-threshold hysteresis.
    """

    def __init__(
        self,
        threshold: float = 0.45,
        min_speech_duration_ms: int = 60,
        frame_duration_ms: int = 20,
        sample_rate: int = 16000,
    ):
        self.threshold = threshold
        self.sample_rate = sample_rate
        self.frame_duration_ms = frame_duration_ms
        self.min_speech_frames = max(1, min_speech_duration_ms // frame_duration_ms)

        # Dynamic noise floor estimation
        self.noise_floor = 0.015
        self.alpha_noise = 0.98   # smoothing factor for background noise
        self.consecutive_speech_frames = 0
        self.consecutive_silence_frames = 0
        self.is_speech_active = False

    def reset(self):
        """Reset internal speech frame counters."""
        self.consecutive_speech_frames = 0
        self.consecutive_silence_frames = 0
        self.is_speech_active = False

    def process_frame(self, pcm_chunk: bytes) -> tuple[bool, float]:
        """Analyze a PCM audio frame.
        
        Returns:
            (is_speech: bool, confidence: float between 0.0 and 1.0)
        """
        if not pcm_chunk or len(pcm_chunk) < 64:
            return False, 0.0

        floats = pcm16_to_float32(pcm_chunk)
        if len(floats) == 0:
            return False, 0.0

        # 1. Compute RMS energy
        rms = float(np.sqrt(np.mean(floats ** 2)))

        # 2. Compute Zero Crossing Rate (ZCR)
        # Speech typically has lower ZCR than high-frequency noise, but fricatives have higher ZCR
        signs = np.sign(floats)
        zcr = float(np.mean(np.abs(signs[1:] - signs[:-1])) / 2.0) if len(signs) > 1 else 0.0

        # 3. Dynamic noise floor tracking
        if not self.is_speech_active and rms < (self.noise_floor * 2.5):
            self.noise_floor = (self.alpha_noise * self.noise_floor) + ((1.0 - self.alpha_noise) * rms)
            self.noise_floor = max(0.005, min(0.08, self.noise_floor))

        # 4. Energy ratio relative to adaptive noise floor
        energy_ratio = rms / max(1e-4, self.noise_floor)

        # Sigmoid-based confidence score
        # When energy_ratio is > 2.5 and rms > threshold * 0.05, confidence rises
        raw_score = 1.0 / (1.0 + math.exp(-1.8 * (energy_ratio - 2.8)))

        # Penalize if it's pure high-frequency click or line noise (very high ZCR with very low energy)
        if zcr > 0.45 and rms < 0.02:
            raw_score *= 0.3

        confidence = float(np.clip(raw_score, 0.0, 1.0))
        frame_is_speech = confidence >= self.threshold

        # Hysteresis smoothing
        if frame_is_speech:
            self.consecutive_speech_frames += 1
            self.consecutive_silence_frames = 0
            if self.consecutive_speech_frames >= self.min_speech_frames:
                self.is_speech_active = True
        else:
            self.consecutive_silence_frames += 1
            self.consecutive_speech_frames = 0
            if self.consecutive_silence_frames >= 3:
                self.is_speech_active = False

        return self.is_speech_active, confidence


class SileroVAD:
    """Wrapper that attempts to load Silero VAD (ONNX/Torch),
    falling back seamlessly to AdaptiveEnergyVAD.
    """

    def __init__(self, threshold: float = 0.45, sample_rate: int = 16000):
        self.threshold = threshold
        self.sample_rate = sample_rate
        self.fallback_vad = AdaptiveEnergyVAD(threshold=threshold, sample_rate=sample_rate)
        self.model = None
        self._init_model()

    def _init_model(self):
        try:
            import torch
            model, utils = torch.hub.load(
                repo_or_dir="snakers4/silero-vad",
                model="silero_vad",
                force_reload=False,
                trust_repo=True,
                verbose=False
            )
            self.model = model
            logger.info("Silero VAD model loaded successfully.")
        except Exception:
            # Fallback to internal adaptive energy VAD
            self.model = None

    def reset(self):
        if self.model and hasattr(self.model, "reset_states"):
            self.model.reset_states()
        self.fallback_vad.reset()

    def process_frame(self, pcm_chunk: bytes) -> tuple[bool, float]:
        if self.model is not None:
            try:
                import torch
                floats = pcm16_to_float32(pcm_chunk)
                tensor = torch.from_numpy(floats).float()
                if len(tensor) < 512:
                    tensor = torch.nn.functional.pad(tensor, (0, 512 - len(tensor)))
                speech_prob = self.model(tensor[:512], self.sample_rate).item()
                is_speech = speech_prob >= self.threshold
                return is_speech, speech_prob
            except Exception:
                pass
        return self.fallback_vad.process_frame(pcm_chunk)


def create_vad(threshold: float = 0.45, sample_rate: int = 16000):
    """Factory creating VAD instance."""
    return SileroVAD(threshold=threshold, sample_rate=sample_rate)

# Energy-threshold VAD init

# Adaptive calibration loop
