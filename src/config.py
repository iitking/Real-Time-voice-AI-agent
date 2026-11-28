"""Configuration management using Pydantic Settings v2.
Loads settings from environment variables and .env file.
"""

from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # Server settings
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    LOG_LEVEL: str = "INFO"
    CORS_ORIGINS: list[str] = ["*"]
    ENVIRONMENT: str = "development"

    # Pipeline Architecture Mode
    PIPELINE_MODE: Literal["cascade", "s2s"] = "cascade"

    # STT Settings
    STT_PROVIDER: Literal["deepgram", "whisper", "mock"] = "deepgram"
    DEEPGRAM_API_KEY: str = Field(default="", description="Deepgram API key for streaming STT")
    DEEPGRAM_MODEL: str = "nova-2"
    DEEPGRAM_LANGUAGE: str = "en-US"
    DEEPGRAM_PUNCTUATE: bool = True
    DEEPGRAM_INTERIM_RESULTS: bool = True
    DEEPGRAM_ENDPOINTING_MS: int = 300

    # LLM Settings
    LLM_PROVIDER: Literal["openai", "groq", "ollama", "mock"] = "openai"
    OPENAI_API_KEY: str = Field(default="", description="OpenAI or OpenAI-compatible API key")
    OPENAI_BASE_URL: str | None = None
    OPENAI_MODEL: str = "gpt-4o-mini"
    LLM_TEMPERATURE: float = 0.2
    LLM_MAX_TOKENS: int = 150
    VOICE_SYSTEM_PROMPT_VARIANT: str = "receptionist"

    # TTS Settings
    TTS_PROVIDER: Literal["edge_tts", "elevenlabs", "cartesia", "openai", "mock"] = "edge_tts"
    ELEVENLABS_API_KEY: str = Field(default="", description="ElevenLabs API key")
    ELEVENLABS_VOICE_ID: str = "21m00Tcm4TlvDq8ikWAM"  # Rachel / default voice
    ELEVENLABS_MODEL_ID: str = "eleven_turbo_v2_5"
    CARTESIA_API_KEY: str = Field(default="", description="Cartesia API key")
    CARTESIA_VOICE_ID: str = "a0e99841-438c-4a64-b679-ae501e7d6091"
    OPENAI_TTS_VOICE: str = "alloy"
    EDGE_TTS_VOICE: str = "en-US-JennyNeural"
    EDGE_TTS_VOICE_HINGLISH: str = "hi-IN-SwaraNeural"

    # Audio Parameters
    AUDIO_SAMPLE_RATE: int = 16000
    AUDIO_CHANNELS: int = 1
    AUDIO_SAMPLE_WIDTH: int = 2  # 16-bit PCM = 2 bytes per sample
    AUDIO_CHUNK_MS: int = 20     # 20ms chunk = 320 samples = 640 bytes at 16kHz
    
    # VAD & Turn Detection
    VAD_THRESHOLD: float = 0.45
    MIN_SILENCE_DURATION_MS: int = 400
    SPEECH_PAD_MS: int = 80
    SEMANTIC_TURN_DETECTION: bool = True
    MAX_TURN_DURATION_S: float = 20.0
    BACKCHANNEL_MAX_DURATION_MS: int = 450

    # Interruption / Barge-in
    BARGE_IN_ENABLED: bool = True
    BARGE_IN_MIN_SPEECH_FRAMES: int = 3  # ~60ms of continuous speech to trigger barge-in

    # Telephony (Twilio)
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_PHONE_NUMBER: str = ""
    PUBLIC_URL: str = ""  # ngrok or production URL for Twilio webhook

    # Observability & Latency Targets
    TARGET_TTFA_MS: int = 800
    ENABLE_PROMETHEUS: bool = True
    ENABLE_CALL_RECORDING: bool = False

    # Safety & Guardrails
    ENABLE_CONSENT_NOTICE: bool = True
    CONSENT_NOTICE_TEXT: str = "This call is assisted by an AI agent for quality and scheduling."
    MASK_PII: bool = True
    MAX_CALL_DURATION_S: int = 600  # 10 minutes max call


# Global settings instance
settings = Settings()

# Provider defaults verified
