"""Interruption (Barge-in) Controller.
Cancels LLM generation, stops TTS audio emission, flushes queues, and synchronizes memory.
"""

import asyncio
from typing import TYPE_CHECKING
from src.guardrails.backchannel import BackchannelFilter
from src.utils.logger import logger

if TYPE_CHECKING:
    from src.server.session import CallSession


class InterruptionHandler:
    """Coordinates graceful and instantaneous barge-in interruption."""

    @staticmethod
    async def handle_user_barge_in(session: "CallSession", user_transcript: str = "", speech_duration_ms: float = 0.0) -> bool:
        """Execute barge-in if the agent is speaking or thinking."""
        # 1. Check if backchannel filter should ignore this
        if user_transcript and BackchannelFilter.is_backchannel(user_transcript, speech_duration_ms):
            logger.info(f"Ignored backchannel utterance: '{user_transcript}'", session_id=session.session_id)
            return False

        if session.state not in ["SPEAKING", "THINKING"]:
            return False

        logger.info(f"🚨 Barge-in detected! Interrupting agent during state: {session.state}", session_id=session.session_id)
        session.interruption_count += 1

        # 2. Stop ongoing TTS synthesis
        session.tts_cancellation_event.set()

        # 3. Cancel active LLM generation task
        if session.current_llm_task and not session.current_llm_task.done():
            session.current_llm_task.cancel()
            session.current_llm_task = None

        # 4. Flush outbound audio queue
        flushed_chunks = 0
        while not session.audio_out_queue.empty():
            try:
                session.audio_out_queue.get_nowait()
                session.audio_out_queue.task_done()
                flushed_chunks += 1
            except (asyncio.QueueEmpty, ValueError):
                break

        # 5. Flush text sentence queue
        while not session.text_out_queue.empty():
            try:
                session.text_out_queue.get_nowait()
                session.text_out_queue.task_done()
            except (asyncio.QueueEmpty, ValueError):
                break

        # 6. Truncate conversation history to only what the user actually heard
        actually_spoken = " ".join(session.spoken_sentences_in_turn)
        session.brain.memory.truncate_last_assistant_message(actually_spoken)
        logger.info(
            f"Barge-in handled: flushed {flushed_chunks} audio chunks. Truncated history to: '{actually_spoken}'",
            session_id=session.session_id
        )

        # 7. Notify client to stop speaker playback immediately
        if session.send_control_event:
            await session.send_control_event({
                "type": "interruption",
                "state": "LISTENING",
                "flushed_chunks": flushed_chunks,
                "spoken_so_far": actually_spoken
            })

        # 8. Transition state to LISTENING
        session.set_state("LISTENING")
        return True

# Interruption controller v2
