"""Speech-to-Speech (S2S) Realtime Adapter.
Interfaces with direct Realtime APIs (e.g. OpenAI Realtime API / Gemini Live API)
allowing side-by-side comparison against the Cascaded pipeline.
"""

import asyncio
import base64
import json
from typing import AsyncGenerator, Callable, Coroutine
import websockets
from src.config import settings
from src.utils.audio import generate_sine_wave
from src.utils.logger import logger


class SpeechToSpeechAdapter:
    """Direct Speech-to-Speech adapter."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "gpt-4o-realtime-preview-2024-10-01",
        voice: str = "alloy"
    ):
        self.api_key = api_key or settings.OPENAI_API_KEY
        self.model = model
        self.voice = voice
        self.ws: websockets.WebSocketClientProtocol | None = None
        self._closed = False
        self._out_audio_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._listen_task: asyncio.Task | None = None
        self.on_speech_started_cb: Callable[[], Coroutine] | None = None

    async def connect(self):
        """Connect to Realtime S2S WebSocket."""
        self._closed = False
        if not self.api_key:
            logger.info("Realtime API key missing. S2S adapter will operate in simulation mode.")
            return

        url = f"wss://api.openai.com/v1/realtime?model={self.model}"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "OpenAI-Beta": "realtime=v1"
        }

        try:
            self.ws = await websockets.connect(url, additional_headers=headers)
            self._listen_task = asyncio.create_task(self._listen_loop())
            # Configure session
            await self._send_session_update()
            logger.info("Connected to Realtime Speech-to-Speech API.", model=self.model)
        except Exception as e:
            logger.error(f"Failed to connect to S2S API: {e}")
            self.ws = None

    async def _send_session_update(self):
        """Configure session instructions, audio formats, and voice."""
        if not self.ws:
            return
        update_event = {
            "type": "session.update",
            "session": {
                "modalities": ["audio", "text"],
                "instructions": "You are a concise, friendly medical receptionist. Speak only 1-2 short sentences. No lists.",
                "voice": self.voice,
                "input_audio_format": "pcm16",
                "output_audio_format": "pcm16",
                "turn_detection": {
                    "type": "server_vad",
                    "threshold": 0.5,
                    "silence_duration_ms": 350
                }
            }
        }
        await self.ws.send(json.dumps(update_event))

    async def send_audio_chunk(self, pcm_chunk: bytes):
        """Stream client audio chunk into the realtime input buffer."""
        if self._closed or not pcm_chunk:
            return

        if self.ws:
            b64_audio = base64.b64encode(pcm_chunk).decode("utf-8")
            event = {
                "type": "input_audio_buffer.append",
                "audio": b64_audio
            }
            await self.ws.send(json.dumps(event))
        else:
            # Simulated S2S loop
            pass

    async def _listen_loop(self):
        if not self.ws:
            return
        try:
            async for message in self.ws:
                if self._closed:
                    break
                data = json.loads(message)
                event_type = data.get("type")

                # Audio delta from model
                if event_type == "response.audio.delta":
                    delta_b64 = data.get("delta")
                    if delta_b64:
                        pcm_bytes = base64.b64decode(delta_b64)
                        await self._out_audio_queue.put(pcm_bytes)

                # Server-side VAD interruption detection
                elif event_type == "input_audio_buffer.speech_started":
                    if self.on_speech_started_cb:
                        await self.on_speech_started_cb()

        except asyncio.CancelledError:
            pass
        except Exception as e:
            if not self._closed:
                logger.error(f"S2S listen loop exception: {e}")

    async def receive_audio_stream(self) -> AsyncGenerator[bytes, None]:
        """Yield generated PCM16 audio chunks."""
        while not self._closed:
            try:
                chunk = await asyncio.wait_for(self._out_audio_queue.get(), timeout=0.1)
                yield chunk
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break

    async def disconnect(self):
        self._closed = True
        if self._listen_task:
            self._listen_task.cancel()
        if self.ws:
            try:
                await self.ws.close()
            except Exception:
                pass
            self.ws = None

# S2S session management
