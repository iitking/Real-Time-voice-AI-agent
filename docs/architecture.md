# 🎙️ Architecture & System Design | Real-Time Voice AI Agent

## 1. High-Level Architecture

The system executes a real-time, bidirectional streaming pipeline connecting web browsers and PSTN telephony (Twilio) to an AI agent brain.

```
┌──────────────────────────────── CLIENT LAYER ───────────────────────────────┐
│  Web Browser (Web Audio API / WebSocket)  │  Phone Call (Twilio μ-law 8kHz)  │
│  Mic Audio In (16kHz PCM)                 │  Speaker Audio Out (16kHz PCM)   │
└───────────────────────┬───────────────────┴───────────────▲─────────────────┘
                        │ Inbound PCM chunks                │ Outbound PCM
                        ▼                                   │
┌─────────────────────────── VOICE SERVER CORE ────────────────────────────────┐
│                                                                              │
│  Transport Adapter ──► Audio Buffer (20ms)                                  │
│                                │                                             │
│                                ▼                                             │
│                       Silero / Energy VAD                                    │
│                                │                                             │
│                                ▼                                             │
│                       Semantic Turn Detector                                 │
│                                │                                             │
│                                ▼                                             │
│                   Streaming STT (Deepgram Nova-2)                            │
│                                │ (interim / final text)                      │
│                                ▼                                             │
│               ┌────────── AGENT BRAIN ──────────┐                            │
│               │  LLM Streaming (Groq / OpenAI)   │                            │
│               │   ├─ Voice-First System Prompt   │                            │
│               │   ├─ Conversational Memory       │                            │
│               │   ├─ RAG Knowledge Base          │                            │
│               │   └─ Tools (Calendar, CRM)       │                            │
│               └────────────────┬────────────────┘                            │
│                                │ token stream                                │
│                                ▼                                             │
│                       Sentence Chunker                                       │
│                                │ (sentence boundaries)                       │
│                                ▼                                             │
│                   Streaming TTS (ElevenLabs/Cartesia) ───────────────────────┘
│
│  ⚡ Interruption (Barge-In) Controller:
│     Trigger: User speaks while Agent is SPEAKING / THINKING
│     Actions: Cancel LLM Task ➜ Stop TTS ➜ Flush Audio Queue ➜ Truncate History
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Conversation State Machine

```
                 ┌──────────┐
         ┌──────►│   IDLE   │◄───────────────────────────┐
         │       └────┬─────┘                            │
         │            │ user speech starts (VAD)         │
         │            ▼                                  │
         │       ┌──────────┐                            │
         │       │LISTENING │ (STT streaming)            │
         │       └────┬─────┘                            │
         │            │ end-of-turn detected             │
         │            ▼                                  │
         │       ┌──────────┐   tool execution  ┌────────┐
         │       │ THINKING │──────────────────►│TOOL RUN│
         │       │  (LLM)   │◄──────────────────└────────┘
         │       └────┬─────┘
         │            │ first sentence chunk ready
         │            ▼
         │       ┌──────────┐   playback finished
         │       │ SPEAKING │────────────────────────────┘
         │       └────┬─────┘
         │            │ user speaks (barge-in interruption)
         └────────────┘  ➜ cancel LLM/TTS, flush queues ➜ LISTENING
```

---

## 3. Barge-In Interruption Sequence

```
Caller                 VoiceServer                   LLM/TTS
  │                         │                           │
  │── (speaks while agent) ─►│                           │
  │                         │── cancel_llm_task() ─────►│
  │                         │── set(tts_cancel_event) ─►│
  │                         │── flush(audio_out_queue)  │
  │                         │── truncate_history()      │
  │◄── send({"interrupted"})│                           │
  │                         │                           │
  │ (speaker mutes instantly│                           │
  │  and enters LISTENING)  │                           │
```

# Architecture diagram updated
