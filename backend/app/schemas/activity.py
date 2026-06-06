from pydantic import BaseModel
from typing import Optional
from uuid import UUID
from datetime import datetime


class ActivityResponse(BaseModel):
    id: UUID
    campaign_id: Optional[UUID] = None
    lead_id: Optional[UUID] = None
    agent_name: str
    action: str
    details: Optional[dict] = None
    created_at: datetime

    model_config = {"from_attributes": True}
