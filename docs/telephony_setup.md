# 📞 Telephony Integration Guide (Twilio Media Streams)

Connect real PSTN telephone calls to your voice AI agent.

```
Caller Phone ──► Twilio Phone Number ──► Twilio Media Stream (WebSocket)
                                                │
                                                ▼ (μ-law 8kHz)
                                    [Resample ➜ 16kHz PCM]
                                                │
                                    [STT ➜ LLM ➜ TTS]
                                                │
                                    [μ-law Encode ➜ Twilio]
                                                │
                                                ▼
                                           Caller Ear
```

---

## 1. Local Testing with Ngrok

1. Start your local voice server:
   ```bash
   uvicorn src.server.main:app --port 8000
   ```

2. Expose port 8000 using ngrok:
   ```bash
   ngrok http 8000
   ```
   Note your forwarding URL, e.g. `https://your-domain.ngrok-free.app`.

---

## 2. Twilio Webhook Configuration

1. Log into your [Twilio Console](https://console.twilio.com/).
2. Navigate to **Phone Numbers ➜ Manage ➜ Active Numbers**.
3. Under **Voice & Fax**, set **A CALL COMES IN** to:
   - Method: `HTTP POST`
   - URL: `https://your-domain.ngrok-free.app/telephony/inbound`

---

## 3. TwiML Flow

When a caller dials your Twilio number, Twilio requests `/telephony/inbound`, which responds with:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say>Connecting to Apex Health Clinic voice assistant.</Say>
    <Connect>
        <Stream url="wss://your-domain.ngrok-free.app/ws/telephony" />
    </Connect>
</Response>
```

---

## 4. Audio Transcoding & Telephony Barge-In

- **Inbound:** Twilio streams 8kHz G.711 μ-law base64 audio chunks. The server decodes μ-law to linear PCM and upsamples to 16kHz for STT.
- **Outbound:** TTS audio (16kHz PCM) is downsampled to 8kHz, encoded to G.711 μ-law, base64 encoded, and transmitted to Twilio.
- **Barge-in / Interruption:** When the caller interrupts the agent, the server sends a `clear` message:
  ```json
  {
    "event": "clear",
    "streamSid": "MZ..."
  }
  ```
  Twilio immediately clears the telephone buffer so the caller does not hear trailing audio.

# Twilio webook URL config
