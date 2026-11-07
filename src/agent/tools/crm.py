"""CRM and caller history lookup tools.
"""

from pydantic import BaseModel, Field
from src.agent.tools.registry import tool_registry

# Sample customer database
_PATIENTS_DB = {
    "+919876543210": {
        "name": "Rohan Mehta",
        "last_visit": "2026-10-15",
        "doctor": "Dr. Sharma",
        "notes": "Follow up on hypertension medication. Mild allergy to penicillin."
    },
    "+15551234567": {
        "name": "Sarah Connor",
        "last_visit": "2026-09-20",
        "doctor": "Dr. Patel",
        "notes": "Routine dental cleaning completed."
    }
}


class LookupCustomerArgs(BaseModel):
    phone: str = Field(description="Caller's phone number")


class CreateTicketArgs(BaseModel):
    patient_name: str = Field(description="Name of the patient")
    issue: str = Field(description="Description of the issue or inquiry")


@tool_registry.register(
    name="lookup_customer",
    description="Retrieve patient medical profile, past visits, and doctor notes by phone number.",
    parameters_model=LookupCustomerArgs
)
async def lookup_customer(phone: str) -> dict:
    """Look up patient profile."""
    # Strip spaces and dashes
    clean_phone = phone.replace(" ", "").replace("-", "")
    patient = _PATIENTS_DB.get(clean_phone)
    if patient:
        return {
            "found": True,
            "patient": patient,
            "spoken_summary": f"Welcome back, {patient['name']}. I see your last visit was with {patient['doctor']}."
        }
    return {
        "found": False,
        "message": "No previous record found for this phone number."
    }


@tool_registry.register(
    name="create_support_ticket",
    description="Create a clinic support ticket for billing, prescription refill, or records request.",
    parameters_model=CreateTicketArgs
)
async def create_support_ticket(patient_name: str, issue: str) -> dict:
    """Create inquiry ticket."""
    ticket_id = f"TICK-{hash(patient_name + issue) % 10000:04d}"
    return {
        "ticket_id": ticket_id,
        "patient_name": patient_name,
        "status": "logged",
        "spoken_confirmation": f"I have logged a request for {patient_name} with ticket ID {ticket_id}. Our team will contact you."
    }

# CRM tools v2
