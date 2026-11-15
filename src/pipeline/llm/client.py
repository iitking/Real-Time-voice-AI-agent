"""Streaming LLM client supporting OpenAI, Groq, local endpoints, and an intelligent MockLLM.
"""

import asyncio
import json
from dataclasses import dataclass, field
from typing import AsyncGenerator, Any
import httpx
from src.config import settings
from src.utils.logger import logger


@dataclass
class ToolCallDelta:
    id: str
    name: str
    arguments: str


@dataclass
class LLMStreamDelta:
    content: str = ""
    tool_calls: list[ToolCallDelta] = field(default_factory=list)
    finish_reason: str | None = None


class BaseLLMClient:
    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None
    ) -> AsyncGenerator[LLMStreamDelta, None]:
        raise NotImplementedError


class OpenAILLMClient(BaseLLMClient):
    """Streaming client for OpenAI or OpenAI-compatible APIs (Groq, vLLM, Ollama)."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "gpt-4o-mini",
        base_url: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 150
    ):
        self.api_key = api_key or settings.OPENAI_API_KEY
        self.model = model or settings.OPENAI_MODEL
        self.base_url = (base_url or settings.OPENAI_BASE_URL or "https://api.openai.com/v1").rstrip("/")
        self.temperature = temperature
        self.max_tokens = max_tokens

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None
    ) -> AsyncGenerator[LLMStreamDelta, None]:
        if not self.api_key:
            logger.warning("OpenAI API key missing; falling back to MockLLM.")
            async for delta in MockLLMClient().stream_chat(messages, tools):
                yield delta
            return

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": True,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                async with client.stream("POST", url, headers=headers, json=payload) as response:
                    if response.status_code != 200:
                        err = await response.aread()
                        logger.error(f"LLM API error ({response.status_code}): {err.decode('utf-8', errors='ignore')}")
                        yield LLMStreamDelta(content="I am having a brief connection issue. Could you repeat that?")
                        return

                    async for line in response.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        data_str = line[6:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            data = json.loads(data_str)
                            choice = data.get("choices", [{}])[0]
                            delta_json = choice.get("delta", {})
                            content = delta_json.get("content") or ""
                            finish_reason = choice.get("finish_reason")

                            tool_calls: list[ToolCallDelta] = []
                            if "tool_calls" in delta_json:
                                for tc in delta_json["tool_calls"]:
                                    tc_id = tc.get("id", "")
                                    fn = tc.get("function", {})
                                    fn_name = fn.get("name", "")
                                    fn_args = fn.get("arguments", "")
                                    tool_calls.append(ToolCallDelta(id=tc_id, name=fn_name, arguments=fn_args))

                            yield LLMStreamDelta(
                                content=content,
                                tool_calls=tool_calls,
                                finish_reason=finish_reason
                            )
                        except json.JSONDecodeError:
                            continue

        except Exception as e:
            logger.error(f"LLM stream connection error: {e}")
            yield LLMStreamDelta(content="Sorry, I am having trouble connecting right now.")


class MockLLMClient(BaseLLMClient):
    """Smart offline mock LLM supporting function calling and natural receptionist dialogues."""

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None
    ) -> AsyncGenerator[LLMStreamDelta, None]:
        # Check if the last message is a tool result
        last_msg = messages[-1] if messages else {}
        if last_msg.get("role") == "tool":
            tool_content = last_msg.get("content", "")
            try:
                data = json.loads(tool_content)
                res = data.get("result", {})
                if "spoken_summary" in res:
                    reply = res["spoken_summary"] + " Which slot works best for you?"
                elif "spoken_confirmation" in res:
                    reply = res["spoken_confirmation"]
                elif "spoken_answer" in res:
                    reply = res["spoken_answer"]
                else:
                    reply = "I have updated that information for you. How else may I assist?"
            except Exception:
                reply = "I have checked that for you. How would you like to proceed?"

            for word in reply.split():
                yield LLMStreamDelta(content=word + " ")
                await asyncio.sleep(0.01)
            return

        # Inspect user's latest query
        user_msg = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                user_msg = m.get("content", "").lower()
                break

        # Check if caller is confirming a booking with their name or time
        if any(w in user_msg for w in ["name is", "vikram", "rohan", "book it", "sounds great", "confirm"]):
            time_slot = "03:00 PM" if "three" in user_msg or "3" in user_msg else "11:30 AM"
            name = "Vikram Malhotra" if "vikram" in user_msg else "Patient"
            yield LLMStreamDelta(
                tool_calls=[
                    ToolCallDelta(
                        id="call_mock_book",
                        name="book_appointment",
                        arguments=json.dumps({
                            "patient_name": name,
                            "date": "tomorrow",
                            "time_slot": time_slot,
                            "service": "General Consultation"
                        })
                    )
                ]
            )
            return

        # Check if caller wants to check or book appointments
        if any(w in user_msg for w in ["appointment", "book", "schedule", "dr", "doctor", "slot", "milna"]):
            if "tomorrow" in user_msg or "3" in user_msg or "afternoon" in user_msg or "sharma" in user_msg:
                # Trigger calendar tool call
                yield LLMStreamDelta(
                    tool_calls=[
                        ToolCallDelta(
                            id="call_mock_1",
                            name="check_availability",
                            arguments=json.dumps({"date": "tomorrow", "service": "Dr. Sharma"})
                        )
                    ]
                )
                return
            else:
                reply = "I would be happy to help you with that. Which doctor would you like to see, and on what date?"
        elif any(w in user_msg for w in ["fee", "cost", "price", "timing", "hours", "hour", "insurance", "cardiology", "kitna"]):
            # Trigger RAG knowledge base search
            yield LLMStreamDelta(
                tool_calls=[
                    ToolCallDelta(
                        id="call_mock_rag",
                        name="search_knowledge_base",
                        arguments=json.dumps({"query": user_msg})
                    )
                ]
            )
            return
        elif any(w in user_msg for w in ["human", "operator", "receptionist", "transfer", "agent"]):
            yield LLMStreamDelta(
                tool_calls=[
                    ToolCallDelta(
                        id="call_mock_transfer",
                        name="transfer_to_human",
                        arguments=json.dumps({"reason": "Caller requested human operator"})
                    )
                ]
            )
            return
        elif any(w in user_msg for w in ["bye", "thank", "thanks", "alvida", "dhanyawad", "shukriya"]):
            reply = "You are very welcome! Take care and have a wonderful day ahead."
        elif any(w in user_msg for w in ["namaste", "kaise ho", "kya haal"]):
            reply = "Namaste! Main badhiya hoon. Apex Clinic me aapka swagat hai. Main aapki kya madad kar sakti hoon?"
        else:
            reply = "Hello! Apex Clinic reception here. How can I assist you with your appointment today?"

        # Stream words as tokens with small delay
        words = reply.split()
        for idx, word in enumerate(words):
            token = word + (" " if idx < len(words) - 1 else "")
            yield LLMStreamDelta(content=token)
            await asyncio.sleep(0.01)


def get_llm_client() -> BaseLLMClient:
    """Factory creating configured LLM client."""
    if settings.LLM_PROVIDER in ["openai", "groq", "ollama"] and settings.OPENAI_API_KEY:
        return OpenAILLMClient(
            api_key=settings.OPENAI_API_KEY,
            model=settings.OPENAI_MODEL,
            base_url=settings.OPENAI_BASE_URL,
            temperature=settings.LLM_TEMPERATURE,
            max_tokens=settings.LLM_MAX_TOKENS
        )
    return MockLLMClient()

# Parallel tool call support
