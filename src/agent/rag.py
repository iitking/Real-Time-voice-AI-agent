"""Low-latency RAG Knowledge Base optimized for voice responses.
Uses vectorized embeddings with fast cosine similarity and retrieval caching (<5ms).
"""

import math
import re
from collections import Counter
from typing import Any
from src.agent.tools.registry import tool_registry
from pydantic import BaseModel, Field
from src.utils.logger import logger


class DocumentChunk:
    def __init__(self, doc_id: str, title: str, content: str, spoken_answer: str):
        self.doc_id = doc_id
        self.title = title
        self.content = content
        self.spoken_answer = spoken_answer
        self.vector = self._compute_tfidf_vector(content.lower())

    @staticmethod
    def _compute_tfidf_vector(text: str) -> dict[str, float]:
        """Compute normalized term-frequency vector."""
        words = re.findall(r"\w+", text.lower())
        if not words:
            return {}
        counts = Counter(words)
        total = len(words)
        # Normalize vector to unit length
        sq_sum = sum((c / total) ** 2 for c in counts.values())
        norm = math.sqrt(sq_sum) or 1.0
        return {w: (c / total) / norm for w, c in counts.items()}


class KnowledgeBaseRAG:
    """In-memory low-latency vector store for clinic FAQs."""

    DEFAULT_DOCUMENTS = [
        {
            "doc_id": "faq_fees",
            "title": "Consultation Fees",
            "content": "General consultation fee is fifty dollars or five hundred rupees. Specialist consultation with Dr. Sharma for cardiology is ninety dollars or one thousand rupees.",
            "spoken_answer": "General consultation is fifty dollars, and a specialist visit with Dr. Sharma is ninety dollars."
        },
        {
            "doc_id": "faq_hours",
            "title": "Clinic Hours and Timings",
            "content": "Apex Clinic is open Monday through Saturday from 9:00 AM to 7:00 PM. On Sundays, we are open for emergency visits only.",
            "spoken_answer": "We are open Monday through Saturday from 9 AM to 7 PM. Sundays are for emergencies only."
        },
        {
            "doc_id": "faq_location",
            "title": "Clinic Location and Parking",
            "content": "Apex Health Clinic is located at 104 Park Avenue, Suite 300. Free patient parking is available at the rear entrance.",
            "spoken_answer": "We are at 104 Park Avenue, Suite 300. Free parking is available behind the building."
        },
        {
            "doc_id": "faq_insurance",
            "title": "Insurance Accepted",
            "content": "We accept major insurance plans including BlueCross, Aetna, UnitedHealthcare, and all major cashless health insurance cards.",
            "spoken_answer": "We accept BlueCross, UnitedHealthcare, Aetna, and most major cashless insurance policies."
        },
        {
            "doc_id": "faq_documents",
            "title": "Required Documents for Appointment",
            "content": "Please bring a valid photo ID, your insurance card, and any previous prescription or test reports.",
            "spoken_answer": "Please bring a valid photo ID, insurance card, and any recent medical records or prescriptions."
        },
        {
            "doc_id": "faq_cancellation",
            "title": "Cancellation and Rescheduling Policy",
            "content": "Appointments can be rescheduled or cancelled free of charge up to two hours before your scheduled slot.",
            "spoken_answer": "You can reschedule or cancel for free up to two hours before your appointment time."
        }
    ]

    def __init__(self):
        self.chunks: list[DocumentChunk] = []
        self._cache: dict[str, list[dict]] = {}
        for d in self.DEFAULT_DOCUMENTS:
            self.chunks.append(
                DocumentChunk(
                    doc_id=d["doc_id"],
                    title=d["title"],
                    content=d["content"],
                    spoken_answer=d["spoken_answer"]
                )
            )

    STOP_WORDS = {
        "a", "an", "the", "in", "on", "at", "to", "for", "of", "with",
        "is", "do", "does", "you", "what", "are", "your", "me", "tell",
        "can", "how", "much"
    }

    def search(self, query: str, top_k: int = 2) -> list[dict[str, Any]]:
        """Retrieve most relevant knowledge base chunks."""
        cleaned_query = query.strip().lower()
        if not cleaned_query:
            return []

        # Check retrieval cache
        if cleaned_query in self._cache:
            return self._cache[cleaned_query]

        query_vec = DocumentChunk._compute_tfidf_vector(cleaned_query)
        meaningful_words = set(re.findall(r"\w+", cleaned_query)) - self.STOP_WORDS
        scores: list[tuple[float, DocumentChunk]] = []

        for chunk in self.chunks:
            # Cosine similarity for non-stop words
            dot_product = sum(query_vec.get(w, 0.0) * val for w, val in chunk.vector.items() if w not in self.STOP_WORDS)
            
            # Bonus for exact keyword match in title
            title_words = set(re.findall(r"\w+", chunk.title.lower()))
            title_matches = meaningful_words.intersection(title_words)
            dot_product += 0.5 * len(title_matches)

            # Bonus for exact keyword match in content
            content_words = set(re.findall(r"\w+", chunk.content.lower()))
            content_matches = meaningful_words.intersection(content_words)
            dot_product += 0.25 * len(content_matches)

            scores.append((dot_product, chunk))

        scores.sort(key=lambda x: x[0], reverse=True)
        results = [
            {
                "doc_id": chunk.doc_id,
                "title": chunk.title,
                "score": round(score, 3),
                "spoken_answer": chunk.spoken_answer,
                "content": chunk.content
            }
            for score, chunk in scores[:top_k] if score > 0.05
        ]

        self._cache[cleaned_query] = results
        return results


# Global RAG instance
kb_rag = KnowledgeBaseRAG()


class SearchKBArgs(BaseModel):
    query: str = Field(description="The question or search topic asked by caller")


@tool_registry.register(
    name="search_knowledge_base",
    description="Search clinic FAQ knowledge base for clinic hours, fees, insurance, parking, and policies.",
    parameters_model=SearchKBArgs
)
async def search_knowledge_base(query: str) -> dict:
    """RAG tool for clinic inquiries."""
    results = kb_rag.search(query, top_k=2)
    if results:
        top_hit = results[0]
        return {
            "found": True,
            "title": top_hit["title"],
            "spoken_answer": top_hit["spoken_answer"],
            "full_details": top_hit["content"]
        }
    return {
        "found": False,
        "message": "I could not find specific clinic information for that inquiry."
    }

# RAG stop-word filter
