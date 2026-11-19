"""Integration tests for Barge-In Interruption and History Truncation."""

import pytest
import asyncio
from src.server.session import CallSession
from src.pipeline.interruption import InterruptionHandler


@pytest.mark.asyncio
async def test_barge_in_interruption():
    session = CallSession()
    await session.start()

    # Simulate session in SPEAKING state
    session.set_state("SPEAKING")
    session.spoken_sentences_in_turn = ["Hello! Welcome to Apex Clinic."]
    session.brain.memory.add_assistant_message("Hello! Welcome to Apex Clinic. How can I help you today with your doctor appointment?")

    # Fill audio out queue
    await session.audio_out_queue.put(b"\x00" * 640)
    await session.audio_out_queue.put(b"\x00" * 640)
    assert not session.audio_out_queue.empty()

    # Trigger barge-in
    interrupted = await InterruptionHandler.handle_user_barge_in(session)
    assert interrupted is True
    assert session.state == "LISTENING"
    assert session.audio_out_queue.empty()
    assert session.interruption_count == 1

    # Verify conversation history was truncated to what user heard
    last_msg = session.brain.memory.history[-1]
    assert last_msg["role"] == "assistant"
    assert last_msg["content"] == "Hello! Welcome to Apex Clinic."

    await session.close()

# Barge-in false-positive tests
