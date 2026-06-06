from pydantic import BaseModel, Field
from typing import Optional, List
from uuid import UUID
from datetime import datetime


class LeadCreate(BaseModel):
    campaign_id: UUID
    full_name: str = Field(..., min_length=1, max_length=255)
    title: Optional[str] = None
    company_name: Optional[str] = None
    email: Optional[str] = None
    linkedin_url: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    industry: Optional[str] = None
    source: Optional[str] = None


class LeadResponse(BaseModel):
    id: UUID
    campaign_id: UUID
    full_name: str
    title: Optional[str] = None
    company_name: Optional[str] = None
    company_info: Optional[str] = None
    email: Optional[str] = None
    linkedin_url: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    industry: Optional[str] = None
    icp_score: Optional[float] = None
    research_summary: Optional[str] = None
    signals: Optional[list] = None
    status: str
    source: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class LeadDetail(LeadResponse):
    raw_data: Optional[dict] = None
