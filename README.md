# 🎙️ Real-Time Voice AI Agent

> **An ultra-low latency (<800ms TTFA), real-time, streaming voice AI assistant.**
> Talk naturally with the agent, interrupt at any time (barge-in), trigger function calls (appointment booking & CRM), search clinic knowledge bases (RAG), and interact seamlessly via web browser or real phone calls (Twilio PSTN).

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://opensource.org/licenses/MIT)
[![Python: 3.11+](https://img.shields.io/badge/python-3.11%2B-brightgreen.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![Latency](https://img.shields.io/badge/TTFA-<800ms-success.svg)](#-latency-budget)
[![Turn-Taking](https://img.shields.io/badge/Turn--Taking-Semantic%20VAD-purple.svg)](#-voice-activity--semantic-turn-detection)

---

## 📑 Table of Contents

- [Key Highlights](#-key-highlights)
- [Architecture](#-architecture)
- [Dual Architecture: Cascade vs Speech-to-Speech](#-dual-architecture-cascade-vs-speech-to-speech)
- [Latency Budget (<800ms)](#-latency-budget)
- [Components Detail](#-components-detail)
  - [VAD & Semantic Turn Detection](#voice-activity--semantic-turn-detection)
  - [Barge-In Interruption Controller](#barge-in-interruption-controller)
  - [Agent Brain & Function Calling](#agent-brain--function-calling)
  - [Low-Latency RAG Knowledge Base](#low-latency-rag-knowledge-base)
  - [Telephony (Twilio Media Streams)](#telephony-integration-twilio)
- [Project Structure](#-project-structure)
- [Quick Start](#-quick-start)
- [Evaluation & Benchmarking](#-evaluation--benchmarking)
- [Observability & Monitoring](#-observability--monitoring)
- [License](#-license)

---

## 🌟 Key Highlights

- **⚡ Streaming Everywhere:** STT, LLM tokens, and TTS audio chunks overlap concurrently. The client hears the first sentence while subsequent sentences are still being generated.
- **🛑 Instant Barge-In (Interruption):** User speaks while the agent is talking? The server halts LLM generation, stops TTS synthesis, purges audio queues, and synchronizes memory history to what was *actually heard*.
- **🧠 Semantic Turn Detection:** Distinguishes between trailing conjunctions (*"and...", "so...", "kyunki..."*) and completed thoughts, eliminating awkward early cut-offs.
- **💬 Conversational Filler Phrases:** When executing tool calls (calendar lookup, DB query), the agent immediately utters natural fillers (*"Let me check that opening for you..."*) to eliminate dead air.
- **🏥 Healthcare Receptionist Persona:** Complete appointment booking flow, cancellation, patient CRM lookups, and clinic FAQ RAG.
- **🌐 Multilingual & Hinglish:** Natural code-switching and comprehension across English, Hindi, and Hinglish.
- **📞 Real Telephony:** Built-in Twilio Media Streams bridge with on-the-fly 8kHz μ-law ↔ 16kHz PCM audio resampling.
- **📊 Prometheus Observability:** Built-in `/metrics` exporter recording p50 and p95 Time-To-First-Audio (TTFA).
- **🎨 Interactive Web UI:** Glowing audio orb visualizer reacting to microphone and speaker energy, live transcript, and real-time bookings feed.

---

## 🏛️ Architecture

```
┌────────────────────────── CLIENT LAYER ──────────────────────────┐
│  Browser Web Audio API (WebSocket)  │  Phone Call (Twilio SIP)   │
│  Mic 16kHz PCM ─────────────────────┼─► Speaker 16kHz PCM        │
└─────────────────┬───────────────────┴──────────────▲─────────────┘
                  │ Inbound Audio                    │ Outbound Audio
                  ▼                                  │
┌──────────────────────── VOICE SERVER CORE ────────────────────────┐
│                                                                   │
│  Transport Adapter ──► Audio Queue                                │
│                            │                                      │
│                            ▼                                      │
│                   Silero / Energy VAD                             │
│                            │                                      │
│                            ▼                                      │
│                   Semantic Turn Detector                          │
│                            │                                      │
│                            ▼                                      │
│               Streaming STT (Deepgram Nova-2)                     │
│                            │ (interim / final text)               │
│                            ▼                                      │
│             ┌─────── AGENT BRAIN ────────┐                        │
│             │  LLM Streaming (Groq/OAI)  │                        │
│             │   ├─ Voice System Prompt   │                        │
│             │   ├─ Sliding Window Memory │                        │
│             │   ├─ RAG Knowledge Base    │                        │
│             │   └─ Tools (Calendar, CRM) │                        │
│             └──────────────┬─────────────┘                        │
│                            │ token stream                         │
│                            ▼                                      │
│                   Sentence Chunker                                │
│                            │                                      │
│                            ▼                                      │
│               Streaming TTS (ElevenLabs / Cartesia) ──────────────┘
│
│  ⚡ Barge-In Controller:
│     Trigger: User speaks during SPEAKING / THINKING
│     Actions: Cancel Task ➜ Stop TTS ➜ Flush Audio ➜ Truncate History
└───────────────────────────────────────────────────────────────────┘
```

---

## ⚖️ Dual Architecture: Cascade vs Speech-to-Speech

| Metric / Capability | Cascaded Pipeline (`STT ➜ LLM ➜ TTS`) | Speech-to-Speech (`Realtime S2S`) |
|---------------------|---------------------------------------|-----------------------------------|
| **Time-to-First-Audio (TTFA)** | **~450–750 ms** | **~450–600 ms** |
| **Est. Cost per Minute** | **$0.015 – $0.025** (Cost effective) | **$0.060 – $0.180** (Expensive) |
| **Component Flexibility** | **High** (Swap Deepgram, Groq, ElevenLabs) | **Low** (Single vendor lock-in) |
| **Barge-In Control** | **Instant** (Local audio frame interrupt) | **Server VAD dependent** |
| **Function Calling Ease** | **High** (Native JSON Schema + Fillers) | **Moderate** |
| **Debugging & Observability**| **Stage-wise latency profiling** | **Black box** |

---

## ⏱️ Latency Budget

Target: **User silence to first audio chunk < 800 ms**.

```
User Stops Speaking
       │
       ├─► Network In (20-40ms)
       ├─► VAD & End-of-Turn Detection (250-350ms)
       ├─► STT Finalization (80-140ms)
       ├─► LLM TTFT (150-250ms)
       ├─► Sentence Chunker (0-15ms)
       ├─► TTS TTFB (80-150ms)
       ├─► Network Out (20-40ms)
       ▼
Agent Speaks (<800ms Total TTFA)
```

---

## 🧩 Components Detail

### Voice Activity & Semantic Turn Detection
- Dual-engine VAD: Loads **Silero VAD** with an integrated zero-dependency **Adaptive Energy + Spectral ZCR VAD** fallback.
- Semantic Turn-Taking: Inspects trailing words. Conjunctions (*"and...", "so...", "kyunki..."*) increase the required silence threshold by +300ms, while terminal punctuation (`.`, `?`, `!`, `।`) allows instant turn closure (<300ms).

### Barge-In Interruption Controller
1. **Detection:** Listens for voice activity while the agent is in `SPEAKING` or `THINKING` state.
2. **Backchannel Filtering:** Filters short acknowledgements (*"uh-huh", "haan", "theek hai"*) under 450ms so they do not falsely interrupt the assistant.
3. **Cancellation:** Instantly cancels the active LLM asyncio task and sets the TTS cancellation token.
4. **Queue Purge:** Flushes all pending outbound audio and text sentence queues.
5. **Memory Synchronization:** Truncates the assistant's utterance in session history to reflect only what the caller *actually heard*.

### Agent Brain & Function Calling
Equipped with an extensible tool registry with automatic JSON schema generation:
- `check_availability(date, service)`: Checks open calendar slots.
- `book_appointment(patient_name, phone, date, time_slot, service)`: Confirms booking with unique ID.
- `cancel_appointment(booking_id)`: Cancels scheduled appointments.
- `lookup_customer(phone)`: Fetches medical history and visit notes.
- `search_knowledge_base(query)`: High-speed RAG across clinic policies and FAQs.
- `transfer_to_human(reason)`: Escalates call to front-desk staff.
- `end_call(reason)`: Concludes conversation gracefully.

### Low-Latency RAG Knowledge Base
- In-memory vectorized embedding store with cosine similarity.
- Pre-populated clinic FAQ documents (consultation fees, clinic hours, insurance, directions).
- Retrieval cache providing sub-5ms lookups.

### Telephony Integration (Twilio)
- FastAPI TwiML webhook at `/telephony/inbound`.
- Full-duplex WebSocket stream handler at `/ws/telephony`.
- On-the-fly bidirectional audio conversion: G.711 μ-law (8kHz) ↔ Linear PCM (16kHz).
- Transmits Twilio `clear` event on barge-in to purge telephone audio buffers instantly.

---

## 📁 Project Structure

```
Real-Time-voice-AI-agent/
├── pyproject.toml              # Build metadata and dependencies
├── Dockerfile                  # Containerization image
├── docker-compose.yml          # Voice Agent + Redis + Qdrant stack
├── .env.example                # Configuration blueprint
├── src/
│   ├── config.py               # Pydantic v2 settings
│   ├── server/
│   │   ├── main.py             # FastAPI entrypoint & REST endpoints
│   │   ├── session.py          # CallSession state machine & 5 streaming workers
│   │   └── transport/
│   │       ├── websocket.py    # Browser binary WebSocket audio stream
│   │       └── twilio.py       # Twilio Media Streams 8kHz μ-law bridge
│   ├── pipeline/
│   │   ├── vad.py              # Silero & Adaptive Energy VAD
│   │   ├── turn_detector.py    # Semantic Turn-Taking & EOU detection
│   │   ├── chunker.py          # Sentence Chunker (Punctuation, Hindi '।', Abbreviations)
│   │   ├── interruption.py     # Barge-in Interruption Controller
│   │   ├── stt/                # Deepgram Nova-2, Whisper, & Mock STT
│   │   ├── llm/                # Streaming LLM client & Voice prompts
│   │   └── tts/                # ElevenLabs, Cartesia, OpenAI, Edge-TTS, Mock TTS
│   ├── agent/
│   │   ├── brain.py            # Agent Brain & tool orchestration loop
│   │   ├── memory.py           # Sliding window memory & turn summarization
│   │   ├── rag.py              # In-memory vector RAG knowledge base
│   │   └── tools/              # Calendar, CRM, and system tools
│   ├── s2s/
│   │   └── realtime_adapter.py # Speech-to-Speech (S2S) Realtime API client
│   ├── guardrails/
│   │   ├── safety.py           # PII redaction & prompt injection defense
│   │   └── backchannel.py      # Backchannel acknowledgement filter
│   ├── metrics/
│   │   ├── latency.py          # TurnLatencyMetrics profiler
│   │   └── collector.py        # Prometheus exporter & latency aggregator
│   └── utils/
│       ├── audio.py            # PCM, G.711 μ-law, resampling, RMS, WAV header
│       └── logger.py           # Structured logger with turn latency tags
├── frontend/                   # Modern Web Audio UI
│   ├── index.html              # Interface with glowing orb visualizer
│   ├── app.js                  # Web Audio recorder, low-latency playback, barge-in UI
│   └── styles.css              # Dark cyberpunk / AI studio styling
├── evals/                      # Evaluation & Benchmark Suite
│   ├── simulated_caller.py     # Automated AI caller for scenario testing
│   ├── scenarios/              # Scripted multi-turn JSON test cases
│   ├── benchmark_cascade_vs_s2s.py # Cascade vs S2S benchmark
│   └── runner.py               # CLI evaluation runner
└── tests/                      # Unit & integration test suite
```

---

## 🚀 Quick Start

### 1. Setup Virtual Environment

```bash
git clone https://github.com/<your-username>/realtime-voice-ai-agent
cd realtime-voice-ai-agent

# Create virtualenv and activate
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -e ".[dev]"
```

### 2. Configure Environment

```bash
cp .env.example .env
```
*(The system comes with a fully functioning `mock` provider mode for zero-cost offline development and testing, so you can run it immediately without external API keys!)*

### 3. Launch Server

```bash
uvicorn src.server.main:app --host 0.0.0.0 --port 8000 --reload
```

Open your browser to [http://localhost:8000](http://localhost:8000), allow microphone access, and start speaking!

### 4. Running with Docker Compose

```bash
docker compose up -d
```

---

## 🧪 Evaluation & Benchmarking

### Run Automated Scenario Evals
Execute the simulated caller harness across scripted multi-turn conversation scenarios (booking, FAQ RAG, backchannel resilience, barge-in interruption):

```bash
python evals/runner.py
```

### Run Cascade vs S2S Benchmark
Compare the modular Cascaded Pipeline against Speech-to-Speech models on latency, cost, and modularity:

```bash
python evals/benchmark_cascade_vs_s2s.py
```

### Run Unit Tests
```bash
pytest tests/
```

---

## 📈 Observability & Monitoring

- **Prometheus Metrics:** `GET /metrics` exports TTFA p50/p95, turn counters, and barge-in frequency.
- **Health Check:** `GET /health` displays active provider statuses and configuration.
- **Appointments API:** `GET /api/appointments` displays real-time bookings made by the voice agent.

---

## 📜 License

MIT License. Designed and built for production-grade, real-time voice AI applications.
