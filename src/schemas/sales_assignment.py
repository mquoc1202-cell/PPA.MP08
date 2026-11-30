from typing import Literal, Optional
from pydantic import BaseModel, Field

ChannelLiteral = Literal["PHONE", "EMAIL", "MEETING", "OTHER"]


class AssignRequestPayload(BaseModel):
    """
    Input payload for assigning or reassigning a ServiceRequest to an ACTIVE SAL user.
    Cites data-model.md AssignRequestPayload.assignee_user_id, .version, .reason.
    """

    assignee_user_id: int = Field(..., ge=1)
    version: int = Field(..., ge=1)
    reason: Optional[str] = Field(default=None, max_length=500)


class CommunicationLogCreate(BaseModel):
    """
    Input payload for appending an immutable customer communication log entry (SAL-03).
    Cites data-model.md CommunicationLogCreate.contact_channel, .content,
    .actual_contact_at, .next_action, .next_follow_up_at.
    """

    contact_channel: ChannelLiteral = "PHONE"
    content: str = Field(..., min_length=3, max_length=2000)
    actual_contact_at: Optional[str] = Field(default=None, max_length=50)
    next_action: Optional[str] = Field(default=None, max_length=500)
    next_follow_up_at: Optional[str] = Field(default=None, max_length=50)


class CommunicationAmendmentCreate(BaseModel):
    """
    Input payload for appending an immutable amendment linked to an original communication entry.
    Cites data-model.md CommunicationAmendmentCreate.contact_channel, .content,
    .amendment_reason, .actual_contact_at, .next_action, .next_follow_up_at.
    """

    contact_channel: ChannelLiteral = "OTHER"
    content: str = Field(..., min_length=3, max_length=2000)
    amendment_reason: str = Field(..., min_length=3, max_length=500)
    actual_contact_at: Optional[str] = Field(default=None, max_length=50)
    next_action: Optional[str] = Field(default=None, max_length=500)
    next_follow_up_at: Optional[str] = Field(default=None, max_length=50)


class SalesAssigneeOption(BaseModel):
    """Cites data-model.md SalesAssigneeOption."""

    id: int
    username: str
    full_name: str


class CommunicationLogItem(BaseModel):
    """Cites data-model.md CommunicationLogItem."""

    id: int
    entry_type: str
    parent_log_id: Optional[int] = None
    contact_channel: str
    content: str
    actual_contact_at_display: str
    recorded_at_display: str
    next_action: Optional[str] = None
    next_follow_up_at_display: Optional[str] = None
    amendment_reason: Optional[str] = None
    actor_username: str


class AssignmentLogItem(BaseModel):
    """Cites data-model.md AssignmentLogItem."""

    id: int
    action: str
    previous_assignee_username: Optional[str] = None
    new_assignee_username: str
    reason: Optional[str] = None
    actor_username: str
    created_at_display: str
