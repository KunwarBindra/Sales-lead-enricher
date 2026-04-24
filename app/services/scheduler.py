"""
APScheduler — daily 9 AM job that processes all pending leads.

The scheduler is started/stopped via FastAPI lifespan events in main.py.
A manual trigger endpoint is also available: POST /scheduler/run-now
"""

import asyncio
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import settings

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler(timezone=settings.scheduler_timezone)


async def _process_pending_leads() -> None:
    """Enrich all leads whose status is 'pending'."""
    from app.database import SessionLocal
    from app.models import EnrichmentResult, Lead
    from app.services.enrichment_pipeline import enrich_lead

    db = SessionLocal()
    try:
        pending = db.query(Lead).filter(Lead.status == "pending").all()
        logger.info("Scheduler: found %d pending lead(s) to process", len(pending))

        for lead in pending:
            lead_data = {
                "name": lead.name,
                "email": lead.email,
                "company": lead.company,
                "property_address": lead.property_address or "",
                "city": lead.city,
                "state": lead.state,
                "country": lead.country,
            }
            try:
                result = await enrich_lead(lead_data)
                sr = result["score_result"]

                enrichment = EnrichmentResult(
                    lead_id=lead.id,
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
                lead.status = "enriched"
                db.commit()

                logger.info(
                    "Enriched lead #%d (%s) — score %s (%s)",
                    lead.id, lead.name, sr["score"], sr["tier"],
                )
            except Exception as exc:
                logger.error("Failed to enrich lead #%d: %s", lead.id, exc)
                lead.status = "failed"
                db.commit()
    finally:
        db.close()


def start_scheduler() -> None:
    scheduler.add_job(
        _process_pending_leads,
        CronTrigger(hour=9, minute=0),
        id="daily_lead_enrichment",
        replace_existing=True,
    )
    scheduler.start()
    logger.info(
        "Scheduler started — pending leads processed daily at 09:00 %s",
        settings.scheduler_timezone,
    )


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")


async def trigger_now() -> int:
    """Manually kick off a processing run; returns number of leads processed."""
    from app.database import SessionLocal
    from app.models import Lead

    db = SessionLocal()
    try:
        count = db.query(Lead).filter(Lead.status == "pending").count()
    finally:
        db.close()

    asyncio.create_task(_process_pending_leads())
    return count
