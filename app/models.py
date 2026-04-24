from datetime import datetime

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base

try:
    from sqlalchemy import JSON
except ImportError:
    from sqlalchemy.dialects.sqlite import JSON  # type: ignore


class Lead(Base):
    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False, index=True)
    company = Column(String, nullable=False)
    property_address = Column(String)
    city = Column(String, nullable=False)
    state = Column(String, nullable=False)
    country = Column(String, default="US")
    created_at = Column(DateTime, default=datetime.utcnow)
    # pending → enriched | failed
    status = Column(String, default="pending", index=True)

    enrichment = relationship("EnrichmentResult", back_populates="lead", uselist=False)


class EnrichmentResult(Base):
    __tablename__ = "enrichment_results"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), unique=True)

    # Raw API payloads stored as JSON
    census_data = Column(JSON)
    fred_data = Column(JSON)
    news_data = Column(JSON)
    wikipedia_data = Column(JSON)

    # Scoring outputs
    lead_score = Column(Float)
    score_breakdown = Column(JSON)
    score_tier = Column(String, index=True)  # hot | warm | cool | cold

    # SDR outputs
    draft_email = Column(Text)
    sales_insights = Column(JSON)

    enriched_at = Column(DateTime, default=datetime.utcnow)

    lead = relationship("Lead", back_populates="enrichment")
