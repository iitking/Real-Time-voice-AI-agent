"""System control tools for human handoff and call termination.
"""

from pydantic import BaseModel, Field
from src.agent.tools.registry import tool_registry


class TransferToHumanArgs(BaseModel):
    reason: str = Field(description="Reason for escalating call to human representative")


class EndCallArgs(BaseModel):
    reason: str = Field(default="Conversation completed", description="Reason for ending call")


@tool_registry.register(
    name="transfer_to_human",
    description="Transfer the call to a human receptionist, doctor, or emergency desk.",
    parameters_model=TransferToHumanArgs
)
async def transfer_to_human(reason: str) -> dict:
    """Escalate to human."""
    return {
        "action": "transfer_call",
        "reason": reason,
        "transfer_target": "Front Desk Reception",
        "spoken_announcement": "Please hold while I connect you directly to our front desk team."
    }


@tool_registry.register(
    name="end_call",
    description="Gracefully terminate the phone or voice call when conversation has concluded.",
    parameters_model=EndCallArgs
)
async def end_call(reason: str = "Conversation completed") -> dict:
    """Hang up the call."""
    return {
        "action": "hang_up",
        "reason": reason,
        "spoken_goodbye": "Thank you for contacting Apex Health Clinic. Have a great day! Goodbye."
    }

# System tools v2
