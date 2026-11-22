"""Twilio Media Streams transport handler for real-time PSTN phone calls.
Performs G.711 μ-law (8kHz) <-> Linear PCM (16kHz) transcoding on the fly.
"""

import asyncio
import base64
import json
from fastapi import WebSocket, WebSocketDisconnect
from src.server.session import CallSession
from src.utils.audio import ulaw_to_pcm16, pcm16_to_ulaw, resample_audio
from src.utils.logger import logger


class TwilioMediaStreamHandler:
    """Handles full-duplex audio bridging between Twilio PSTN phone calls and the Voice AI session."""

    def __init__(self, websocket: WebSocket):
        self.ws = websocket
        self.session: CallSession | None = None
        self.stream_sid: str | None = None
        self.call_sid: str | None = None

    async def run(self):
        await self.ws.accept()
        logger.info("Twilio Media Stream connected.")

        async def send_control(data: dict):
            # If agent was interrupted, send Twilio clear frame to clear phone audio buffer immediately
            if data.get("type") == "interruption" and self.stream_sid:
                clear_msg = {
                    "event": "clear",
                    "streamSid": self.stream_sid
                }
                try:
                    await self.ws.send_text(json.dumps(clear_msg))
                    logger.debug("Sent Twilio buffer clear event.")
                except Exception:
                    pass

        async def send_audio(pcm16_chunk: bytes):
            """Convert 16kHz linear PCM to 8kHz μ-law and stream to Twilio caller."""
            if not self.stream_sid or not pcm16_chunk:
                return

            try:
                # 1. Downsample from 16000Hz to 8000Hz
                pcm8k = resample_audio(pcm16_chunk, orig_sr=16000, target_sr=8000)
                # 2. Encode to 8-bit G.711 μ-law
                ulaw_bytes = pcm16_to_ulaw(pcm8k)
                # 3. Base64 encode for Twilio media JSON protocol
                payload_b64 = base64.b64encode(ulaw_bytes).decode("ascii")

                media_msg = {
                    "event": "media",
                    "streamSid": self.stream_sid,
                    "media": {
                        "payload": payload_b64
                    }
                }
                await self.ws.send_text(json.dumps(media_msg))
            except Exception as e:
                logger.debug(f"Error streaming audio to Twilio: {e}")

        self.session = CallSession(
            send_control_event=send_control,
            send_audio_chunk=send_audio
        )
        await self.session.start()

        try:
            while True:
                message_text = await self.ws.receive_text()
                data = json.loads(message_text)
                event = data.get("event")

                if event == "start":
                    start_data = data.get("start", {})
                    self.stream_sid = start_data.get("streamSid")
                    self.call_sid = start_data.get("callSid")
                    logger.info(f"Twilio call started. Stream SID: {self.stream_sid}, Call SID: {self.call_sid}")

                elif event == "media":
                    # Inbound audio chunk from caller
                    media_payload = data.get("media", {}).get("payload")
                    if media_payload:
                        # 1. Base64 decode 8kHz μ-law audio
                        ulaw_bytes = base64.b64decode(media_payload)
                        # 2. Decode μ-law to 8kHz linear PCM
                        pcm8k = ulaw_to_pcm16(ulaw_bytes)
                        # 3. Upsample 8kHz PCM to 16kHz PCM for voice pipeline
                        pcm16k = resample_audio(pcm8k, orig_sr=8000, target_sr=16000)
                        # 4. Push to session queue
                        await self.session.push_audio_frame(pcm16k)

                elif event == "stop":
                    logger.info(f"Twilio call stopped for stream: {self.stream_sid}")
                    break

        except WebSocketDisconnect:
            logger.info("Twilio WebSocket disconnected.")
        except Exception as e:
            logger.error(f"Twilio handler error: {e}")
        finally:
            if self.session:
                await self.session.close()

# Twilio ulaw decode fix
