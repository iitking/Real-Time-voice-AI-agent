"""CallSession: Per-connection state machine, async queues, latency profiler,
and concurrent background pipeline workers.
"""

import asyncio
import time
import uuid
from typing import Callable, Coroutine, Any, Literal
from src.agent.brain import AgentBrain
from src.config import settings
from src.metrics.collector import metrics_collector
from src.metrics.latency import TurnLatencyMetrics
from src.pipeline.interruption import InterruptionHandler
from src.pipeline.llm.client import get_llm_client
from src.pipeline.stt import get_stt_provider
from src.pipeline.stt.base import BaseSTT, TranscriptEvent
from src.pipeline.tts import get_tts_provider
from src.pipeline.tts.base import BaseTTS
from src.pipeline.turn_detector import TurnDetector, TurnEvent
from src.pipeline.vad import create_vad
from src.utils.audio import calculate_rms
from src.utils.logger import logger

SessionState = Literal["IDLE", "LISTENING", "THINKING", "SPEAKING"]


class CallSession:
    """Encapsulates the complete real-time lifecycle of a single voice conversation."""

    def __init__(
        self,
        session_id: str | None = None,
        send_control_event: Callable[[dict[str, Any]], Coroutine] | None = None,
        send_audio_chunk: Callable[[bytes], Coroutine] | None = None,
        stt_override: str | None = None,
        tts_override: str | None = None,
    ):
        self.session_id = session_id or str(uuid.uuid4())
        self.send_control_event = send_control_event
        self.send_audio_chunk = send_audio_chunk
        self.state: SessionState = "IDLE"
        self.created_at = time.time()
        self.turn_counter = 0
        self.interruption_count = 0

        # Core pipeline components
        self.vad = create_vad(threshold=settings.VAD_THRESHOLD, sample_rate=settings.AUDIO_SAMPLE_RATE)
        self.turn_detector = TurnDetector(
            base_silence_ms=settings.MIN_SILENCE_DURATION_MS,
            max_turn_duration_s=settings.MAX_TURN_DURATION_S,
            enable_semantic=settings.SEMANTIC_TURN_DETECTION
        )
        self.stt: BaseSTT = get_stt_provider(stt_override)
        self.tts: BaseTTS = get_tts_provider(tts_override)
        self.llm_client = get_llm_client()

        # Agent Brain
        self.brain = AgentBrain(
            session_id=self.session_id,
            llm_client=self.llm_client,
            on_sentence_ready=self._on_sentence_chunk_ready
        )

        # Asynchronous communication queues
        self.audio_in_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self.text_in_queue: asyncio.Queue[str] = asyncio.Queue()
        self.text_out_queue: asyncio.Queue[str] = asyncio.Queue()
        self.audio_out_queue: asyncio.Queue[bytes] = asyncio.Queue()

        # Active tasks & events
        self.tts_cancellation_event = asyncio.Event()
        self.current_llm_task: asyncio.Task | None = None
        self.worker_tasks: list[asyncio.Task] = []
        self._is_active = False

        # Turn latency tracker & transcript state
        self.current_turn_metrics: TurnLatencyMetrics | None = None
        self.interim_transcript: str = ""
        self.spoken_sentences_in_turn: list[str] = []

        # Record new session
        metrics_collector.record_session()

    def set_state(self, new_state: SessionState):
        """Update session state and emit state change event to client."""
        if self.state != new_state:
            prev_state = self.state
            self.state = new_state
            logger.debug(f"State transition: {prev_state} -> {new_state}", session_id=self.session_id)
            if self.send_control_event:
                asyncio.create_task(
                    self.send_control_event({
                        "type": "state_change",
                        "state": new_state,
                        "session_id": self.session_id
                    })
                )

    async def start(self):
        """Start all async workers for the session."""
        self._is_active = True
        await self.stt.connect()

        self.worker_tasks = [
            asyncio.create_task(self._audio_in_worker(), name=f"audio_in_{self.session_id[:6]}"),
            asyncio.create_task(self._stt_event_worker(), name=f"stt_event_{self.session_id[:6]}"),
            asyncio.create_task(self._llm_worker(), name=f"llm_{self.session_id[:6]}"),
            asyncio.create_task(self._tts_worker(), name=f"tts_{self.session_id[:6]}"),
            asyncio.create_task(self._audio_out_worker(), name=f"audio_out_{self.session_id[:6]}"),
        ]
        logger.info("CallSession started with 5 streaming pipeline workers.", session_id=self.session_id)

    async def push_audio_frame(self, pcm_frame: bytes):
        """Enqueue incoming mic or telephony audio chunk."""
        if self._is_active:
            await self.audio_in_queue.put(pcm_frame)

    async def _audio_in_worker(self):
        """Worker 1: Reads raw audio chunks, runs VAD & turn detector, and forwards to STT."""
        frame_ms = settings.AUDIO_CHUNK_MS
        while self._is_active:
            try:
                chunk = await self.audio_in_queue.get()
                if not chunk:
                    continue

                # Run VAD
                is_speech, prob = self.vad.process_frame(chunk)
                rms = calculate_rms(chunk)

                # Process turn boundaries
                turn_event = self.turn_detector.process_frame(
                    is_speech=is_speech,
                    frame_duration_ms=frame_ms,
                    interim_transcript=self.interim_transcript
                )

                if turn_event == TurnEvent.SPEECH_STARTED:
                    # User started speaking!
                    self.turn_counter += 1
                    self.current_turn_metrics = TurnLatencyMetrics(
                        turn_id=self.turn_counter,
                        user_speech_start_time=time.time()
                    )

                    # Check for Barge-in Interruption!
                    if self.state in ["SPEAKING", "THINKING"]:
                        await InterruptionHandler.handle_user_barge_in(self)

                    self.set_state("LISTENING")

                elif turn_event == TurnEvent.SPEECH_CONTINUING:
                    if self.state != "LISTENING":
                        self.set_state("LISTENING")

                elif turn_event in [TurnEvent.TURN_COMPLETED, TurnEvent.MAX_DURATION_REACHED]:
                    # User finished speaking turn
                    if self.current_turn_metrics:
                        self.current_turn_metrics.user_speech_end_time = time.time()
                    logger.debug("Turn completed by user. Switching to THINKING.", session_id=self.session_id)
                    self.set_state("THINKING")

                    # If STT already produced final text or we have interim text, trigger LLM
                    if self.interim_transcript.strip():
                        await self.text_in_queue.put(self.interim_transcript.strip())
                        self.interim_transcript = ""

                # Forward audio frame to streaming STT
                await self.stt.send_audio(chunk)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in audio_in_worker: {e}", session_id=self.session_id)

    async def _stt_event_worker(self):
        """Worker 2: Consumes transcription events from STT provider."""
        try:
            async for event in self.stt.receive_events():
                if not self._is_active:
                    break

                self.interim_transcript = event.text

                # Send transcript update to UI
                if self.send_control_event:
                    await self.send_control_event({
                        "type": "transcript",
                        "text": event.text,
                        "is_final": event.is_final,
                        "role": "user"
                    })

                if event.is_final or event.speech_final:
                    if self.current_turn_metrics:
                        self.current_turn_metrics.stt_final_time = time.time()
                    await self.text_in_queue.put(event.text)
                    self.interim_transcript = ""

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"Error in stt_event_worker: {e}", session_id=self.session_id)

    async def _llm_worker(self):
        """Worker 3: Consumes completed user utterance and streams sentences."""
        while self._is_active:
            try:
                user_text = await self.text_in_queue.get()
                if not user_text.strip():
                    continue

                self.spoken_sentences_in_turn.clear()
                self.tts_cancellation_event.clear()

                def on_first_token():
                    if self.current_turn_metrics:
                        self.current_turn_metrics.llm_first_token_time = time.time()

                self.current_llm_task = asyncio.create_task(
                    self.brain.process_user_turn(user_text, on_first_token_cb=on_first_token)
                )

                try:
                    await self.current_llm_task
                except asyncio.CancelledError:
                    logger.debug("LLM turn generation cancelled by barge-in.", session_id=self.session_id)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in llm_worker: {e}", session_id=self.session_id)

    async def _on_sentence_chunk_ready(self, sentence: str):
        """Callback from Brain/Chunker when a complete sentence is ready for TTS."""
        if not self.tts_cancellation_event.is_set() and sentence.strip():
            await self.text_out_queue.put(sentence.strip())

    async def _tts_worker(self):
        """Worker 4: Synthesizes sentences into PCM audio chunks."""
        while self._is_active:
            try:
                sentence = await self.text_out_queue.get()
                if self.tts_cancellation_event.is_set():
                    continue

                if self.send_control_event:
                    await self.send_control_event({
                        "type": "transcript",
                        "text": sentence,
                        "is_final": True,
                        "role": "assistant"
                    })

                self.spoken_sentences_in_turn.append(sentence)

                first_chunk = True
                async for chunk_event in self.tts.synthesize_stream(sentence, sample_rate=settings.AUDIO_SAMPLE_RATE):
                    if self.tts_cancellation_event.is_set():
                        break

                    if first_chunk:
                        first_chunk = False
                        if self.current_turn_metrics:
                            self.current_turn_metrics.tts_first_chunk_time = time.time()

                    await self.audio_out_queue.put(chunk_event.pcm_bytes)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in tts_worker: {e}", session_id=self.session_id)

    async def _audio_out_worker(self):
        """Worker 5: Pushes generated audio chunks over WebSocket to speaker."""
        while self._is_active:
            try:
                pcm_chunk = await self.audio_out_queue.get()
                if self.tts_cancellation_event.is_set():
                    continue

                # Transition to SPEAKING
                if self.state != "SPEAKING":
                    self.set_state("SPEAKING")
                    if self.current_turn_metrics:
                        self.current_turn_metrics.audio_stream_start_time = time.time()
                        self.current_turn_metrics.finalize_timings()
                        # Record and log turn latency
                        metrics_collector.record_turn(self.current_turn_metrics)
                        logger.log_latency(
                            session_id=self.session_id,
                            stage="TTFA",
                            duration_ms=self.current_turn_metrics.ttfa_ms,
                            target_ms=settings.TARGET_TTFA_MS
                        )
                        if self.send_control_event:
                            await self.send_control_event({
                                "type": "latency_report",
                                "metrics": self.current_turn_metrics.to_dict()
                            })

                if self.send_audio_chunk:
                    await self.send_audio_chunk(pcm_chunk)

                # Small sleep to match playback rate
                await asyncio.sleep(0.015)

                if self.audio_out_queue.empty() and self.text_out_queue.empty():
                    # Playback finished
                    self.set_state("IDLE")

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in audio_out_worker: {e}", session_id=self.session_id)

    async def close(self):
        """Tear down all workers and disconnect STT/TTS cleanly."""
        self._is_active = False
        self.tts_cancellation_event.set()

        for task in self.worker_tasks:
            task.cancel()

        if self.current_llm_task and not self.current_llm_task.done():
            self.current_llm_task.cancel()

        await self.stt.disconnect()
        logger.info("CallSession closed cleanly.", session_id=self.session_id)

# Session teardown handling
