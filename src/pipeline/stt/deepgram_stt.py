"""Deepgram Live Streaming STT via WebSocket.
Provides ultra-low latency (<150ms) live transcription with interim and final events.
"""

import asyncio
import json
import urllib.parse
from typing import AsyncGenerator
import websockets
from src.config import settings
from src.pipeline.stt.base import BaseSTT, TranscriptEvent
from src.utils.logger import logger


class DeepgramSTT(BaseSTT):
    """Streaming STT client using Deepgram's Nova-2 real-time WebSocket protocol."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "nova-2",
        language: str = "en-US",
        sample_rate: int = 16000,
        endpointing_ms: int = 300,
    ):
        self.api_key = api_key or settings.DEEPGRAM_API_KEY
        self.model = model
        self.language = language
        self.sample_rate = sample_rate
        self.endpointing_ms = endpointing_ms
        self.ws: websockets.WebSocketClientProtocol | None = None
        self._closed = False
        self._out_queue: asyncio.Queue[TranscriptEvent] = asyncio.Queue()
        self._listen_task: asyncio.Task | None = None

    async def connect(self):
        if not self.api_key:
            logger.warning("Deepgram API key not configured. Deepgram STT will not stream live.")
            return

        params = {
            "model": self.model,
            "language": self.language,
            "encoding": "linear16",
            "sample_rate": str(self.sample_rate),
            "channels": "1",
            "punctuate": "true",
            "interim_results": "true",
            "endpointing": str(self.endpointing_ms),
            "smart_format": "true",
        }
        query_string = urllib.parse.urlencode(params)
        url = f"wss://api.deepgram.com/v1/listen?{query_string}"
        headers = {"Authorization": f"Token {self.api_key}"}

        try:
            self.ws = await websockets.connect(url, additional_headers=headers)
            self._closed = False
            self._listen_task = asyncio.create_task(self._listen_loop())
            logger.info("Connected to Deepgram streaming WebSocket.", model=self.model)
        except Exception as e:
            logger.error(f"Failed to connect to Deepgram: {e}")
            self.ws = None

    async def _listen_loop(self):
        """Read transcription frames from Deepgram."""
        if not self.ws:
            return
        try:
            async for message in self.ws:
                if self._closed:
                    break
                if isinstance(message, str):
                    data = json.loads(message)
                    event = self._parse_deepgram_message(data)
                    if event:
                        await self._out_queue.put(event)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            if not self._closed:
                logger.error(f"Deepgram listen loop error: {e}")

    def _parse_deepgram_message(self, data: dict) -> TranscriptEvent | None:
        """Extract transcript from Deepgram response payload."""
        channel = data.get("channel")
        if not channel:
            return None
        alternatives = channel.get("alternatives", [])
        if not alternatives:
            return None

        alt = alternatives[0]
        transcript = alt.get("transcript", "")
        if not transcript.strip():
            return None

        is_final = data.get("is_final", False)
        speech_final = data.get("speech_final", False)
        confidence = alt.get("confidence", 1.0)
        start = data.get("start", 0.0) * 1000.0
        duration = data.get("duration", 0.0) * 1000.0

        return TranscriptEvent(
            text=transcript,
            is_final=is_final,
            confidence=confidence,
            start_time_ms=start,
            duration_ms=duration,
            speech_final=speech_final,
            raw=data
        )

    async def send_audio(self, pcm_chunk: bytes):
        """Send 16-bit linear PCM audio chunk."""
        if self.ws and not self._closed:
            try:
                await self.ws.send(pcm_chunk)
            except Exception as e:
                logger.debug(f"Error sending audio to Deepgram: {e}")

    async def receive_events(self) -> AsyncGenerator[TranscriptEvent, None]:
        """Stream transcription events to the consumer."""
        while not self._closed:
            try:
                event = await asyncio.wait_for(self._out_queue.get(), timeout=0.1)
                yield event
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break

    async def disconnect(self):
        """Close connection cleanly."""
        self._closed = True
        if self._listen_task:
            self._listen_task.cancel()
        if self.ws:
            try:
                # Send empty buffer to close Deepgram stream cleanly
                await self.ws.send(json.dumps({"type": "CloseStream"}))
                await self.ws.close()
            except Exception:
                pass
            self.ws = None
        logger.debug("Deepgram STT disconnected.")

# Deepgram WebSocket reconnect logic
