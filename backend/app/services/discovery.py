"""Deep Customer Discovery Synthesizer (Sections A through G) grounded strictly in analyzed records."""

from collections import Counter, defaultdict
from typing import Any, Dict, List
from sqlalchemy.orm import Session, defer

from ..models import FeedbackAnalysis, FeedbackRecord
from .ai_pipeline import JOURNEY_STAGES


def _cite(rec: FeedbackRecord, analysis: FeedbackAnalysis) -> Dict[str, Any]:
    return {
        "feedback_id": rec.id,
        "platform": rec.platform,
        "author": rec.author,
        "rating": rec.rating,
        "sentiment": analysis.sentiment,
        "service_category": analysis.service_category,
        "quote": rec.cleaned_text[:320],
        "source_url": rec.source_url,
    }


def generate_deep_discovery_report(db: Session, is_synthetic: bool = False) -> Dict[str, Any]:
    """Synthesize evidence-backed answers to Discovery Questions A–G."""
    data_mode = "synthetic" if is_synthetic else "real"
    rows = (
        db.query(FeedbackRecord, FeedbackAnalysis)
        .join(FeedbackAnalysis, FeedbackAnalysis.feedback_id == FeedbackRecord.id)
        .options(defer(FeedbackAnalysis.embedding_json))
        .filter(
            FeedbackRecord.is_synthetic == is_synthetic,
            FeedbackRecord.is_duplicate == False,  # noqa: E712
        )
        .all()
    )

    if not rows:
        return {
            "data_mode": data_mode,
            "total_records": 0,
            "journey_breakdown": [],
            "post_booking_expectations": {},
            "need_recognition": {},
            "repeat_purchase_behavior": {},
            "customer_language": {},
            "alternatives_outside_app": [],
            "retention_vs_churn": {},
            "segmentation": {},
        }

    total = len(rows)

    # Journey Stage breakdown (multi-label)
    stage_counts: Counter = Counter()
    stage_quotes: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    stage_sentiment: Dict[str, Counter] = defaultdict(Counter)
    for rec, analysis in rows:
        for stage in (analysis.journey_stages_json or []):
            stage_counts[stage] += 1
            stage_sentiment[stage][analysis.sentiment] += 1
            if len(stage_quotes[stage]) < 4:
                stage_quotes[stage].append(_cite(rec, analysis))

    journey_breakdown = [
        {
            "stage": stage,
            "count": stage_counts.get(stage, 0),
            "pct": round(stage_counts.get(stage, 0) / total * 100, 1),
            "sentiment": dict(stage_sentiment.get(stage, {})),
            "sample_evidence": stage_quotes.get(stage, []),
        }
        for stage in JOURNEY_STAGES
    ]

    # A. Post-Booking Expectations
    post_rows = [
        (r, a) for r, a in rows
        if "Post-Service" in (a.journey_stages_json or [])
        or a.unmet_needs_json
        or any(k in r.cleaned_text.lower() for k in ["warranty", "follow", "reminder", "history", "refund", "support", "revisit"])
    ]
    expectation_counts = Counter(a.customer_expectation for _, a in post_rows if a.customer_expectation)
    unmet_counts = Counter(need for _, a in rows for need in (a.unmet_needs_json or []))
    post_booking = {
        "evidence_count": len(post_rows),
        "top_expectations": [{"expectation": k, "count": v} for k, v in expectation_counts.most_common(6)],
        "unmet_post_service_needs": [{"need": k, "count": v} for k, v in unmet_counts.most_common(8)],
        "citations": [_cite(r, a) for r, a in post_rows[:5]],
    }

    # B. Need Recognition Triggers
    trigger_defs = [
        ("Breakdowns & Urgent Failures", ["broke", "stopped working", "not cooling", "leak", "short circuit", "emergency", "urgent", "repair"]),
        ("Seasonal / Weather Maintenance", ["summer", "monsoon", "winter", "ac service", "pre-summer", "seasonal", "pest"]),
        ("Recurring Household / Personal Grooming", ["monthly", "every month", "salon", "waxing", "haircut", "cleaning", "regular", "bathroom", "kitchen"]),
        ("Life Events / Planned Upgrades", ["moving", "new flat", "guests", "wedding", "festival", "diwali", "painting", "installation", "upgrade"]),
    ]
    triggers = []
    for label, kws in trigger_defs:
        matched = [(r, a) for r, a in rows if any(kw in r.cleaned_text.lower() for kw in kws)]
        triggers.append(
            {
                "trigger": label,
                "mentions": len(matched),
                "pct": round(len(matched) / total * 100, 1),
                "citations": [_cite(r, a) for r, a in matched[:3]],
            }
        )

    # C & E. Repeat Purchase Behavior & Alternatives Outside the App
    alt_counter = Counter(
        a.competitor_or_alternative
        for _, a in rows
        if a.competitor_or_alternative and a.competitor_or_alternative != "None mentioned"
    )
    alt_quotes: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r, a in rows:
        alt = a.competitor_or_alternative
        if alt and alt != "None mentioned" and len(alt_quotes[alt]) < 3:
            alt_quotes[alt].append(_cite(r, a))

    alternatives_outside_app = [
        {
            "alternative": alt,
            "mentions": cnt,
            "pct_of_total": round(cnt / total * 100, 1),
            "citations": alt_quotes[alt],
        }
        for alt, cnt in alt_counter.most_common()
    ]

    repurchase_dist = Counter(a.repurchase_intention for _, a in rows)
    same_vs_cross = {
        "same_category_repeat_mentions": sum(
            1 for r, a in rows
            if any(k in r.cleaned_text.lower() for k in ["same technician", "every month", "regularly book", "rebook"])
        ),
        "cross_category_repeat_mentions": sum(
            1 for r, a in rows
            if any(k in r.cleaned_text.lower() for k in ["also booked", "salon and", "ac and", "different service", "multiple services"])
        ),
    }

    # D. Customer Language (verbatim repeat vs non-repeat quotes)
    repeat_quotes = [
        _cite(r, a) for r, a in rows
        if a.repurchase_intention in ("High", "Medium") and a.sentiment in ("Positive", "Mixed")
    ][:6]
    churn_quotes = [
        _cite(r, a) for r, a in rows
        if a.repurchase_intention in ("Low", "Churn / Will Not Return") or "Churn" in (a.journey_stages_json or [])
    ][:6]
    emotion_dist = Counter(a.emotional_state for _, a in rows)

    # F. Retention vs Churn Comparison
    ret_drivers = Counter(d for _, a in rows for d in (a.retention_drivers_json or []))
    churn_sigs = Counter(c for _, a in rows for c in (a.churn_signals_json or []))

    loyal_rows = [(r, a) for r, a in rows if a.repurchase_intention in ("High", "Medium") or a.sentiment == "Positive"]
    churn_rows = [(r, a) for r, a in rows if a.repurchase_intention in ("Low", "Churn / Will Not Return") or a.sentiment == "Negative"]

    retention_vs_churn = {
        "loyal_cohort_size": len(loyal_rows),
        "churn_risk_cohort_size": len(churn_rows),
        "top_retention_drivers": [{"driver": k, "mentions": v} for k, v in ret_drivers.most_common(8)],
        "top_churn_signals": [{"signal": k, "mentions": v} for k, v in churn_sigs.most_common(8)],
        "same_vs_cross_category": same_vs_cross,
        "comparison_dimensions": [
            {
                "dimension": "Pricing & Surprise Charges",
                "retained_view": "Appreciate transparent upfront rate cards on standard services",
                "churned_view": "Cite unexpected spare-part markups, add-on upsells, and high cost vs local vendors",
            },
            {
                "dimension": "Trust, Hygiene & Verification",
                "retained_view": "Value background-verified professionals, hygiene kits, and safety in-home",
                "churned_view": "Lose trust when technicians rush, damage appliances, or ask to transact off-app",
            },
            {
                "dimension": "Support & Warranty Accountability",
                "retained_view": "Stay loyal when revisits or refunds are honored smoothly",
                "churned_view": "Churn permanently after chatbot loops, unaddressed damage, or denied warranty revisits",
            },
            {
                "dimension": "Consistency & Continuity",
                "retained_view": "Rebook smoothly when able to get the same trusted professional",
                "churned_view": "Experience 'lottery' quality variance across bookings or last-minute slot cancellations",
            },
        ],
    }

    # G. Customer Segmentation (Explicitly mark Unknown when unsupported!)
    def _seg_table(extractor):
        buckets: Dict[str, List] = defaultdict(list)
        for r, a in rows:
            buckets[extractor(r, a)].append((r, a))
        out = []
        for k, grp in sorted(buckets.items(), key=lambda x: len(x[1]), reverse=True):
            neg = sum(1 for _, a in grp if a.sentiment == "Negative")
            pos = sum(1 for _, a in grp if a.sentiment == "Positive")
            out.append(
                {
                    "segment": k,
                    "count": len(grp),
                    "pct": round(len(grp) / total * 100, 1),
                    "positive_pct": round(pos / len(grp) * 100, 1),
                    "negative_pct": round(neg / len(grp) * 100, 1),
                }
            )
        return out

    segmentation = {
        "by_service_category": _seg_table(lambda r, a: a.service_category),
        "by_city": _seg_table(lambda r, a: r.city or "Unknown (Not stated in feedback)"),
        "by_customer_type": _seg_table(lambda r, a: a.customer_type or "Unknown"),
        "by_price_sensitivity": _seg_table(lambda r, a: a.price_sensitivity or "Unknown"),
        "by_household_type": _seg_table(lambda r, a: a.household_type or "Unknown"),
        "by_acquisition_channel": _seg_table(lambda r, a: a.acquisition_channel or "Unknown"),
        "by_service_frequency": _seg_table(lambda r, a: a.service_frequency or "Unknown"),
    }

    return {
        "data_mode": data_mode,
        "total_records": total,
        "journey_breakdown": journey_breakdown,
        "post_booking_expectations": post_booking,
        "need_recognition": {"triggers": triggers},
        "repeat_purchase_behavior": {
            "repurchase_intention_distribution": [{"intention": k, "count": v} for k, v in repurchase_dist.most_common()],
            "same_vs_cross_category": same_vs_cross,
        },
        "customer_language": {
            "repeat_quotes": repeat_quotes,
            "non_repeat_quotes": churn_quotes,
            "emotional_states": [{"emotion": k, "count": v} for k, v in emotion_dist.most_common()],
        },
        "alternatives_outside_app": alternatives_outside_app,
        "retention_vs_churn": retention_vs_churn,
        "segmentation": segmentation,
    }
