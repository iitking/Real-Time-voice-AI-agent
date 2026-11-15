"""Appointment scheduling and calendar tools.
"""

import uuid
from datetime import datetime, timedelta
from pydantic import BaseModel, Field
from src.agent.tools.registry import tool_registry


# In-memory storage for appointments
_APPOINTMENTS_DB: list[dict] = [
    {
        "id": "BK-1001",
        "patient_name": "Rohan Mehta",
        "phone": "+919876543210",
        "doctor": "Dr. Sharma",
        "date": "tomorrow",
        "time_slot": "10:00 AM",
        "service": "General Consultation",
        "status": "confirmed"
    }
]

_AVAILABLE_SLOTS = [
    "10:00 AM", "11:30 AM", "02:00 PM", "03:30 PM", "04:30 PM"
]


class CheckAvailabilityArgs(BaseModel):
    date: str = Field(description="Target date, e.g. 'tomorrow', '2026-11-12', 'Friday'")
    service: str = Field(default="General Consultation", description="Requested department or doctor")


class BookAppointmentArgs(BaseModel):
    patient_name: str = Field(description="Full name of the patient")
    phone: str = Field(default="+1000000000", description="Contact phone number")
    date: str = Field(description="Date for the booking, e.g. 'tomorrow', 'Friday'")
    time_slot: str = Field(description="Specific time slot chosen by user, e.g. '03:30 PM'")
    service: str = Field(default="General Consultation", description="Type of consultation")


class CancelAppointmentArgs(BaseModel):
    booking_id: str = Field(description="Appointment confirmation booking ID, e.g. 'BK-1001'")


@tool_registry.register(
    name="check_availability",
    description="Check available appointment slots for a doctor or service on a specific date.",
    parameters_model=CheckAvailabilityArgs
)
async def check_availability(date: str, service: str = "General Consultation") -> dict:
    """Check open slots."""
    # Find already booked slots on that date
    booked_slots = {
        apt["time_slot"] for apt in _APPOINTMENTS_DB
        if apt["date"].lower() == date.lower() and apt["status"] == "confirmed"
    }
    open_slots = [s for s in _AVAILABLE_SLOTS if s not in booked_slots]

    return {
        "date": date,
        "service": service,
        "available_slots": open_slots if open_slots else ["04:30 PM"],
        "spoken_summary": f"On {date}, we have open appointment slots with Dr. Sharma at {', '.join(open_slots[:3])}."
    }


@tool_registry.register(
    name="book_appointment",
    description="Confirm and schedule a doctor appointment for the patient.",
    parameters_model=BookAppointmentArgs
)
async def book_appointment(
    patient_name: str,
    date: str,
    time_slot: str,
    phone: str = "+1000000000",
    service: str = "General Consultation"
) -> dict:
    """Book an appointment."""
    booking_id = f"BK-{uuid.uuid4().hex[:4].upper()}"
    new_apt = {
        "id": booking_id,
        "patient_name": patient_name,
        "phone": phone,
        "doctor": "Dr. Sharma",
        "date": date,
        "time_slot": time_slot,
        "service": service,
        "status": "confirmed",
        "created_at": datetime.now().isoformat()
    }
    _APPOINTMENTS_DB.append(new_apt)

    return {
        "status": "confirmed",
        "booking_id": booking_id,
        "patient_name": patient_name,
        "date": date,
        "time_slot": time_slot,
        "spoken_confirmation": f"Your appointment is confirmed with Dr. Sharma for {date} at {time_slot}. Your booking ID is {booking_id}."
    }


@tool_registry.register(
    name="cancel_appointment",
    description="Cancel an existing appointment using booking ID.",
    parameters_model=CancelAppointmentArgs
)
async def cancel_appointment(booking_id: str) -> dict:
    """Cancel appointment."""
    for apt in _APPOINTMENTS_DB:
        if apt["id"].upper() == booking_id.upper():
            apt["status"] = "cancelled"
            return {
                "success": True,
                "booking_id": booking_id,
                "message": f"Appointment {booking_id} has been cancelled."
            }
    return {"success": False, "error": f"Booking ID '{booking_id}' not found."}


def get_all_appointments() -> list[dict]:
    """Retrieve all appointments for dashboard display."""
    return list(_APPOINTMENTS_DB)

# Calendar conflict resolution
