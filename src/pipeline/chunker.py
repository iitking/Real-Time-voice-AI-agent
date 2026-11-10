"""Sentence Chunker for streaming LLM tokens to low-latency streaming TTS.
Splits streaming tokens on natural spoken boundaries while preserving abbreviations and numbers.
"""

import re
from typing import AsyncGenerator, Iterator


class SentenceChunker:
    """Chunks incoming LLM token stream into natural, speakable sentence units."""

    # Common English and Hindi honorifics and abbreviations to NOT split on
    ABBREVIATIONS = {
        "mr.", "mrs.", "ms.", "dr.", "prof.", "sr.", "jr.", "vs.", "etc.",
        "e.g.", "i.e.", "approx.", "dept.", "est.", "min.", "sec.",
        "a.m.", "p.m.", "am.", "pm.", "jan.", "feb.", "mar.", "apr.",
        "aug.", "sept.", "oct.", "nov.", "dec.", "shri.", "smt."
    }

    # Sentence boundary regex (handles English . ? ! and Hindi Purna Viram ।)
    # Followed by whitespace, quote, or end of string
    SENTENCE_SPLIT_REGEX = re.compile(r"([.!?।]+[\s\"'\)\]]+)")

    # Secondary split on long clauses if sentence exceeds word limit
    CLAUSE_SPLIT_REGEX = re.compile(r"([,;:\—\-]\s+)")

    def __init__(self, min_first_chunk_words: int = 3, max_chunk_words: int = 24):
        self.min_first_chunk_words = min_first_chunk_words
        self.max_chunk_words = max_chunk_words
        self.buffer = ""
        self.is_first_chunk = True

    def reset(self):
        self.buffer = ""
        self.is_first_chunk = True

    def _is_abbreviation(self, text_segment: str) -> bool:
        """Check if the text segment ends with a known abbreviation."""
        words = text_segment.strip().lower().split()
        if not words:
            return False
        last_word = words[-1]
        if last_word in self.ABBREVIATIONS:
            return True
        # Check decimal numbers e.g. "4.5"
        if re.search(r"\d+\.$", last_word):
            return True
        return False

    def add_token(self, token: str) -> list[str]:
        """Add a token to the buffer and return any ready sentence chunks."""
        self.buffer += token
        ready_chunks: list[str] = []
        search_pos = 0

        while True:
            # First check for regular sentence boundaries
            match = self.SENTENCE_SPLIT_REGEX.search(self.buffer, pos=search_pos)
            if match:
                boundary_end = match.end()
                candidate = self.buffer[:boundary_end]

                # Verify this boundary isn't part of an abbreviation
                if self._is_abbreviation(candidate):
                    # It's an abbreviation, search for the next boundary after this point
                    search_pos = boundary_end
                    continue

                clean_chunk = candidate.strip()
                self.buffer = self.buffer[boundary_end:]
                search_pos = 0

                if clean_chunk:
                    ready_chunks.append(clean_chunk)
                    self.is_first_chunk = False
            else:
                # If buffer is getting very long without a period, split on clause (comma, colon)
                words = self.buffer.split()
                target_limit = self.min_first_chunk_words if self.is_first_chunk else self.max_chunk_words
                
                if len(words) >= target_limit:
                    clause_match = self.CLAUSE_SPLIT_REGEX.search(self.buffer)
                    if clause_match:
                        boundary_end = clause_match.end()
                        candidate = self.buffer[:boundary_end].strip()
                        self.buffer = self.buffer[boundary_end:]
                        search_pos = 0
                        if candidate:
                            ready_chunks.append(candidate)
                            self.is_first_chunk = False
                            continue
                break

        return ready_chunks

    def flush(self) -> list[str]:
        """Flush any remaining buffered text when LLM generation finishes."""
        remaining = self.buffer.strip()
        self.buffer = ""
        self.is_first_chunk = True
        if remaining:
            return [remaining]
        return []

    async def chunk_stream(self, token_stream: AsyncGenerator[str, None]) -> AsyncGenerator[str, None]:
        """Async generator taking a token stream and yielding sentence chunks immediately."""
        self.reset()
        async for token in token_stream:
            chunks = self.add_token(token)
            for chunk in chunks:
                yield chunk
        for chunk in self.flush():
            yield chunk

# SentenceChunker streaming mode

# Abbreviation regex fix
