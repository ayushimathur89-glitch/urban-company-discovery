"""FastAPI backend for Urban Company AI-Powered Customer Discovery Engine."""

from contextlib import asynccontextmanager
import csv
import io
import json
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session, defer

from .config import settings
from .database import SessionLocal, get_db, init_db
from .models import (
    CompanyContextDoc,
    DataSource,
    FeedbackAnalysis,
    FeedbackRecord,
    FeedbackThemeLink,
    IngestionLog,
    Opportunity,
    ThemeCluster,
)
from .services.ai_pipeline import analyze_records
from .services.bias_engine import compute_bias_and_evidence_report
from .services.clustering import discover_and_cluster_themes
from .services.discovery import generate_deep_discovery_report
from .services.ingestion import (
    _refresh_source_counts,
    _store_records,
    ensure_sources_registered,
    import_tabular_or_json,
    register_and_scrape_custom_url,
    sync_source,
)
from .services.opportunity_engine import generate_opportunities
from .services.research_assistant import answer_research_question
from .services.validation_engine import (
    compute_qa_metrics,
    submit_feedback_review,
    submit_theme_or_opportunity_review,
)

scheduler = BackgroundScheduler()


def _scheduled_incremental_refresh():
    db = SessionLocal()
    try:
        sources = db.query(DataSource).filter(DataSource.is_enabled == True).all()  # noqa: E712
        for src in sources:
            if src.ingestion_method != "manual":
                sync_source(db, src)
        analyze_records(db, is_synthetic=False, limit=12000)
        discover_and_cluster_themes(db, is_synthetic=False)
        generate_opportunities(db, is_synthetic=False)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        ensure_sources_registered(db)
        # Keep only real-time data: remove any legacy synthetic demo records if present
        syn_ids = [r[0] for r in db.query(FeedbackRecord.id).filter(FeedbackRecord.is_synthetic == True).all()]  # noqa: E712
        if syn_ids:
            db.query(FeedbackThemeLink).filter(FeedbackThemeLink.feedback_id.in_(syn_ids)).delete(synchronize_session=False)
            db.query(FeedbackAnalysis).filter(FeedbackAnalysis.feedback_id.in_(syn_ids)).delete(synchronize_session=False)
            db.query(FeedbackRecord).filter(FeedbackRecord.id.in_(syn_ids)).delete(synchronize_session=False)
        db.query(ThemeCluster).filter(ThemeCluster.data_mode == "synthetic").delete(synchronize_session=False)
        db.query(Opportunity).filter(Opportunity.data_mode == "synthetic").delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()

    scheduler.add_job(_scheduled_incremental_refresh, "interval", minutes=settings.SYNC_INTERVAL_MINUTES, id="incremental_sync", replace_existing=True)
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title=settings.APP_NAME, version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _is_synthetic_mode(mode: str) -> bool:
    if mode != "real":
        raise HTTPException(status_code=400, detail="Only real-time data mode ('real') is enabled.")
    return False


class CustomUrlScrapePayload(BaseModel):
    url: str
    platform_label: Optional[str] = None
    source_name: Optional[str] = None


class OpenAIKeyPayload(BaseModel):
    api_key: str
    model: Optional[str] = None


class ManualRecordPayload(BaseModel):
    source_slug: str = "manual-uploads"
    platform: Optional[str] = None
    author: str = "Manual Entry"
    title: str = ""
    text: str
    rating: Optional[float] = None
    source_url: Optional[str] = None
    published_at: Optional[str] = None
    city: Optional[str] = None


class PipelineRunPayload(BaseModel):
    mode: str = "real"
    reanalyze: bool = False


class FeedbackReviewPayload(BaseModel):
    action: str  # approve, edit, reclassify, reject
    reviewer: str = "Product Researcher"
    notes: str = ""
    updates: Dict[str, Any] = {}


class EntityReviewPayload(BaseModel):
    action: str
    reviewer: str = "Product Researcher"
    notes: str = ""


class AssistantQueryPayload(BaseModel):
    question: str
    mode: str = "real"


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    real_total = db.query(FeedbackRecord).filter(FeedbackRecord.is_synthetic == False).count()  # noqa: E712
    real_unique = db.query(FeedbackRecord).filter(FeedbackRecord.is_synthetic == False, FeedbackRecord.is_duplicate == False).count()  # noqa: E712
    return {
        "status": "ok",
        "openai_configured": settings.has_openai(),
        "openai_model": settings.OPENAI_MODEL,
        "real_records_total": real_total,
        "real_records_unique": real_unique,
    }


@app.post("/api/settings/openai-key")
def set_openai_key(payload: OpenAIKeyPayload):
    settings.OPENAI_API_KEY = payload.api_key.strip()
    if payload.model:
        settings.OPENAI_MODEL = payload.model.strip()
    return {"openai_configured": settings.has_openai(), "model": settings.OPENAI_MODEL}


@app.get("/api/overview")
def get_overview(mode: str = Query("real"), db: Session = Depends(get_db)):
    is_syn = _is_synthetic_mode(mode)
    data_mode = "synthetic" if is_syn else "real"

    total_collected = db.query(FeedbackRecord).filter(FeedbackRecord.is_synthetic == is_syn).count()
    rows = (
        db.query(FeedbackRecord, FeedbackAnalysis)
        .outerjoin(FeedbackAnalysis, FeedbackAnalysis.feedback_id == FeedbackRecord.id)
        .options(defer(FeedbackAnalysis.embedding_json))
        .filter(FeedbackRecord.is_synthetic == is_syn, FeedbackRecord.is_duplicate == False)  # noqa: E712
        .all()
    )
    unique_count = len(rows)
    analyzed_rows = [(r, a) for r, a in rows if a is not None]

    sentiment_dist = {"Positive": 0, "Negative": 0, "Neutral": 0, "Mixed": 0}
    for _, a in analyzed_rows:
        sentiment_dist[a.sentiment] = sentiment_dist.get(a.sentiment, 0) + 1

    sources_active = len({r.platform for r, _ in rows})
    total_sources_registered = db.query(DataSource).count()
    synced_sources = db.query(DataSource).filter(DataSource.status == "synced").count()
    restricted_sources = db.query(DataSource).filter(DataSource.status == "restricted").count()

    latest_sync = (
        db.query(DataSource.last_sync_at)
        .filter(DataSource.last_sync_at.isnot(None))
        .order_by(DataSource.last_sync_at.desc())
        .first()
    )

    themes = (
        db.query(ThemeCluster)
        .filter(ThemeCluster.data_mode == data_mode)
        .order_by(ThemeCluster.mention_count.desc())
        .all()
    )
    emerging_themes = [t for t in themes if t.is_emerging or t.trend_direction == "increasing"][:5]

    opps = (
        db.query(Opportunity)
        .filter(Opportunity.data_mode == data_mode)
        .order_by(Opportunity.overall_score.desc())
        .limit(5)
        .all()
    )

    discovery = generate_deep_discovery_report(db, is_synthetic=is_syn)
    ctx_doc = db.query(CompanyContextDoc).filter(CompanyContextDoc.status == "synced").first()

    return {
        "data_mode": data_mode,
        "total_feedback_collected": total_collected,
        "unique_feedback_records": unique_count,
        "duplicates_removed": total_collected - unique_count,
        "analyzed_records": len(analyzed_rows),
        "sources_with_data": sources_active,
        "total_sources_registered": total_sources_registered,
        "synced_sources_count": synced_sources,
        "restricted_sources_count": restricted_sources,
        "data_freshness": latest_sync[0].isoformat() if latest_sync and latest_sync[0] else None,
        "sentiment_distribution": sentiment_dist,
        "top_pain_points": [
            {
                "id": t.id,
                "name": t.name,
                "mentions": t.mention_count,
                "pct": t.pct_of_analyzed,
                "confidence": t.confidence_level,
                "single_source": t.single_source_flag,
            }
            for t in themes[:6]
        ],
        "top_retention_drivers": (discovery.get("retention_vs_churn") or {}).get("top_retention_drivers", [])[:6],
        "emerging_themes": [
            {
                "id": t.id,
                "name": t.name,
                "mentions": t.mention_count,
                "trend": t.trend_direction,
                "is_emerging": t.is_emerging,
            }
            for t in emerging_themes
        ],
        "highest_priority_opportunities": [
            {
                "id": o.id,
                "title": o.title,
                "overall_score": o.overall_score,
                "confidence_level": o.confidence_level,
                "supporting_count": len(o.supporting_feedback_ids_json or []),
                "expected_impact": o.expected_90d_repeat_impact,
            }
            for o in opps
        ],
        "company_context_status": ctx_doc.status if ctx_doc else "pending",
    }


@app.get("/api/sources")
def list_sources(db: Session = Depends(get_db)):
    sources = db.query(DataSource).order_by(DataSource.id.asc()).all()
    logs = db.query(IngestionLog).order_by(IngestionLog.started_at.desc()).limit(30).all()
    return {
        "sources": [
            {
                "id": s.id,
                "slug": s.slug,
                "name": s.name,
                "platform": s.platform,
                "source_group": s.source_group,
                "url": s.url,
                "ingestion_method": s.ingestion_method,
                "status": s.status,
                "status_message": s.status_message,
                "error_log": s.error_log,
                "record_count": s.record_count,
                "unique_record_count": s.unique_record_count,
                "last_sync_at": s.last_sync_at.isoformat() if s.last_sync_at else None,
                "last_attempted_at": s.last_attempted_at.isoformat() if s.last_attempted_at else None,
                "next_scheduled_sync_at": s.next_scheduled_sync_at.isoformat() if s.next_scheduled_sync_at else None,
                "notes": s.notes,
            }
            for s in sources
        ],
        "recent_logs": [
            {
                "id": l.id,
                "source_id": l.source_id,
                "status": l.status,
                "records_fetched": l.records_fetched,
                "records_new": l.records_new,
                "duplicates_found": l.duplicates_found,
                "error_message": l.error_message,
                "started_at": l.started_at.isoformat() if l.started_at else None,
                "finished_at": l.finished_at.isoformat() if l.finished_at else None,
            }
            for l in logs
        ],
    }


_sync_lock = threading.Lock()
_sync_state: Dict[str, Any] = {
    "status": "idle",  # idle | running | analyzing | complete | error
    "index": 0,
    "total": 0,
    "currently_visiting": None,
    "total_new_unique": 0,
    "ai_processed": 0,
    "themes_count": 0,
    "opportunities_count": 0,
    "events": [],
    "error": None,
}


def _run_background_sync(source_group: str = "", source_id: Optional[int] = None) -> None:
    db = SessionLocal()
    try:
        q = db.query(DataSource).filter(DataSource.is_enabled == True)  # noqa: E712
        if source_id is not None:
            q = q.filter(DataSource.id == source_id)
        elif source_group:
            q = q.filter(DataSource.source_group == source_group)
        snapshots = [
            {"id": s.id, "slug": s.slug, "name": s.name, "source_group": s.source_group, "url": s.url}
            for s in q.order_by(DataSource.id.asc()).all()
            if s.ingestion_method != "manual"
        ]
        with _sync_lock:
            _sync_state.update(
                {
                    "status": "running",
                    "index": 0,
                    "total": len(snapshots),
                    "currently_visiting": None,
                    "total_new_unique": 0,
                    "ai_processed": 0,
                    "events": [],
                    "error": None,
                }
            )

        total_new = 0
        for idx, s_info in enumerate(snapshots, start=1):
            with _sync_lock:
                _sync_state["index"] = idx
                _sync_state["currently_visiting"] = f"{s_info['name']} ({s_info['url']})"

            src_obj = db.query(DataSource).filter(DataSource.id == s_info["id"]).first()
            if not src_obj:
                continue
            res = sync_source(db, src_obj)
            total_new += res.get("new", 0)
            ev = {
                "source_id": s_info["id"],
                "slug": s_info["slug"],
                "name": s_info["name"],
                "source_group": s_info["source_group"],
                "url": s_info["url"],
                **res,
            }
            with _sync_lock:
                _sync_state["total_new_unique"] = total_new
                _sync_state["events"] = [ev] + _sync_state["events"][:29]

        with _sync_lock:
            _sync_state["status"] = "analyzing"
            _sync_state["currently_visiting"] = "Running AI classification, theme clustering, and opportunity discovery..."

        ai_res = analyze_records(db, is_synthetic=False, limit=12000)
        themes = discover_and_cluster_themes(db, is_synthetic=False)
        opps = generate_opportunities(db, is_synthetic=False)

        with _sync_lock:
            _sync_state.update(
                {
                    "status": "complete",
                    "currently_visiting": None,
                    "ai_processed": ai_res.get("processed", 0),
                    "themes_count": len(themes),
                    "opportunities_count": len(opps),
                }
            )
    except Exception as exc:
        with _sync_lock:
            _sync_state["status"] = "error"
            _sync_state["currently_visiting"] = None
            _sync_state["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        db.close()


@app.post("/api/sources/sync-start")
def start_background_sync(
    source_group: str = Query(""),
    source_id: Optional[int] = Query(None),
):
    """Non-blocking live scrape trigger (returns immediately; UI polls /api/sources/sync-status)."""
    with _sync_lock:
        if _sync_state["status"] in ("running", "analyzing"):
            return dict(_sync_state)
        _sync_state["status"] = "running"
        _sync_state["error"] = None
        _sync_state["currently_visiting"] = "Initializing live scrape..."
    t = threading.Thread(target=_run_background_sync, args=(source_group, source_id), daemon=True)
    t.start()
    return dict(_sync_state)


@app.get("/api/sources/sync-status")
def get_background_sync_status():
    with _sync_lock:
        return dict(_sync_state)


@app.post("/api/sources/{source_id}/sync")
def sync_single_source(source_id: int, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    res = sync_source(db, source)
    ai_res = {"processed": 0}
    if res.get("new", 0) > 0:
        ai_res = analyze_records(db, is_synthetic=False, limit=12000)
        discover_and_cluster_themes(db, is_synthetic=False)
        generate_opportunities(db, is_synthetic=False)
    return {"source_slug": source.slug, "sync_result": res, "ai_analysis": ai_res}


@app.post("/api/sources/sync-all")
def sync_all_sources(db: Session = Depends(get_db)):
    sources = db.query(DataSource).filter(DataSource.is_enabled == True).order_by(DataSource.id.asc()).all()  # noqa: E712
    results = []
    total_new = 0
    for src in sources:
        if src.ingestion_method == "manual":
            continue
        r = sync_source(db, src)
        total_new += r.get("new", 0)
        results.append({"slug": src.slug, "name": src.name, **r})

    ai_res = analyze_records(db, is_synthetic=False, limit=12000)
    discover_and_cluster_themes(db, is_synthetic=False)
    generate_opportunities(db, is_synthetic=False)
    return {"sources_processed": len(results), "total_new_unique": total_new, "results": results, "ai_analysis": ai_res}


@app.get("/api/sources/sync-stream")
def sync_sources_stream(
    source_group: str = Query(""),
    source_id: Optional[int] = Query(None),
):
    """Real-time Server-Sent Events stream visiting backend source URLs live."""
    def event_gen():
        db = SessionLocal()
        try:
            q = db.query(DataSource).filter(DataSource.is_enabled == True)  # noqa: E712
            if source_id is not None:
                q = q.filter(DataSource.id == source_id)
            elif source_group:
                q = q.filter(DataSource.source_group == source_group)
            source_snapshots = [
                {
                    "id": s.id,
                    "slug": s.slug,
                    "name": s.name,
                    "source_group": s.source_group,
                    "url": s.url,
                }
                for s in q.order_by(DataSource.id.asc()).all()
                if s.ingestion_method != "manual"
            ]

            total = len(source_snapshots)
            total_new = 0
            for idx, s_info in enumerate(source_snapshots, start=1):
                visiting_payload = {
                    "event": "visiting",
                    "index": idx,
                    "total": total,
                    "source_id": s_info["id"],
                    "slug": s_info["slug"],
                    "name": s_info["name"],
                    "source_group": s_info["source_group"],
                    "url": s_info["url"],
                }
                yield f"data: {json.dumps(visiting_payload)}\n\n"

                src_obj = db.query(DataSource).filter(DataSource.id == s_info["id"]).first()
                if not src_obj:
                    continue
                res = sync_source(db, src_obj)
                total_new += res.get("new", 0)
                done_payload = {
                    "event": "source_done",
                    "index": idx,
                    "total": total,
                    "source_id": s_info["id"],
                    "slug": s_info["slug"],
                    "name": s_info["name"],
                    "source_group": s_info["source_group"],
                    "url": s_info["url"],
                    **res,
                }
                yield f"data: {json.dumps(done_payload)}\n\n"

            yield f"data: {json.dumps({'event': 'analyzing', 'message': 'Running AI classification, clustering, and opportunity discovery on scraped records...'})}\n\n"
            ai_res = analyze_records(db, is_synthetic=False, limit=12000)
            themes = discover_and_cluster_themes(db, is_synthetic=False)
            opps = generate_opportunities(db, is_synthetic=False)
            complete_payload = {
                "event": "complete",
                "sources_processed": total,
                "total_new_unique": total_new,
                "ai_processed": ai_res.get("processed", 0),
                "themes_count": len(themes),
                "opportunities_count": len(opps),
            }
            yield f"data: {json.dumps(complete_payload)}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'event': 'error', 'message': f'{type(exc).__name__}: {exc}'})}\n\n"
        finally:
            db.close()

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/sources/scrape-url")
def scrape_custom_url(payload: CustomUrlScrapePayload, db: Session = Depends(get_db)):
    try:
        out = register_and_scrape_custom_url(
            db,
            url=payload.url,
            platform_label=payload.platform_label,
            source_name=payload.source_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    ai_res = {"processed": 0}
    if out["sync_result"].get("new", 0) > 0:
        ai_res = analyze_records(db, is_synthetic=False, limit=200)
        discover_and_cluster_themes(db, is_synthetic=False)
        generate_opportunities(db, is_synthetic=False)
    return {**out, "ai_analysis": ai_res}


@app.get("/api/import/sample-csv")
def download_sample_csv():
    sample_rows = [
        {
            "text": "Booked AC foam jet cleaning in Bengaluru. Technician was punctual, but charged Rs 2200 extra for gas top-up without upfront rate card. Next time I may call my local technician.",
            "platform": "Facebook",
            "author": "Ananya R.",
            "rating": "2",
            "title": "AC service hidden add-on charge",
            "source_url": "https://www.facebook.com/groups/1311741998900567/posts/8746711272070232/",
            "published_at": "2026-11-18",
            "city": "Bengaluru",
            "service_category": "AC & Appliance Repair",
        },
        {
            "text": "Used Urban Company Salon at Home three times in 60 days in Mumbai. Hygiene and punctuality are great; wish I could one-tap rebook the exact same beautician.",
            "platform": "LinkedIn",
            "author": "Meera K.",
            "rating": "4",
            "title": "Consistent salon experience, need same-pro rebooking",
            "source_url": "https://www.linkedin.com/posts/manas-deep-6bab0820_urbancompany-customerexperience-serviceindustry-activity-7418289354009346048-a2wy",
            "published_at": "2026-11-24",
            "city": "Mumbai",
            "service_category": "Salon & Beauty",
        },
        {
            "text": "Bathroom deep cleaning slot cancelled 1 hour before arrival and chatbot did not allow speaking to human support for refund.",
            "platform": "Trustpilot",
            "author": "Vikram S.",
            "rating": "1",
            "title": "Last-minute cancellation & bot refund loop",
            "source_url": "https://www.trustpilot.com/review/www.urbancompany.com",
            "published_at": "2026-11-29",
            "city": "",
            "service_category": "Home Cleaning & Pest Control",
        },
    ]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(sample_rows[0].keys()))
    writer.writeheader()
    writer.writerows(sample_rows)
    return StreamingResponse(
        io.BytesIO(buf.getvalue().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=sample_urban_company_reviews.csv"},
    )


@app.post("/api/import/file")
async def import_file(
    file: UploadFile = File(...),
    source_slug: str = Form("manual-uploads"),
    platform_override: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    content = await file.read()
    try:
        res = import_tabular_or_json(
            db,
            filename=file.filename or "upload.csv",
            content=content,
            source_slug=source_slug,
            platform_override=platform_override or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    ai_res = analyze_records(db, is_synthetic=False, limit=300)
    discover_and_cluster_themes(db, is_synthetic=False)
    generate_opportunities(db, is_synthetic=False)
    return {"import_result": res, "ai_analysis": ai_res}


@app.post("/api/import/manual-record")
def import_manual_record(payload: ManualRecordPayload, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.slug == payload.source_slug).first()
    if not source:
        source = db.query(DataSource).filter(DataSource.slug == "manual-uploads").first()
    new_cnt, dup_cnt, new_ids = _store_records(
        db,
        source=source,
        raw_items=[
            {
                "external_id": f"manual_{hash(payload.text) % 10000000}",
                "platform": payload.platform or (source.platform if source else "Manual Import"),
                "source_url": payload.source_url or (source.url if source else "local://manual-import"),
                "author": payload.author,
                "title": payload.title,
                "text": payload.text,
                "rating": payload.rating,
                "published_at": payload.published_at,
                "city": payload.city,
            }
        ],
        is_synthetic=False,
    )
    if source:
        _refresh_source_counts(db, source)
        source.status = "synced"
        source.status_message = "Manual customer feedback imported."
        db.commit()

    ai_res = analyze_records(db, is_synthetic=False, limit=50)
    discover_and_cluster_themes(db, is_synthetic=False)
    generate_opportunities(db, is_synthetic=False)
    return {"new_unique": new_cnt, "duplicates": dup_cnt, "new_ids": new_ids, "ai_analysis": ai_res}


@app.post("/api/pipeline/run")
def run_pipeline(payload: PipelineRunPayload, db: Session = Depends(get_db)):
    is_syn = _is_synthetic_mode(payload.mode)
    ai_res = analyze_records(db, is_synthetic=is_syn, limit=12000, reanalyze=payload.reanalyze)
    themes = discover_and_cluster_themes(db, is_synthetic=is_syn)
    opps = generate_opportunities(db, is_synthetic=is_syn)
    return {
        "mode": payload.mode,
        "ai_analysis": ai_res,
        "themes_discovered": len(themes),
        "opportunities_scored": len(opps),
    }


@app.get("/api/feedback")
def list_feedback(
    mode: str = Query("real"),
    search: str = Query(""),
    context: str = Query(""),
    platform: str = Query(""),
    source_id: Optional[int] = Query(None),
    source_group: str = Query(""),
    sentiment: str = Query(""),
    category: str = Query(""),
    journey_stage: str = Query(""),
    repurchase: str = Query(""),
    include_duplicates: bool = Query(False),
    limit: int = Query(150, le=10000),
    db: Session = Depends(get_db),
):
    is_syn = _is_synthetic_mode(mode)
    q = (
        db.query(FeedbackRecord, FeedbackAnalysis, DataSource)
        .outerjoin(FeedbackAnalysis, FeedbackAnalysis.feedback_id == FeedbackRecord.id)
        .outerjoin(DataSource, DataSource.id == FeedbackRecord.source_id)
        .options(defer(FeedbackAnalysis.embedding_json))
        .filter(FeedbackRecord.is_synthetic == is_syn)
    )
    if not include_duplicates:
        q = q.filter(FeedbackRecord.is_duplicate == False)  # noqa: E712
    if platform:
        q = q.filter(FeedbackRecord.platform == platform)
    if source_id is not None:
        q = q.filter(FeedbackRecord.source_id == source_id)
    if source_group:
        q = q.filter(DataSource.source_group == source_group)
    if sentiment:
        q = q.filter(FeedbackAnalysis.sentiment == sentiment)
    if category:
        q = q.filter(FeedbackAnalysis.service_category == category)
    if repurchase:
        q = q.filter(FeedbackAnalysis.repurchase_intention == repurchase)

    q = q.order_by(FeedbackRecord.id.desc())
    if not search.strip() and not context.strip() and not journey_stage:
        q = q.limit(limit)
    rows = q.all()

    results = []
    search_l = search.strip().lower()
    ctx_l = context.strip().lower()
    ctx_terms = [t for t in ctx_l.split() if len(t) >= 2] if ctx_l else []

    for rec, analysis, src in rows:
        hay = (
            f"{rec.title} {rec.cleaned_text} {rec.platform} {rec.author} "
            f"{analysis.pain_point if analysis else ''} "
            f"{analysis.primary_issue_or_motivation if analysis else ''} "
            f"{analysis.customer_expectation if analysis else ''} "
            f"{analysis.service_category if analysis else ''} "
            f"{' '.join(analysis.unmet_needs_json or []) if analysis else ''} "
            f"{' '.join(analysis.journey_stages_json or []) if analysis else ''}"
        ).lower()

        if search_l and search_l not in hay:
            continue
        if ctx_terms and not any(t in hay for t in ctx_terms):
            continue
        if journey_stage and analysis:
            if journey_stage not in (analysis.journey_stages_json or []):
                continue
        ctx_score = sum(1 for t in ctx_terms if t in hay) if ctx_terms else 0
        results.append(
            {
                "id": rec.id,
                "source_id": rec.source_id,
                "source_name": src.name if src else rec.platform,
                "source_group": src.source_group if src else "Manual",
                "platform": rec.platform,
                "source_url": rec.source_url,
                "author": rec.author,
                "title": rec.title,
                "original_text": rec.original_text,
                "cleaned_text": rec.cleaned_text,
                "rating": rec.rating,
                "city": rec.city or "Unknown",
                "published_at": rec.published_at.isoformat() if rec.published_at else None,
                "collected_at": rec.collected_at.isoformat() if rec.collected_at else None,
                "is_duplicate": rec.is_duplicate,
                "duplicate_of_id": rec.duplicate_of_id,
                "is_synthetic": rec.is_synthetic,
                "context_score": ctx_score,
                "analysis": (
                    {
                        "sentiment": analysis.sentiment,
                        "customer_intent": analysis.customer_intent,
                        "service_category": analysis.service_category,
                        "journey_stages": analysis.journey_stages_json or [],
                        "primary_issue_or_motivation": analysis.primary_issue_or_motivation,
                        "customer_expectation": analysis.customer_expectation,
                        "pain_point": analysis.pain_point,
                        "root_cause": analysis.root_cause,
                        "root_cause_supported": analysis.root_cause_supported,
                        "root_cause_evidence_quote": analysis.root_cause_evidence_quote,
                        "competitor_or_alternative": analysis.competitor_or_alternative,
                        "repurchase_intention": analysis.repurchase_intention,
                        "churn_signals": analysis.churn_signals_json or [],
                        "retention_drivers": analysis.retention_drivers_json or [],
                        "unmet_needs": analysis.unmet_needs_json or [],
                        "emotional_state": analysis.emotional_state,
                        "experience_type": analysis.experience_type,
                        "customer_type": analysis.customer_type,
                        "price_sensitivity": analysis.price_sensitivity,
                        "confidence_score": analysis.confidence_score,
                        "ai_model_used": analysis.ai_model_used,
                        "human_review_status": analysis.human_review_status,
                        "human_reviewer_notes": analysis.human_reviewer_notes,
                    }
                    if analysis
                    else None
                ),
            }
        )

    if ctx_terms:
        results.sort(key=lambda r: r["context_score"], reverse=True)
    return {"count": min(len(results), limit), "total_matched": len(results), "items": results[:limit]}


@app.get("/api/themes")
def list_themes(mode: str = Query("real"), db: Session = Depends(get_db)):
    _is_synthetic_mode(mode)
    themes = (
        db.query(ThemeCluster)
        .filter(ThemeCluster.data_mode == mode)
        .order_by(ThemeCluster.mention_count.desc())
        .all()
    )
    return {
        "themes": [
            {
                "id": t.id,
                "name": t.name,
                "description": t.description,
                "is_seed_hypothesis": t.is_seed_hypothesis,
                "is_emerging": t.is_emerging,
                "trend_direction": t.trend_direction,
                "mention_count": t.mention_count,
                "unique_customer_count": t.unique_customer_count,
                "pct_of_analyzed": t.pct_of_analyzed,
                "confidence_score": t.confidence_score,
                "confidence_level": t.confidence_level,
                "single_source_flag": t.single_source_flag,
                "sentiment_distribution": t.sentiment_distribution_json or {},
                "source_distribution": t.source_distribution_json or {},
                "category_distribution": t.category_distribution_json or {},
                "sub_themes": t.sub_themes_json or [],
                "root_cause_patterns": t.root_cause_patterns_json or [],
                "contradictory_examples": t.contradictory_examples_json or [],
                "representative_quotes": t.representative_quotes_json or [],
                "trend_over_time": t.trend_over_time_json or [],
                "human_review_status": t.human_review_status,
                "human_reviewer_notes": t.human_reviewer_notes,
            }
            for t in themes
        ]
    }


@app.get("/api/themes/{theme_id}/feedback")
def get_theme_feedback(theme_id: int, db: Session = Depends(get_db)):
    theme = db.query(ThemeCluster).filter(ThemeCluster.id == theme_id).first()
    if not theme:
        raise HTTPException(status_code=404, detail="Theme not found")
    links = (
        db.query(FeedbackThemeLink, FeedbackRecord, FeedbackAnalysis)
        .join(FeedbackRecord, FeedbackRecord.id == FeedbackThemeLink.feedback_id)
        .outerjoin(FeedbackAnalysis, FeedbackAnalysis.feedback_id == FeedbackRecord.id)
        .filter(FeedbackThemeLink.theme_id == theme_id)
        .order_by(FeedbackThemeLink.similarity_score.desc())
        .all()
    )
    return {
        "theme_id": theme.id,
        "theme_name": theme.name,
        "records": [
            {
                "feedback_id": rec.id,
                "platform": rec.platform,
                "author": rec.author,
                "rating": rec.rating,
                "source_url": rec.source_url,
                "text": rec.cleaned_text,
                "similarity_score": lnk.similarity_score,
                "sentiment": analysis.sentiment if analysis else "Unknown",
                "service_category": analysis.service_category if analysis else "Unknown",
                "journey_stages": analysis.journey_stages_json if analysis else [],
            }
            for lnk, rec, analysis in links
        ],
    }


@app.get("/api/discovery")
def get_discovery(mode: str = Query("real"), db: Session = Depends(get_db)):
    is_syn = _is_synthetic_mode(mode)
    return generate_deep_discovery_report(db, is_synthetic=is_syn)


@app.get("/api/opportunities")
def list_opportunities(mode: str = Query("real"), db: Session = Depends(get_db)):
    _is_synthetic_mode(mode)
    opps = (
        db.query(Opportunity)
        .filter(Opportunity.data_mode == mode)
        .order_by(Opportunity.overall_score.desc())
        .all()
    )
    return {
        "scoring_weights": {
            "customer_pain_intensity": "25%",
            "90_day_repeat_booking_influence": "30%",
            "evidence_strength": "20%",
            "frequency_across_independent_records": "15%",
            "feasibility": "10%",
        },
        "opportunities": [
            {
                "id": o.id,
                "title": o.title,
                "customer_problem": o.customer_problem,
                "target_segment": o.target_segment,
                "supporting_evidence_summary": o.supporting_evidence_summary,
                "supporting_feedback_ids": o.supporting_feedback_ids_json or [],
                "quotations": o.quotations_json or [],
                "current_workaround": o.current_workaround,
                "unmet_need": o.unmet_need,
                "proposed_intervention": o.proposed_intervention,
                "expected_90d_repeat_impact": o.expected_90d_repeat_impact,
                "confidence_level": o.confidence_level,
                "confidence_score": o.confidence_score,
                "is_hypothesis": o.is_hypothesis,
                "research_gaps": o.research_gaps_json or [],
                "validation_experiment": o.validation_experiment,
                "success_metric": o.success_metric,
                "scores": {
                    "pain_intensity": o.pain_intensity_score,
                    "repeat_influence": o.repeat_influence_score,
                    "evidence_strength": o.evidence_strength_score,
                    "frequency": o.frequency_score,
                    "feasibility": o.feasibility_score,
                    "overall": o.overall_score,
                },
                "status": o.status,
                "human_review_status": o.human_review_status,
                "human_reviewer_notes": o.human_reviewer_notes,
            }
            for o in opps
        ],
    }


@app.get("/api/bias")
def get_bias_report(mode: str = Query("real"), db: Session = Depends(get_db)):
    is_syn = _is_synthetic_mode(mode)
    return compute_bias_and_evidence_report(db, is_synthetic=is_syn)


@app.get("/api/validation")
def get_validation_metrics(mode: str = Query("real"), db: Session = Depends(get_db)):
    is_syn = _is_synthetic_mode(mode)
    return compute_qa_metrics(db, is_synthetic=is_syn)


@app.post("/api/validation/feedback/{feedback_id}")
def review_feedback(feedback_id: int, payload: FeedbackReviewPayload, db: Session = Depends(get_db)):
    try:
        updated = submit_feedback_review(
            db,
            feedback_id=feedback_id,
            action=payload.action,
            reviewer=payload.reviewer,
            updates=payload.updates,
            notes=payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "ok", "feedback_id": feedback_id, "human_review_status": updated.human_review_status}


@app.post("/api/validation/{entity_type}/{entity_id}")
def review_entity(entity_type: str, entity_id: int, payload: EntityReviewPayload, db: Session = Depends(get_db)):
    try:
        res = submit_theme_or_opportunity_review(
            db,
            entity_type=entity_type,
            entity_id=entity_id,
            action=payload.action,
            notes=payload.notes,
            reviewer=payload.reviewer,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return res


@app.post("/api/assistant/ask")
def ask_assistant(payload: AssistantQueryPayload, db: Session = Depends(get_db)):
    is_syn = _is_synthetic_mode(payload.mode)
    return answer_research_question(db, question=payload.question, is_synthetic=is_syn)


@app.get("/api/company-context")
def get_company_context(db: Session = Depends(get_db)):
    docs = db.query(CompanyContextDoc).all()
    return {
        "documents": [
            {
                "id": d.id,
                "title": d.title,
                "source_url": d.source_url,
                "status": d.status,
                "fetched_at": d.fetched_at.isoformat() if d.fetched_at else None,
                "service_categories": d.service_categories_json or [],
                "strategic_priorities": d.strategic_priorities_json or [],
                "excerpt": (d.extracted_text or "")[:2500],
            }
            for d in docs
        ]
    }


@app.get("/api/export")
def export_results(
    mode: str = Query("real"),
    format: str = Query("csv"),
    db: Session = Depends(get_db),
):
    is_syn = _is_synthetic_mode(mode)
    rows = (
        db.query(FeedbackRecord, FeedbackAnalysis)
        .outerjoin(FeedbackAnalysis, FeedbackAnalysis.feedback_id == FeedbackRecord.id)
        .options(defer(FeedbackAnalysis.embedding_json))
        .filter(FeedbackRecord.is_synthetic == is_syn)
        .order_by(FeedbackRecord.id.asc())
        .all()
    )

    export_rows = []
    for rec, a in rows:
        export_rows.append(
            {
                "id": rec.id,
                "data_mode": "synthetic_demo" if rec.is_synthetic else "real",
                "platform": rec.platform,
                "source_url": rec.source_url,
                "author": rec.author,
                "rating": rec.rating,
                "city": rec.city or "Unknown",
                "published_at": rec.published_at.isoformat() if rec.published_at else "",
                "is_duplicate": rec.is_duplicate,
                "original_text": rec.original_text,
                "sentiment": a.sentiment if a else "",
                "service_category": a.service_category if a else "",
                "journey_stages": ", ".join(a.journey_stages_json or []) if a else "",
                "primary_issue_or_motivation": a.primary_issue_or_motivation if a else "",
                "customer_expectation": a.customer_expectation if a else "",
                "pain_point": a.pain_point if a else "",
                "root_cause": a.root_cause if a else "",
                "competitor_or_alternative": a.competitor_or_alternative if a else "",
                "repurchase_intention": a.repurchase_intention if a else "",
                "unmet_needs": " | ".join(a.unmet_needs_json or []) if a else "",
                "emotional_state": a.emotional_state if a else "",
                "human_review_status": a.human_review_status if a else "",
            }
        )

    if format == "json":
        payload = json.dumps(export_rows, indent=2)
        return StreamingResponse(
            io.BytesIO(payload.encode("utf-8")),
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename=urban_company_discovery_{mode}.json"},
        )

    output = io.StringIO()
    if export_rows:
        writer = csv.DictWriter(output, fieldnames=list(export_rows[0].keys()))
        writer.writeheader()
        writer.writerows(export_rows)
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=urban_company_discovery_{mode}.csv"},
    )


FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API route not found")
        target = FRONTEND_DIST / full_path
        if full_path and target.is_file():
            return FileResponse(str(target))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
