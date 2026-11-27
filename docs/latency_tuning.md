# ⚡ Latency Tuning Guide: Achieving <800ms TTFA

To achieve human-like conversational responsiveness, Time-To-First-Audio (TTFA) must stay below **800 ms** (ideal: 500–700 ms).

## Latency Budget Breakdown

| Component | Standard Setup | Optimized Voice Pipeline |
|-----------|----------------|--------------------------|
| Inbound Network | 50–100 ms | 20–40 ms (Region affinity) |
| VAD Silence Threshold | 700–1200 ms | 300–450 ms (Semantic Turn Detector) |
| STT Finalization | 200–400 ms | 80–140 ms (Deepgram Nova-2 streaming) |
| LLM TTFT (Time-to-first-token) | 600–1200 ms | 150–280 ms (Groq / gpt-4o-mini + prompt caching) |
| Sentence Chunker Delay | 0 ms | 0–15 ms (Regex streaming buffer) |
| TTS TTFB (Time-to-first-byte) | 300–800 ms | 80–160 ms (Cartesia Sonic / ElevenLabs Turbo) |
| Outbound Network | 50–100 ms | 20–40 ms (Direct binary WebSocket stream) |
| **Total Turn Latency** | **1900–3800 ms (Robotic)** | **450–780 ms (Human-speed)** |

---

## 7 Core Optimization Techniques

1. **Sentence Chunking & Early Pipeline Handoff**
   Never wait for the entire LLM response before initiating TTS. The `SentenceChunker` emits the first sentence after just 3–6 words, allowing TTS to synthesize sentence #1 while the LLM is still drafting sentence #2.

2. **Semantic Turn-Taking**
   Instead of using a blunt 1000ms silence timer:
   - Statements ending with terminal punctuation (`.`, `?`, `!`, `।`) trigger immediately after 250–300ms of silence.
   - Statements trailing on conjunctions ("and...", "so...", "kyunki...") expand the silence allowance to 700ms.

3. **Conversational Fillers for Tool Calls**
   Database and calendar lookups typically take 150–350ms. Emitting an instant spoken filler ("*Let me check that opening for you...*") keeps the audio channel active and prevents dead air.

4. **Co-locating Services in the Same Cloud Region**
   Place your Voice Server, Deepgram, and LLM provider endpoints in the same datacenter region (e.g. `us-east-1` or `ap-south-1` for India) to eliminate cross-continent roundtrip penalties.

5. **Direct Binary Audio Frames**
   Audio frames are streamed directly as raw 16-bit PCM binary payloads over WebSocket, eliminating base64 encoding/decoding overhead (33% bandwidth savings).

6. **History Windowing & Compression**
   Older dialogue turns are continuously compressed into a concise summary to keep the LLM context prompt light (<1000 tokens), preserving sub-200ms TTFT.

# Tuning guide for VAD delay
