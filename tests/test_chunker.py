"""Unit tests for the Sentence Chunker."""

import pytest
from src.pipeline.chunker import SentenceChunker


def test_chunker_basic_sentences():
    chunker = SentenceChunker()
    tokens = ["Good", " morning! ", "How ", "can ", "I ", "help ", "you ", "today?"]
    chunks = []
    for t in tokens:
        chunks.extend(chunker.add_token(t))
    chunks.extend(chunker.flush())

    assert len(chunks) == 2
    assert chunks[0] == "Good morning!"
    assert chunks[1] == "How can I help you today?"


def test_chunker_hindi_purna_viram():
    chunker = SentenceChunker()
    tokens = ["Aapka ", "swagat ", "hai। ", "Aap ", "kaise ", "hain?"]
    chunks = []
    for t in tokens:
        chunks.extend(chunker.add_token(t))
    chunks.extend(chunker.flush())

    assert len(chunks) == 2
    assert "Aapka swagat hai।" in chunks[0]
    assert "Aap kaise hain?" in chunks[1]


def test_chunker_abbreviation_preservation():
    chunker = SentenceChunker()
    # Should NOT split on "Dr." or "p.m." or "3.5"
    text = "Please meet Dr. Sharma at 3.5 p.m. tomorrow. He will examine you."
    chunks = []
    for word in text.split(" "):
        chunks.extend(chunker.add_token(word + " "))
    chunks.extend(chunker.flush())

    assert len(chunks) == 2
    assert "Dr. Sharma at 3.5 p.m. tomorrow." in chunks[0]
    assert "He will examine you." in chunks[1]

# Hindi purna-viram edge case
