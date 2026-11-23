"""Unit tests for tools, calendar booking, CRM, and RAG knowledge base."""

import pytest
from src.agent.tools.calendar import check_availability, book_appointment, cancel_appointment, get_all_appointments
from src.agent.tools.crm import lookup_customer
from src.agent.rag import search_knowledge_base, kb_rag


@pytest.mark.asyncio
async def test_calendar_flow():
    # 1. Check availability
    avail = await check_availability("tomorrow", "Cardiology")
    assert len(avail["available_slots"]) > 0
    slot = avail["available_slots"][0]

    # 2. Book appointment
    booking = await book_appointment(
        patient_name="Pooja Sharma",
        phone="+919999988888",
        date="tomorrow",
        time_slot=slot,
        service="Cardiology"
    )
    assert booking["status"] == "confirmed"
    booking_id = booking["booking_id"]
    assert booking_id.startswith("BK-")

    # 3. Verify in all appointments
    all_apts = get_all_appointments()
    assert any(a["id"] == booking_id for a in all_apts)

    # 4. Cancel appointment
    cancelled = await cancel_appointment(booking_id)
    assert cancelled["success"] is True


@pytest.mark.asyncio
async def test_crm_lookup():
    res = await lookup_customer("+919876543210")
    assert res["found"] is True
    assert res["patient"]["name"] == "Rohan Mehta"

    res_unknown = await lookup_customer("+19990000000")
    assert res_unknown["found"] is False


@pytest.mark.asyncio
async def test_rag_knowledge_base():
    fee_query = await search_knowledge_base("how much does a consultation cost?")
    assert fee_query["found"] is True
    assert "fifty" in fee_query["spoken_answer"].lower()

    hours_query = await search_knowledge_base("what time do you close on saturday?")
    assert hours_query["found"] is True
    assert "7" in hours_query["spoken_answer"]

# Tools test coverage v2
