"""Unit tests for audio processing utilities."""

import numpy as np
import pytest
from src.utils.audio import (
    pcm16_to_float32,
    float32_to_pcm16,
    calculate_rms,
    calculate_db,
    resample_audio,
    ulaw_to_pcm16,
    pcm16_to_ulaw,
    create_wav_header,
    generate_sine_wave,
)


def test_float32_pcm16_roundtrip():
    original = np.array([-1.0, -0.5, 0.0, 0.5, 1.0], dtype=np.float32)
    pcm_bytes = float32_to_pcm16(original)
    assert len(pcm_bytes) == len(original) * 2

    recovered = pcm16_to_float32(pcm_bytes)
    np.testing.assert_allclose(original, recovered, atol=1e-3)


def test_rms_and_db_calculation():
    silence = b"\x00" * 640
    assert calculate_rms(silence) == 0.0
    assert calculate_db(silence) == -90.0

    tone = generate_sine_wave(freq_hz=440.0, duration_ms=100, sample_rate=16000)
    rms = calculate_rms(tone)
    assert 0.15 < rms < 0.40
    db = calculate_db(tone)
    assert -20.0 < db < -5.0


def test_ulaw_transcoding():
    tone = generate_sine_wave(freq_hz=300.0, duration_ms=50, sample_rate=8000)
    ulaw_data = pcm16_to_ulaw(tone)
    assert len(ulaw_data) == len(tone) // 2

    recovered_pcm = ulaw_to_pcm16(ulaw_data)
    assert len(recovered_pcm) == len(tone)

    floats_orig = pcm16_to_float32(tone)
    floats_rec = pcm16_to_float32(recovered_pcm)
    # G.711 is lossy 8-bit companding, correlation should be > 0.98
    correlation = np.corrcoef(floats_orig, floats_rec)[0, 1]
    assert correlation > 0.98


def test_resampling_8k_to_16k():
    audio_8k = generate_sine_wave(freq_hz=400.0, duration_ms=100, sample_rate=8000)
    audio_16k = resample_audio(audio_8k, orig_sr=8000, target_sr=16000)
    # 16kHz audio should have double the byte length of 8kHz
    assert len(audio_16k) == len(audio_8k) * 2


def test_wav_header_creation():
    pcm_data = b"\x00" * 3200
    wav = create_wav_header(pcm_data, sample_rate=16000, channels=1)
    assert len(wav) == len(pcm_data) + 44
    assert wav[:4] == b"RIFF"
    assert wav[8:12] == b"WAVE"
    assert wav[12:16] == b"fmt "
    assert wav[36:40] == b"data"

# Audio test coverage v2
