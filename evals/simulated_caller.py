"""Simulated Caller: Automated AI caller agent for end-to-end voice scenario testing.
"""

import asyncio
import time
from typing import Any
from src.server.session import CallSession
from src.utils.logger import logger


class SimulatedCaller:
    """Automated caller evaluating conversational turn latency and task success."""

    def __init__(self, session: CallSession):
        self.session = session
        self.agent_responses: list[str] = []
        self.received_audio_chunks = 0
        self.interruption_events = 0
        self.latency_reports: list[dict] = []

    async def run_scenario(self, scenario_data: dict[str, Any]) -> dict[str, Any]:
        """Execute a scripted multi-turn conversation and evaluate results."""
        scenario_name = scenario_data.get("scenario_name", "test")
        turns = scenario_data.get("turns", [])
        logger.info(f"🎭 Starting Simulated Caller test: {scenario_name} ({len(turns)} turns)")

        turn_results = []
        all_passed = True

        for idx, turn in enumerate(turns):
            caller_text = turn.get("caller_utterance", "")
            expected_keywords = turn.get("expected_keywords", [])
            interrupt_after_ms = turn.get("interrupt_after_ms")
            interruption_text = turn.get("interruption_utterance")

            logger.info(f"Caller speaks [Turn {idx + 1}]: '{caller_text}'")
            t_start = time.time()

            # Inject speech
            await self.session.text_in_queue.put(caller_text)
            self.session.set_state("THINKING")

            # Check for simulated barge-in interruption during playback
            if interrupt_after_ms and interruption_text:
                await asyncio.sleep(interrupt_after_ms / 1000.0)
                from src.pipeline.interruption import InterruptionHandler
                logger.info(f"Caller initiates barge-in [Turn {idx + 1}]: '{interruption_text}'")
                interrupted = await InterruptionHandler.handle_user_barge_in(self.session)
                if interrupted:
                    self.interruption_events += 1
                # Follow up with interruption text
                await self.session.text_in_queue.put(interruption_text)
                self.session.set_state("THINKING")

            # Wait for assistant response with timeout
            await asyncio.sleep(0.5)
            t_elapsed = (time.time() - t_start) * 1000.0

            # Inspect assistant history
            latest_assistant_msg = ""
            for m in reversed(self.session.brain.memory.history):
                if m.get("role") == "assistant" and m.get("content"):
                    latest_assistant_msg = m.get("content", "")
                    break

            # Evaluate keyword checks
            passed_keywords = True
            missing_keywords = []
            if expected_keywords:
                for kw in expected_keywords:
                    if kw.lower() not in latest_assistant_msg.lower():
                        passed_keywords = False
                        missing_keywords.append(kw)

            if not passed_keywords and expected_keywords:
                all_passed = False

            turn_results.append({
                "turn": idx + 1,
                "caller_text": caller_text,
                "assistant_reply": latest_assistant_msg,
                "elapsed_ms": round(t_elapsed, 1),
                "passed_keywords": passed_keywords,
                "missing_keywords": missing_keywords
            })

        return {
            "scenario": scenario_name,
            "success": all_passed,
            "turn_results": turn_results,
            "interruption_count": self.interruption_events
        }

# Simulated caller retry logic
