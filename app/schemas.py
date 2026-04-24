from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class LeadCreate(BaseModel):
    name: str
    email: str
    company: str
    property_address: Optional[str] = None
    city: str
    state: str
    country: str = "US"


class LeadResponse(BaseModel):
    id: int
    name: str
    email: str
    company: str
    property_address: Optional[str]
    city: str
    state: str
    country: str
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class EnrichmentResponse(BaseModel):
    id: int
    lead_id: int
    lead_score: Optional[float]
    score_tier: Optional[str]
    score_breakdown: Optional[Any]
    draft_email: Optional[str]
    sales_insights: Optional[Any]
    census_data: Optional[Any]
    fred_data: Optional[Any]
    news_data: Optional[Any]
    wikipedia_data: Optional[Any]
    enriched_at: datetime

    class Config:
        from_attributes = True


class LeadWithEnrichment(LeadResponse):
    enrichment: Optional[EnrichmentResponse] = None

    class Config:
        from_attributes = True


class StatsResponse(BaseModel):
    total_leads: int
    by_status: dict
    by_tier: dict
