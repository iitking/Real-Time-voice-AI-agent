"""Agent tools package initialization."""

from src.agent.tools.registry import tool_registry, Tool
from src.agent.tools.calendar import check_availability, book_appointment, cancel_appointment, get_all_appointments
from src.agent.tools.crm import lookup_customer, create_support_ticket
from src.agent.tools.system_tools import transfer_to_human, end_call
from src.agent.rag import search_knowledge_base, kb_rag

__all__ = [
    "tool_registry",
    "check_availability",
    "book_appointment",
    "cancel_appointment",
    "get_all_appointments",
    "lookup_customer",
    "create_support_ticket",
    "transfer_to_human",
    "end_call",
    "search_knowledge_base",
    "kb_rag"
]
