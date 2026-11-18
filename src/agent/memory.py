"""Conversation memory with sliding window history and turn compression.
Keeps LLM context concise for low-latency TTFT (<300ms).
"""

from dataclasses import dataclass, field
from typing import Any
from src.utils.logger import logger


@dataclass
class ConversationMemory:
    """Manages conversational dialogue turns, summarization, and caller metadata."""

    session_id: str
    max_history_turns: int = 8
    history: list[dict[str, Any]] = field(default_factory=list)
    caller_metadata: dict[str, Any] = field(default_factory=dict)
    summary_of_earlier_turns: str = ""

    def add_user_message(self, content: str):
        """Append user utterance."""
        self.history.append({"role": "user", "content": content})
        self._trim_if_needed()

    def add_assistant_message(self, content: str):
        """Append assistant response."""
        self.history.append({"role": "assistant", "content": content})
        self._trim_if_needed()

    def add_tool_message(self, tool_call_id: str, tool_name: str, result_content: str):
        """Append tool execution result."""
        self.history.append({
            "role": "tool",
            "tool_call_id": tool_call_id,
            "name": tool_name,
            "content": result_content
        })

    def truncate_last_assistant_message(self, actual_spoken_text: str):
        """Used during interruption / barge-in.
        Replaces unuttered assistant response with what the user actually heard!
        """
        for i in range(len(self.history) - 1, -1, -1):
            if self.history[i].get("role") == "assistant":
                if actual_spoken_text.strip():
                    self.history[i]["content"] = actual_spoken_text.strip()
                else:
                    # Assistant barely started speaking when interrupted
                    del self.history[i]
                break

    def get_messages(self, system_prompt: str) -> list[dict[str, Any]]:
        """Construct full prompt messages for LLM."""
        messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]

        if self.summary_of_earlier_turns:
            messages.append({
                "role": "system",
                "content": f"Summary of earlier conversation: {self.summary_of_earlier_turns}"
            })

        messages.extend(self.history)
        return messages

    def _trim_if_needed(self):
        """Compress history if it exceeds maximum turns to preserve low latency."""
        if len(self.history) > (self.max_history_turns * 2):
            # Extract older turns to summarize
            older = self.history[:4]
            self.history = self.history[4:]
            snippets = [
                f"{m.get('role')}: {m.get('content')}" for m in older
                if m.get('content') and isinstance(m.get('content'), str)
            ]
            if snippets:
                compressed = "; ".join(snippets)
                if self.summary_of_earlier_turns:
                    self.summary_of_earlier_turns += f" | {compressed}"
                else:
                    self.summary_of_earlier_turns = compressed
            logger.debug("Trimmed older dialogue turns into memory summary.", session_id=self.session_id)

# Memory token budget
