"""FastAPI Voice Server entrypoint.
Mounts WebSockets, Telephony webhook, REST API endpoints, metrics exporter, and static frontend.
"""

import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from src.agent.tools.calendar import get_all_appointments
from src.config import settings
from src.metrics.collector import metrics_collector
from src.server.transport.websocket import WebSocketVoiceHandler
from src.server.transport.twilio import TwilioMediaStreamHandler
from src.utils.logger import logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"🎙️ Real-Time Voice AI Server initializing on {settings.HOST}:{settings.PORT}")
    logger.info(f"Pipeline Mode: {settings.PIPELINE_MODE} | STT: {settings.STT_PROVIDER} | LLM: {settings.LLM_PROVIDER} | TTS: {settings.TTS_PROVIDER}")
    logger.info(f"Target Latency Budget: <{settings.TARGET_TTFA_MS}ms TTFA")
    yield
    logger.info("Voice server shutting down.")


app = FastAPI(
    title="Real-Time Voice AI Agent",
    description="Ultra-low latency real-time voice agent with streaming STT, LLM, TTS, VAD, and barge-in",
    version="2.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# 1. Health check & configuration status
@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "pipeline_mode": settings.PIPELINE_MODE,
        "providers": {
            "stt": settings.STT_PROVIDER,
            "llm": settings.LLM_PROVIDER,
            "tts": settings.TTS_PROVIDER,
        },
        "target_ttfa_ms": settings.TARGET_TTFA_MS,
        "vad_threshold": settings.VAD_THRESHOLD,
        "barge_in_enabled": settings.BARGE_IN_ENABLED,
        "semantic_turn_detection": settings.SEMANTIC_TURN_DETECTION
    }


# 2. Prometheus Observability Metrics Endpoint
@app.get("/metrics", response_class=PlainTextResponse)
async def get_metrics():
    return metrics_collector.generate_prometheus_metrics()


# 3. Live Metrics Summary (JSON)
@app.get("/api/metrics/summary")
async def get_metrics_summary():
    return metrics_collector.get_summary()


# 4. View Scheduled Appointments
@app.get("/api/appointments")
async def list_appointments():
    return {"appointments": get_all_appointments()}


# 5. Twilio Inbound Call Webhook (TwiML Stream Connect)
@app.post("/telephony/inbound")
async def twilio_inbound_call(request: Request):
    """Returns TwiML instruction to connect the caller's audio to our WebSocket stream."""
    host = request.headers.get("host", f"{settings.HOST}:{settings.PORT}")
    ws_protocol = "wss" if "https" in str(request.base_url) else "ws"
    ws_url = f"{ws_protocol}://{host}/ws/telephony"

    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say>Connecting to Apex Health Clinic voice assistant.</Say>
    <Connect>
        <Stream url="{ws_url}" />
    </Connect>
</Response>"""
    return Response(content=twiml, media_type="application/xml")


@app.post("/telephony/status")
async def twilio_call_status(request: Request):
    form_data = await request.form()
    call_sid = form_data.get("CallSid")
    call_status = form_data.get("CallStatus")
    logger.info(f"Twilio call status update: CallSid={call_sid}, Status={call_status}")
    return {"status": "ok"}


# 6. WebSocket Endpoints
@app.websocket("/ws/audio")
async def websocket_audio_endpoint(websocket: WebSocket):
    """Full-duplex streaming audio endpoint for web browsers."""
    handler = WebSocketVoiceHandler(websocket)
    await handler.run()


@app.websocket("/ws/telephony")
async def websocket_telephony_endpoint(websocket: WebSocket):
    """Twilio Media Stream bidirectional audio endpoint."""
    handler = TwilioMediaStreamHandler(websocket)
    await handler.run()


# 7. Frontend UI static mount
frontend_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "frontend")
if os.path.exists(frontend_dir):
    app.mount("/static", StaticFiles(directory=frontend_dir), name="static")

    @app.get("/", response_class=HTMLResponse)
    async def serve_index():
        index_file = os.path.join(frontend_dir, "index.html")
        if os.path.exists(index_file):
            with open(index_file, "r", encoding="utf-8") as f:
                return f.read()
        return "<h1>Real-Time Voice AI Agent</h1><p>Frontend file not found.</p>"

# FastAPI lifespan events
