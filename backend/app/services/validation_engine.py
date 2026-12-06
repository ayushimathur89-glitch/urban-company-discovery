"""Insight Validation & Quality Assurance Engine."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session, defer

from ..models import (
    FeedbackAnalysis,
    FeedbackRecord,
    Opportunity,
    ThemeCluster,
    ValidationAudit,
)


def compute_qa_metrics(db: Session, is_synthetic: bool = False) -> Dict[str, Any]:
    """Compute real QA metrics; NEVER fabricate validation accuracy if no human reviews exist."""
    data_mode = "synthetic" if is_synthetic else "real"

    all_records = db.query(FeedbackRecord).filter(FeedbackRecord.is_synthetic == is_synthetic).all()
    total_records = len(all_records)
    dup_records = sum(1 for r in all_records if r.is_duplicate)
    unique_records = total_records - dup_records

    analyzed_rows = (
        db.query(FeedbackRecord, FeedbackAnalysis)
        .join(FeedbackAnalysis, FeedbackAnalysis.feedback_id == FeedbackRecord.id)
        .options(defer(FeedbackAnalysis.embedding_json))
        .filter(FeedbackRecord.is_synthetic == is_synthetic)
        .all()
    )

    # Human-reviewed sample accuracy
    reviewed = [a for _, a in analyzed_rows if a.human_review_status in ("approved", "edited", "rejected")]
    approved_exact = sum(1 for a in reviewed if a.human_review_status == "approved")
    human_accuracy_pct: Optional[float] = (
        round(approved_exact / len(reviewed) * 100, 1) if len(reviewed) > 0 else None
    )

    # Source attribution completeness (every record has non-empty source_url and platform)
    attributed = sum(1 for r in all_records if r.source_url and r.platform and r.original_text)
    attribution_pct = round(attributed / total_records * 100, 1) if total_records else 0.0

    # Unsupported inference check: root causes without evidence or inferred demographics
    unsupported_rc = sum(
        1 for _, a in analyzed_rows
        if a.root_cause and a.root_cause != "Insufficient evidence in text" and not a.root_cause_supported
    )
    unsupported_rate = round(unsupported_rc / len(analyzed_rows) * 100, 1) if analyzed_rows else 0.0

    # Duplicate detection rate
    dup_rate = round(dup_records / total_records * 100, 1) if total_records else 0.0

    # Theme clustering consistency: % of themes with multi-source backing & >=2 mentions
    themes = db.query(ThemeCluster).filter(ThemeCluster.data_mode == data_mode).all()
    consistent_themes = sum(1 for t in themes if t.mention_count >= 2 and not t.single_source_flag)
    theme_consistency_pct = round(consistent_themes / len(themes) * 100, 1) if themes else None

    # Citation coverage on opportunities
    opps = db.query(Opportunity).filter(Opportunity.data_mode == data_mode).all()
    cited_opps = sum(1 for o in opps if (o.quotations_json or []) and (o.supporting_feedback_ids_json or []))
    citation_coverage_pct = round(cited_opps / len(opps) * 100, 1) if opps else None

    audits = db.query(ValidationAudit).order_by(ValidationAudit.created_at.desc()).limit(25).all()

    return {
        "data_mode": data_mode,
        "total_records": total_records,
        "unique_records": unique_records,
        "duplicate_records": dup_records,
        "analyzed_count": len(analyzed_rows),
        "human_reviewed_count": len(reviewed),
        "classification_accuracy_pct": human_accuracy_pct,
        "classification_accuracy_note": (
            f"Measured across {len(reviewed)} human-reviewed samples ({approved_exact} approved unchanged)."
            if reviewed
            else "Not yet measured — 0 human-reviewed samples exist. Review items below to establish accuracy."
        ),
        "theme_clustering_consistency_pct": theme_consistency_pct,
        "duplicate_detection_rate_pct": dup_rate,
        "source_attribution_completeness_pct": attribution_pct,
        "unsupported_inference_rate_pct": unsupported_rate,
        "citation_coverage_pct": citation_coverage_pct,
        "recent_audits": [
            {
                "id": a.id,
                "entity_type": a.entity_type,
                "entity_id": a.entity_id,
                "reviewer": a.reviewer,
                "action": a.action,
                "notes": a.notes,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in audits
        ],
    }


def submit_feedback_review(
    db: Session,
    feedback_id: int,
    action: str,
    reviewer: str = "Product Researcher",
    updates: Optional[Dict[str, Any]] = None,
    notes: str = "",
) -> FeedbackAnalysis:
    """Approve, edit, reject, or reclassify an AI analysis record with audit logging."""
    analysis = db.query(FeedbackAnalysis).filter(FeedbackAnalysis.feedback_id == feedback_id).first()
    if not analysis:
        raise ValueError(f"Analysis not found for feedback_id={feedback_id}")

    original = {
        "sentiment": analysis.sentiment,
        "service_category": analysis.service_category,
        "journey_stages": analysis.journey_stages_json,
        "repurchase_intention": analysis.repurchase_intention,
        "root_cause": analysis.root_cause,
        "pain_point": analysis.pain_point,
    }

    updates = updates or {}
    if action in ("edit", "reclassify"):
        if "sentiment" in updates and updates["sentiment"]:
            analysis.sentiment = updates["sentiment"]
        if "service_category" in updates and updates["service_category"]:
            analysis.service_category = updates["service_category"]
        if "journey_stages" in updates and isinstance(updates["journey_stages"], list):
            analysis.journey_stages_json = updates["journey_stages"]
        if "repurchase_intention" in updates and updates["repurchase_intention"]:
            analysis.repurchase_intention = updates["repurchase_intention"]
        if "root_cause" in updates:
            analysis.root_cause = updates["root_cause"]
            analysis.root_cause_supported = bool(updates.get("root_cause_supported", True))
        if "pain_point" in updates:
            analysis.pain_point = updates["pain_point"]
        analysis.human_review_status = "edited"
        analysis.classification_consistent = False
    elif action == "approve":
        analysis.human_review_status = "approved"
        analysis.classification_consistent = True
    elif action == "reject":
        analysis.human_review_status = "rejected"
        analysis.classification_consistent = False
    else:
        raise ValueError("action must be approve, edit, reclassify, or reject")

    analysis.human_reviewer_notes = notes
    analysis.human_reviewed_at = datetime.utcnow()

    audit = ValidationAudit(
        entity_type="feedback_analysis",
        entity_id=feedback_id,
        reviewer=reviewer,
        action=action,
        original_json=original,
        updated_json={
            "sentiment": analysis.sentiment,
            "service_category": analysis.service_category,
            "journey_stages": analysis.journey_stages_json,
            "repurchase_intention": analysis.repurchase_intention,
            "root_cause": analysis.root_cause,
            "pain_point": analysis.pain_point,
        },
        notes=notes,
    )
    db.add(audit)
    db.commit()
    db.refresh(analysis)
    return analysis


def submit_theme_or_opportunity_review(
    db: Session,
    entity_type: str,
    entity_id: int,
    action: str,
    notes: str = "",
    reviewer: str = "Product Researcher",
) -> Dict[str, Any]:
    if entity_type == "theme":
        obj = db.query(ThemeCluster).filter(ThemeCluster.id == entity_id).first()
    elif entity_type == "opportunity":
        obj = db.query(Opportunity).filter(Opportunity.id == entity_id).first()
    else:
        raise ValueError("entity_type must be theme or opportunity")

    if not obj:
        raise ValueError(f"{entity_type} {entity_id} not found")

    prev = obj.human_review_status
    obj.human_review_status = "approved" if action == "approve" else ("rejected" if action == "reject" else "edited")
    obj.human_reviewer_notes = notes
    db.add(
        ValidationAudit(
            entity_type=entity_type,
            entity_id=entity_id,
            reviewer=reviewer,
            action=action,
            original_json={"human_review_status": prev},
            updated_json={"human_review_status": obj.human_review_status},
            notes=notes,
        )
    )
    db.commit()
    return {"entity_type": entity_type, "entity_id": entity_id, "status": obj.human_review_status}
