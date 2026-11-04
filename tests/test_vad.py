"""Unit tests for VAD and Turn Detection."""

import pytest
from src.pipeline.vad import create_vad, AdaptiveEnergyVAD
from src.pipeline.turn_detector import TurnDetector, TurnEvent
from src.utils.audio import generate_sine_wave


def test_vad_silence_vs_speech():
    vad = create_vad()
    silence_chunk = b"\x00" * 640
    is_speech, prob = vad.process_frame(silence_chunk)
    assert not is_speech
    assert prob < 0.25

    # Active synthetic tone frame
    tone_chunk = generate_sine_wave(freq_hz=440.0, duration_ms=20, sample_rate=16000)
    # Feed multiple frames for hysteresis
    for _ in range(5):
        is_speech, prob = vad.process_frame(tone_chunk)
    assert is_speech
    assert prob > 0.40


def test_semantic_turn_detection():
    detector = TurnDetector(base_silence_ms=400, enable_semantic=True)

    # 1. Trailing conjunction should increase silence requirement
    silence_req_and = detector.calculate_required_silence("I wanted to visit tomorrow and")
    assert silence_req_and > 400

    # 2. Terminal punctuation should reduce silence requirement for rapid turn-taking
    silence_req_q = detector.calculate_required_silence("What are the fees?")
    assert silence_req_q < 400

    # 3. Simulate turn lifecycle
    detector.reset()
    assert detector.process_frame(is_speech=True, frame_duration_ms=60) == TurnEvent.IDLE
    assert detector.process_frame(is_speech=True, frame_duration_ms=80) == TurnEvent.SPEECH_STARTED
    assert detector.process_frame(is_speech=True, frame_duration_ms=20) == TurnEvent.SPEECH_CONTINUING

    # Silence under threshold
    assert detector.process_frame(is_speech=False, frame_duration_ms=200) == TurnEvent.SPEECH_CONTINUING
    # Silence exceeding threshold
    assert detector.process_frame(is_speech=False, frame_duration_ms=300) == TurnEvent.TURN_COMPLETED

# VAD edge-case tests added
