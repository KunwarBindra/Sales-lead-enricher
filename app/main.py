"""
Sales Lead Enricher — FastAPI application entry point.

Endpoints:
  POST   /leads                  Create a lead & trigger background enrichment
  GET    /leads                  List leads (filter by status / tier)
  GET    /leads/{id}             Full lead + enrichment detail
  POST   /leads/{id}/enrich      Re-enrich an existing lead
  DELETE /leads/{id}             Delete a lead and its enrichment
  GET    /stats                  Dashboard counts by status and tier
  POST   /scheduler/run-now      Manually trigger the daily enrichment job
"""

import asyncio
import logging

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.database import Base, engine, get_db
from app.models import EnrichmentResult, Lead
from app.schemas import LeadCreate, LeadResponse, LeadWithEnrichment, StatsResponse
from app.services.enrichment_pipeline import enrich_lead
from app.services.scheduler import start_scheduler, stop_scheduler, trigger_now

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Sales Lead Enricher",
    description=(
        "Automatically enriches inbound leads with Census, FRED, News, and Wikipedia data, "
        "then generates a lead score, sales insights, and a personalized outreach email."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def _startup() -> None:
    start_scheduler()


@app.on_event("shutdown")
async def _shutdown() -> None:
    stop_scheduler()


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _enrich_and_save(lead_id: int, lead_data: dict) -> None:
    """Background task: run pipeline and persist results."""
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        result = await enrich_lead(lead_data)
        sr = result["score_result"]

        enrichment = EnrichmentResult(
            lead_id=lead_id,
            census_data=result["census_data"],
            fred_data=result["fred_data"],
            news_data=result["news_data"],
            wikipedia_data=result["wikipedia_data"],
            lead_score=sr["score"],
            score_breakdown=sr["breakdown"],
            score_tier=sr["tier"],
            draft_email=result["draft_email"],
            sales_insights=result["sales_insights"],
        )
        db.add(enrichment)

        lead = db.query(Lead).filter(Lead.id == lead_id).first()
        if lead:
            lead.status = "enriched"
        db.commit()
    except Exception as exc:
        logger.error("Enrichment failed for lead #%d: %s", lead_id, exc)
        lead = db.query(Lead).filter(Lead.id == lead_id).first()
        if lead:
            lead.status = "failed"
        db.commit()
    finally:
        db.close()


# ── Lead endpoints ────────────────────────────────────────────────────────────

@app.post("/leads", response_model=LeadResponse, status_code=201, tags=["Leads"])
async def create_lead(
    payload: LeadCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Add a new inbound lead.  Enrichment kicks off immediately in the background —
    poll GET /leads/{id} to see when status flips to 'enriched'.
    """
    lead = Lead(**payload.model_dump())
    db.add(lead)
    db.commit()
    db.refresh(lead)

    background_tasks.add_task(_enrich_and_save, lead.id, payload.model_dump())
    return lead


@app.get("/leads", response_model=list[LeadResponse], tags=["Leads"])
def list_leads(
    status: str | None = Query(None, description="Filter by status: pending | enriched | failed"),
    tier: str | None = Query(None, description="Filter by score tier: hot | warm | cool | cold"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, le=200),
    db: Session = Depends(get_db),
):
    """List leads with optional status / tier filtering."""
    query = db.query(Lead)
    if status:
        query = query.filter(Lead.status == status)
    if tier:
        query = query.join(EnrichmentResult).filter(EnrichmentResult.score_tier == tier)
    return query.order_by(Lead.created_at.desc()).offset(skip).limit(limit).all()


@app.get("/leads/{lead_id}", response_model=LeadWithEnrichment, tags=["Leads"])
def get_lead(lead_id: int, db: Session = Depends(get_db)):
    """Full detail view including all enrichment outputs."""
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return lead


@app.post("/leads/{lead_id}/enrich", tags=["Leads"])
async def re_enrich_lead(
    lead_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Force re-enrichment of an existing lead (overwrites previous results)."""
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    existing = db.query(EnrichmentResult).filter(EnrichmentResult.lead_id == lead_id).first()
    if existing:
        db.delete(existing)

    lead.status = "pending"
    db.commit()

    lead_data = {
        "name": lead.name,
        "email": lead.email,
        "company": lead.company,
        "property_address": lead.property_address or "",
        "city": lead.city,
        "state": lead.state,
        "country": lead.country,
    }
    background_tasks.add_task(_enrich_and_save, lead.id, lead_data)
    return {"message": "Re-enrichment started", "lead_id": lead_id}


@app.delete("/leads/{lead_id}", status_code=204, tags=["Leads"])
def delete_lead(lead_id: int, db: Session = Depends(get_db)):
    """Delete a lead and its enrichment record."""
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    enrichment = db.query(EnrichmentResult).filter(EnrichmentResult.lead_id == lead_id).first()
    if enrichment:
        db.delete(enrichment)
    db.delete(lead)
    db.commit()


# ── Stats & Scheduler ─────────────────────────────────────────────────────────

@app.get("/stats", response_model=StatsResponse, tags=["Dashboard"])
def get_stats(db: Session = Depends(get_db)):
    """Aggregate counts for the SDR dashboard."""
    total = db.query(Lead).count()
    by_status = {
        s: db.query(Lead).filter(Lead.status == s).count()
        for s in ("pending", "enriched", "failed")
    }
    by_tier = {
        t: db.query(EnrichmentResult).filter(EnrichmentResult.score_tier == t).count()
        for t in ("hot", "warm", "cool", "cold")
    }
    return StatsResponse(total_leads=total, by_status=by_status, by_tier=by_tier)


@app.post("/scheduler/run-now", tags=["Scheduler"])
async def run_scheduler_now():
    """
    Manually trigger the daily enrichment job without waiting for 9 AM.
    Useful for testing and for processing a batch of imported leads immediately.
    """
    count = await trigger_now()
    return {"message": f"Enrichment job triggered — {count} pending lead(s) queued"}


@app.get("/", tags=["Info"])
def root():
    return {
        "service": "Sales Lead Enricher",
        "version": "1.0.0",
        "docs": "/docs",
        "redoc": "/redoc",
    }
