"""Audio utilities for sample rate conversion, PCM encoding, μ-law transcoding,
RMS calculation, and WAV packaging.
"""

import io
import math
import struct
import numpy as np


# μ-law decoding table
_BIAS = 0x84
_CLIP = 32635

# Build 8-bit to 16-bit mu-law lookup table
_ULAW_TO_PCM = np.zeros(256, dtype=np.int16)
for i in range(256):
    u = ~i & 0xFF
    sign = u & 0x80
    exponent = (u >> 4) & 0x07
    mantissa = u & 0x0F
    sample = ((mantissa << 3) + _BIAS) << exponent
    sample -= _BIAS
    if sign != 0:
        sample = -sample
    _ULAW_TO_PCM[i] = np.clip(sample, -32768, 32767)


# Linear 16-bit to 8-bit mu-law encoding table
def _linear_to_ulaw(sample: int) -> int:
    sample = max(-32768, min(32767, sample))
    sign = 0x80 if sample < 0 else 0
    if sample < 0:
        sample = -sample
    if sample > _CLIP:
        sample = _CLIP
    sample += _BIAS
    exponent = 7
    for exp in range(7, -1, -1):
        if sample & (1 << (exp + 7)):
            exponent = exp
            break
    mantissa = (sample >> (exponent + 3)) & 0x0F
    return ~(sign | (exponent << 4) | mantissa) & 0xFF


_PCM_TO_ULAW_TABLE = bytearray(_linear_to_ulaw(s) for s in range(-32768, 32768))


def pcm16_to_float32(pcm_data: bytes) -> np.ndarray:
    """Convert raw 16-bit signed PCM bytes to normalized float32 array [-1.0, 1.0]."""
    if not pcm_data:
        return np.empty(0, dtype=np.float32)
    # Ensure even number of bytes
    truncated_len = len(pcm_data) - (len(pcm_data) % 2)
    int16_arr = np.frombuffer(pcm_data[:truncated_len], dtype=np.int16)
    return int16_arr.astype(np.float32) / 32768.0


def float32_to_pcm16(audio: np.ndarray) -> bytes:
    """Convert normalized float32 array [-1.0, 1.0] to raw 16-bit signed PCM bytes."""
    if audio.size == 0:
        return b""
    clipped = np.clip(audio, -1.0, 1.0)
    int16_arr = (clipped * 32767.0).astype(np.int16)
    return int16_arr.tobytes()


def calculate_rms(pcm_data: bytes) -> float:
    """Calculate Root Mean Square (RMS) energy normalized between 0.0 and 1.0."""
    if not pcm_data or len(pcm_data) < 2:
        return 0.0
    truncated_len = len(pcm_data) - (len(pcm_data) % 2)
    samples = np.frombuffer(pcm_data[:truncated_len], dtype=np.int16).astype(np.float32)
    if len(samples) == 0:
        return 0.0
    mean_sq = np.mean(samples ** 2)
    rms = np.sqrt(mean_sq) / 32768.0
    return float(rms)


def calculate_db(pcm_data: bytes) -> float:
    """Calculate decibel level from PCM bytes, with floor of -90 dB."""
    rms = calculate_rms(pcm_data)
    if rms <= 1e-5:
        return -90.0
    db = 20.0 * math.log10(rms)
    return max(-90.0, float(db))


def resample_audio(audio_data: bytes, orig_sr: int, target_sr: int) -> bytes:
    """Resample 16-bit PCM mono audio between sample rates (e.g. 8000Hz <-> 16000Hz)."""
    if orig_sr == target_sr or not audio_data:
        return audio_data

    samples = np.frombuffer(audio_data, dtype=np.int16)
    orig_length = len(samples)
    target_length = int(round(orig_length * float(target_sr) / orig_sr))

    if target_length == 0:
        return b""

    # Use linear interpolation for lowest latency
    orig_indices = np.linspace(0, orig_length - 1, num=orig_length)
    target_indices = np.linspace(0, orig_length - 1, num=target_length)
    resampled = np.interp(target_indices, orig_indices, samples).astype(np.int16)

    return resampled.tobytes()


def ulaw_to_pcm16(ulaw_bytes: bytes) -> bytes:
    """Convert G.711 μ-law bytes (e.g. 8kHz from Twilio) to 16-bit PCM bytes."""
    if not ulaw_bytes:
        return b""
    ulaw_arr = np.frombuffer(ulaw_bytes, dtype=np.uint8)
    pcm_arr = _ULAW_TO_PCM[ulaw_arr]
    return pcm_arr.tobytes()


def pcm16_to_ulaw(pcm_bytes: bytes) -> bytes:
    """Convert 16-bit signed PCM bytes to G.711 μ-law bytes for Twilio."""
    if not pcm_bytes:
        return b""
    truncated_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
    pcm_arr = np.frombuffer(pcm_bytes[:truncated_len], dtype=np.int16)
    # Map signed int16 [-32768..32767] to [0..65535] offset for table lookup
    indices = (pcm_arr.astype(np.int32) + 32768).clip(0, 65535)
    return bytes(_PCM_TO_ULAW_TABLE[idx] for idx in indices)


def create_wav_header(pcm_bytes: bytes, sample_rate: int = 16000, channels: int = 1) -> bytes:
    """Create a 44-byte standard RIFF WAV header for raw 16-bit PCM bytes."""
    data_size = len(pcm_bytes)
    total_size = data_size + 36
    bits_per_sample = 16
    byte_rate = sample_rate * channels * (bits_per_sample // 8)
    block_align = channels * (bits_per_sample // 8)

    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        total_size,
        b"WAVE",
        b"fmt ",
        16,              # Subchunk1Size (16 for PCM)
        1,               # AudioFormat (1 for PCM)
        channels,
        sample_rate,
        byte_rate,
        block_align,
        bits_per_sample,
        b"data",
        data_size,
    )
    return header + pcm_bytes


def generate_sine_wave(freq_hz: float = 440.0, duration_ms: int = 200, sample_rate: int = 16000) -> bytes:
    """Generate a clean synthetic PCM tone for testing audio pipelines."""
    num_samples = int(sample_rate * (duration_ms / 1000.0))
    t = np.linspace(0, duration_ms / 1000.0, num_samples, False)
    # Apply soft envelope to prevent clicks
    envelope = np.sin(np.pi * np.linspace(0, 1, num_samples))
    wave = 0.5 * envelope * np.sin(2 * np.pi * freq_hz * t)
    return float32_to_pcm16(wave)

# Audio PCM helpers v2
