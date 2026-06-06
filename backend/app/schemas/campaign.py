from pydantic import BaseModel, Field
from typing import Optional
from uuid import UUID
from datetime import datetime


class CampaignCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    icp_description: str = Field(..., min_length=10)
    settings: dict = Field(default_factory=dict)


class CampaignUpdate(BaseModel):
    name: Optional[str] = None
    icp_description: Optional[str] = None
    settings: Optional[dict] = None


class CampaignResponse(BaseModel):
    id: UUID
    name: str
    icp_description: str
    status: str
    settings: dict
    lead_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CampaignDetail(CampaignResponse):
    pass
