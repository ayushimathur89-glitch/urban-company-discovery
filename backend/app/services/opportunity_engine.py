"""Opportunity Discovery & Weighted Prioritization Engine (90-Day Repeat Booking Focus)."""

from datetime import datetime
from typing import Any, Dict, List
from sqlalchemy.orm import Session, defer

from ..models import FeedbackAnalysis, FeedbackRecord, Opportunity, ThemeCluster


OPPORTUNITY_BLUEPRINTS: List[Dict[str, Any]] = [
    {
        "title": "One-Tap 'Rebook My Trusted Pro' + Continuity Guarantee",
        "match_keywords": ["same technician", "same person", "rebook", "favorite", "inconsistent", "hit or miss", "lottery", "different person"],
        "customer_problem": "Customers experience sharp quality variance ('lottery') across bookings and cannot reliably rebook a past technician they liked, pushing them to save the technician's personal phone number.",
        "target_segment": "Repeat-eligible first-time customers & Salon/AC/Cleaning users (Days 14–90 post-booking)",
        "current_workaround": "Taking the technician's personal mobile number during the visit or asking on society WhatsApp groups.",
        "unmet_need": "Continuity of trust with a vetted individual professional without sacrificing platform convenience or safety.",
        "proposed_intervention": "Surface a prominent 'Book Priya / Rajesh Again' card on the home screen & post-service receipt with live calendar visibility, priority slot matching, and a continuity badge.",
        "expected_90d_repeat_impact": "Reduces off-platform disintermediation and lowers anxiety of getting an inconsistent partner on the 2nd booking.",
        "is_hypothesis": True,
        "research_gaps": [
            "Measure % of churned 2nd bookings caused by partner unavailability vs price.",
            "Test whether partner utilization allows holding preferred-pro slots.",
        ],
        "validation_experiment": "4-week A/B test on Salon & AC Repair users showing 'Rebook Same Pro' card at Day 21 and checkout.",
        "success_metric": "+90-day repeat booking rate lift & reduction in off-platform leakage.",
        "base_repeat_influence": 92.0,
        "base_feasibility": 78.0,
    },
    {
        "title": "Upfront Itemized Estimate Lock & Spare-Part Price Shield",
        "match_keywords": ["extra charge", "additional charge", "overcharged", "spare part", "inflated", "upsell", "visiting charge", "hidden", "expensive"],
        "customer_problem": "Surprise add-ons, aggressive technician upsells, and opaque spare-part markups during Service Delivery create price shock and destroy trust after the first booking.",
        "target_segment": "AC & Appliance Repair, Plumbing, and Electrical customers",
        "current_workaround": "Refusing repair after inspection, paying visiting fee, and calling a local technician for actual work.",
        "unmet_need": "Predictable, transparent total cost before technician dispatch and verified OEM spare-part pricing.",
        "proposed_intervention": "Introduce standardized diagnostic price caps, in-app customer approval of itemized spare-part rate cards before installation, and a 'No Surprise Bill' price-match guarantee.",
        "expected_90d_repeat_impact": "Eliminates the #1 acute trust-breaker in appliance repair so customers return for subsequent home needs.",
        "is_hypothesis": True,
        "research_gaps": [
            "Quantify 90-day repeat rate difference between bookings with zero add-ons vs >30% upsell variance.",
        ],
        "validation_experiment": "Pilot mandatory digital itemized quote approval + MRP spare-part verification in 2 metro zones for AC/Fridge repair.",
        "success_metric": "Post-service price-complaint rate & 90-day repeat rate in Appliance Repair.",
        "base_repeat_influence": 88.0,
        "base_feasibility": 70.0,
    },
    {
        "title": "Digital Home Maintenance Log, Warranty Vault & Smart Reminders",
        "match_keywords": ["warranty", "guarantee", "follow up", "follow-up", "reminder", "history", "maintenance", "schedule", "stopped working"],
        "customer_problem": "Once a service ends, customers have no visibility into service history, filter/gas/warranty expiry, or when the next preventive service is due—so they wait for breakdowns and call whoever is closest.",
        "target_segment": "Homeowners, families, AC/RO/Cleaning customers",
        "current_workaround": "Forgetting service dates, keeping paper invoices, or searching Google/Justdial only when something breaks.",
        "unmet_need": "Automated household maintenance memory, clear warranty countdowns, and timely preventive nudges.",
        "proposed_intervention": "Launch 'My Home Care Passbook' storing every appliance/room service history, active 30/90-day warranty badge, and personalized 45–90 day preventive reminders with 1-tap rebooking.",
        "expected_90d_repeat_impact": "Converts reactive breakdown-driven demand into predictable 60–90 day recurring bookings.",
        "is_hypothesis": True,
        "research_gaps": [
            "Validate optimal reminder timing per category (Salon 30d, Cleaning 60d, AC 90d) via cohort analysis.",
        ],
        "validation_experiment": "Trigger WhatsApp + in-app 'Your Bathroom/AC Warranty & Next Recommended Care' passbook at Day 30 and Day 60.",
        "success_metric": "90-day repeat conversion from reminder notifications & cross-category attach rate.",
        "base_repeat_influence": 90.0,
        "base_feasibility": 85.0,
    },
    {
        "title": "Human-Backed Dispute Escalation & Instant Warranty Rework SLA",
        "match_keywords": ["refund", "chatbot", "bot", "customer support", "customer care", "damaged", "broke", "broken", "no resolution", "complaint"],
        "customer_problem": "Automated chatbot loops, slow refund cycles, and unaddressed appliance damage drive permanent churn and vocal public complaints.",
        "target_segment": "Customers experiencing rework, damage, or cancellation issues",
        "current_workaround": "Posting on Reddit, Twitter, Consumer Court, or PissedConsumer to get human escalation, then uninstalling.",
        "unmet_need": "Fast, empathetic human resolution and credible damage/rework protection.",
        "proposed_intervention": "Auto-route any 1–2 star rating, warranty claim, or damage flag within 15 minutes to a human Resolution Specialist with instant rework dispatch or wallet refund authority.",
        "expected_90d_repeat_impact": "Recovers high-intent customers at the exact moment of churn risk (service recovery paradox).",
        "is_hypothesis": True,
        "research_gaps": [
            "Measure 90-day repeat recovery rate for customers who receive <2hr human resolution vs bot flow.",
        ],
        "validation_experiment": "A/B test bypassing chatbot for all warranty/damage tickets in high-AOV categories.",
        "success_metric": "CSAT after resolution, ticket-to-rebook rate within 90 days.",
        "base_repeat_influence": 84.0,
        "base_feasibility": 68.0,
    },
    {
        "title": "Flexible 90-Day Cross-Category Home Care Subscriptions & Bundles",
        "match_keywords": ["expensive", "every month", "regular", "package", "subscription", "bundle", "local", "cheaper", "plus"],
        "customer_problem": "Per-visit pricing feels expensive compared to local providers for recurring needs (salon, cleaning, pest, RO), leading price-sensitive households to reserve UC only for rare emergencies.",
        "target_segment": "Multi-service urban households & repeat Salon/Cleaning users",
        "current_workaround": "Using UC once for deep cleaning/AC, then using local maids/parlours/WhatsApp technicians for routine upkeep.",
        "unmet_need": "Predictable bundled value across multiple household categories within a 90-day window.",
        "proposed_intervention": "Offer customizable 90-day 'Home & Self-Care Credits' or quarterly combo bundles (e.g., Cleaning + Pest + Salon or AC + RO AMC) with locked member rates and rollover credits.",
        "expected_90d_repeat_impact": "Directly anchors cross-category repeat usage inside the 90-day window via prepaid value & lower per-visit friction.",
        "is_hypothesis": True,
        "research_gaps": [
            "Determine willingness-to-pay and optimal bundle pairings across Indian metro households.",
        ],
        "validation_experiment": "Offer a 90-day 2-service Starter Bundle at checkout completion for first-time bookers.",
        "success_metric": "Bundle attach rate & 90-day multi-category repeat rate.",
        "base_repeat_influence": 94.0,
        "base_feasibility": 74.0,
    },
    {
        "title": "Slot Reliability Guarantee & Proactive Backup Dispatch",
        "match_keywords": ["late", "cancelled", "canceled", "rescheduled", "no show", "didn't arrive", "no slot", "unavailable"],
        "customer_problem": "Last-minute partner cancellations and uncommunicated delays waste customer time and break trust on time-sensitive bookings.",
        "target_segment": "Working professionals & urgent repair bookers",
        "current_workaround": "Abandoning UC mid-day and calling a society guard/WhatsApp group technician.",
        "unmet_need": "Dependable arrival windows and automatic backup fulfillment if a partner drops out.",
        "proposed_intervention": "Predictive partner drop-off scoring 2 hours pre-slot with automated standby backup assignment + instant delay credit if arrival exceeds +20 mins.",
        "expected_90d_repeat_impact": "Protects baseline convenience—the primary reason urban customers pay a premium over local technicians.",
        "is_hypothesis": True,
        "research_gaps": [
            "Correlate late/rescheduled first bookings with 90-day non-return telemetry.",
        ],
        "validation_experiment": "Auto-dispatch standby pro + proactive ETA SMS in high-cancellation pin codes.",
        "success_metric": "On-time arrival rate & cancellation-cohort 90-day repeat rate.",
        "base_repeat_influence": 80.0,
        "base_feasibility": 65.0,
    },
]


def _score_opportunity(
    pain_intensity: float,
    repeat_influence: float,
    evidence_strength: float,
    frequency: float,
    feasibility: float,
) -> float:
    """Weighted score out of 100: 25% Pain + 30% Repeat + 20% Evidence + 15% Frequency + 10% Feasibility."""
    score = (
        0.25 * pain_intensity
        + 0.30 * repeat_influence
        + 0.20 * evidence_strength
        + 0.15 * frequency
        + 0.10 * feasibility
    )
    return round(min(100.0, max(0.0, score)), 1)


def generate_opportunities(db: Session, is_synthetic: bool = False) -> List[Opportunity]:
    """Translate analyzed customer evidence into ranked, traceable Product Opportunities."""
    data_mode = "synthetic" if is_synthetic else "real"
    db.query(Opportunity).filter(Opportunity.data_mode == data_mode).delete(synchronize_session=False)
    db.commit()
    db.expire_all()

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
        return []

    total = len(rows)
    created: List[Opportunity] = []

    for bp in OPPORTUNITY_BLUEPRINTS:
        matched = []
        for rec, analysis in rows:
            blob = f"{rec.title} {rec.cleaned_text} {analysis.pain_point} {' '.join(analysis.unmet_needs_json or [])}".lower()
            if any(kw in blob for kw in bp["match_keywords"]):
                matched.append((rec, analysis))

        if not matched:
            continue

        unique_platforms = {r.platform for r, _ in matched}
        neg_or_mixed = sum(1 for _, a in matched if a.sentiment in ("Negative", "Mixed"))
        churn_linked = sum(
            1 for _, a in matched
            if a.repurchase_intention in ("Low", "Churn / Will Not Return") or "Churn" in (a.journey_stages_json or [])
        )

        pain_intensity = round(min(100.0, 45.0 + (neg_or_mixed / len(matched)) * 40.0 + (churn_linked / len(matched)) * 15.0), 1)
        freq_score = round(min(100.0, (len(matched) / max(1.0, total * 0.35)) * 100.0), 1)
        evidence_strength = round(min(100.0, (min(len(unique_platforms), 5) / 5.0) * 65.0 + (min(len(matched), 12) / 12.0) * 35.0), 1)
        repeat_influence = bp["base_repeat_influence"]
        feasibility = bp["base_feasibility"]

        overall = _score_opportunity(pain_intensity, repeat_influence, evidence_strength, freq_score, feasibility)

        if len(unique_platforms) >= 3 and len(matched) >= 4:
            conf_level = "High"
            conf_score = round(evidence_strength / 100.0, 2)
        elif len(unique_platforms) >= 2 and len(matched) >= 2:
            conf_level = "Medium"
            conf_score = round(evidence_strength / 100.0, 2)
        else:
            conf_level = "Low"
            conf_score = round(evidence_strength / 100.0, 2)

        quotes = [
            {
                "feedback_id": r.id,
                "platform": r.platform,
                "sentiment": a.sentiment,
                "service_category": a.service_category,
                "text": r.cleaned_text[:300],
                "source_url": r.source_url,
            }
            for r, a in matched[:5]
        ]

        opp = Opportunity(
            title=bp["title"],
            customer_problem=bp["customer_problem"],
            target_segment=bp["target_segment"],
            supporting_evidence_summary=(
                f"Backed by {len(matched)} deduplicated customer records ({round(len(matched)/total*100, 1)}% of unique feedback) "
                f"across {len(unique_platforms)} independent platforms ({', '.join(sorted(unique_platforms))}). "
                f"Note: Frequency reflects public discussion volume, not validated revenue/churn prevalence."
            ),
            supporting_feedback_ids_json=[r.id for r, _ in matched],
            quotations_json=quotes,
            current_workaround=bp["current_workaround"],
            unmet_need=bp["unmet_need"],
            proposed_intervention=bp["proposed_intervention"],
            expected_90d_repeat_impact=bp["expected_90d_repeat_impact"],
            confidence_level=conf_level,
            confidence_score=conf_score,
            is_hypothesis=bp["is_hypothesis"],
            research_gaps_json=bp["research_gaps"] + [
                "Requires internal cohort analysis of non-returning customers who left zero public feedback."
            ],
            validation_experiment=bp["validation_experiment"],
            success_metric=bp["success_metric"],
            pain_intensity_score=pain_intensity,
            repeat_influence_score=repeat_influence,
            evidence_strength_score=evidence_strength,
            frequency_score=freq_score,
            feasibility_score=feasibility,
            overall_score=overall,
            status="proposed",
            data_mode=data_mode,
            updated_at=datetime.utcnow(),
        )
        db.add(opp)
        created.append(opp)

    db.commit()
    return sorted(created, key=lambda o: o.overall_score, reverse=True)
