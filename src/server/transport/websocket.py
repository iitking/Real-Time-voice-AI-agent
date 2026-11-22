"""WebSocket transport handler for browser-based real-time voice streaming.
Handles binary PCM16 audio frames and JSON control messages.
"""

import asyncio
import json
from fastapi import WebSocket, WebSocketDisconnect
from src.server.session import CallSession
from src.utils.logger import logger


class WebSocketVoiceHandler:
    """Manages full-duplex voice streaming over WebSocket."""

    def __init__(self, websocket: WebSocket):
        self.ws = websocket
        self.session: CallSession | None = None

    async def run(self):
        await self.ws.accept()
        logger.info("New browser client connected via WebSocket.")

        async def send_control(data: dict):
            try:
                await self.ws.send_text(json.dumps(data))
            except Exception:
                pass

        async def send_audio(pcm_bytes: bytes):
            try:
                await self.ws.send_bytes(pcm_bytes)
            except Exception:
                pass

        # Create session
        self.session = CallSession(
            send_control_event=send_control,
            send_audio_chunk=send_audio
        )
        await self.session.start()

        # Emit initial session ready event
        await send_control({
            "type": "ready",
            "session_id": self.session.session_id,
            "sample_rate": 16000,
            "state": self.session.state
        })

        try:
            while True:
                message = await self.ws.receive()

                if "bytes" in message and message["bytes"]:
                    # Binary PCM16 audio from client microphone
                    pcm_frame = message["bytes"]
                    await self.session.push_audio_frame(pcm_frame)

                elif "text" in message and message["text"]:
                    # JSON control event
                    try:
                        data = json.loads(message["text"])
                        msg_type = data.get("type")

                        if msg_type == "ping":
                            await send_control({"type": "pong", "time": data.get("time")})

                        elif msg_type == "user_text":
                            # Direct text injection (push-to-talk / text input)
                            text = data.get("text", "")
                            if text:
                                await self.session.text_in_queue.put(text)
                                self.session.set_state("THINKING")

                        elif msg_type == "interrupt":
                            # Client-triggered manual interruption
                            await self.session.vad.process_frame(b"\x00" * 640)
                            from src.pipeline.interruption import InterruptionHandler
                            await InterruptionHandler.handle_user_barge_in(self.session)

                        elif msg_type == "config":
                            # Dynamic config update (e.g. switch prompt variant)
                            pass

                    except json.JSONDecodeError:
                        continue

        except WebSocketDisconnect:
            logger.info("Browser client disconnected WebSocket.")
        except Exception as e:
            logger.error(f"WebSocket voice handler error: {e}")
        finally:
            if self.session:
                await self.session.close()

# WS ping-pong heartbeat
