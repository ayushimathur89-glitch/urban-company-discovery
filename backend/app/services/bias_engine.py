"""Bias & Evidence Management Engine + Silent Churn Research Gap Framework."""

from collections import Counter
from typing import Any, Dict, List
from sqlalchemy.orm import Session, defer

from ..models import DataSource, FeedbackAnalysis, FeedbackRecord, ThemeCluster


def compute_bias_and_evidence_report(db: Session, is_synthetic: bool = False) -> Dict[str, Any]:
    """Audit all 9 required research biases, sample distribution, single-source risks, and silent churn gaps."""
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

    total = len(rows)
    if total == 0:
        return {
            "total_unique_analyzed": 0,
            "data_mode": data_mode,
            "evidence_confidence_score": 0.0,
            "biases": [],
            "source_representation": [],
            "category_representation": [],
            "single_source_themes": [],
            "conflicting_opinions": [],
            "missing_segments": [],
            "silent_churn_research_plan": _silent_churn_plan(),
        }

    platform_counts = Counter(r.platform for r, _ in rows)
    sentiment_counts = Counter(a.sentiment for _, a in rows)
    category_counts = Counter(a.service_category for _, a in rows)
    city_counts = Counter(r.city or "Unknown" for r, _ in rows)
    cust_type_counts = Counter(a.customer_type for _, a in rows)
    ratings = [r.rating for r, _ in rows if r.rating is not None]

    # 1. Negative / Positive extreme review bias
    neg_pct = round(sentiment_counts.get("Negative", 0) / total * 100, 1)
    pos_pct = round(sentiment_counts.get("Positive", 0) / total * 100, 1)
    extreme_ratings = sum(1 for rt in ratings if rt <= 1.5 or rt >= 4.5)
    extreme_pct = round(extreme_ratings / len(ratings) * 100, 1) if ratings else 0.0

    # 2. Platform-specific bias
    top_platform, top_plat_count = platform_counts.most_common(1)[0]
    top_plat_pct = round(top_plat_count / total * 100, 1)

    # 3. Geographic bias
    unknown_city_pct = round(city_counts.get("Unknown", 0) / total * 100, 1)

    # 4. Service-category bias
    top_cat, top_cat_count = category_counts.most_common(1)[0]
    top_cat_pct = round(top_cat_count / total * 100, 1)

    # 5. Restricted sources count
    restricted_sources = db.query(DataSource).filter(DataSource.status == "restricted").all()

    biases = [
        {
            "bias_name": "Negative Review Bias",
            "severity": "High" if neg_pct >= 55 else "Medium",
            "observed_metric": f"{neg_pct}% of analyzed public records are Negative",
            "explanation": "Complaint forums (Consumer Court, PissedConsumer) and frustrated social threads over-index on acute service failures compared to the true base rate of completed bookings.",
            "safeguard": "Do not equate negative review volume with overall churn rate; validate prevalence against internal booking cohorts.",
        },
        {
            "bias_name": "Positive Review Bias (Bimodal App Store)",
            "severity": "Medium" if pos_pct >= 30 else "Low",
            "observed_metric": f"{pos_pct}% Positive; {extreme_pct}% of rated reviews are 1-star or 5-star extremes",
            "explanation": "Prompted in-app ratings right after pleasant visits inflate 5-star scores while masking minor post-service friction.",
            "safeguard": "Separate immediate post-delivery satisfaction from 90-day repeat intent.",
        },
        {
            "bias_name": "Self-Selection Bias",
            "severity": "High",
            "observed_metric": "100% of public data comes from vocal self-selected reviewers",
            "explanation": "Customers who write public reviews or Reddit posts differ systematically in expectations and tech-savviness from typical Urban Company households.",
            "safeguard": "Treat public feedback as hypothesis-generating, not population-representative.",
        },
        {
            "bias_name": "Platform-Specific Bias",
            "severity": "High" if top_plat_pct >= 40 or len(platform_counts) < 4 else "Medium",
            "observed_metric": f"Top source '{top_platform}' represents {top_plat_pct}% of records across {len(platform_counts)} active platforms; {len(restricted_sources)} sources access-restricted",
            "explanation": "Each channel selects for different issues (complaint sites capture refund/damage disputes; Reddit captures urban tech-savvy tradeoffs; Play Store captures app/booking glitches).",
            "safeguard": "Require multi-platform corroboration before assigning High confidence.",
        },
        {
            "bias_name": "Geographic Bias",
            "severity": "High" if unknown_city_pct >= 50 else "Medium",
            "observed_metric": f"{unknown_city_pct}% of records have no explicitly stated city",
            "explanation": "Public posts skew toward Tier-1 metros (Bengaluru, Delhi NCR, Mumbai) and English-speaking users; Tier-2/3 cities and regional-language customers are under-represented.",
            "safeguard": "Never infer city from platform; mark unstated cities as Unknown and sample Tier-2 cities directly.",
        },
        {
            "bias_name": "Service-Category Bias",
            "severity": "Medium" if top_cat_pct >= 35 else "Low",
            "observed_metric": f"'{top_cat}' accounts for {top_cat_pct}% of analyzed mentions",
            "explanation": "High-ticket or high-risk categories (AC/Appliance Repair) generate disproportionate public complaints relative to high-frequency Salon or Cleaning visits.",
            "safeguard": "Normalize theme intensity within each category rather than pooling raw complaint counts.",
        },
        {
            "bias_name": "Recency Bias",
            "severity": "Medium",
            "observed_metric": "Recent posts and seasonal spikes (e.g. summer AC season) weigh heavily in feeds",
            "explanation": "Recent policy changes, app updates, or seasonal demand surges can overshadow structural year-round retention barriers.",
            "safeguard": "Track theme trends longitudinally across months before prioritizing roadmap bets.",
        },
        {
            "bias_name": "Survivorship Bias",
            "severity": "Medium",
            "observed_metric": f"{cust_type_counts.get('Unknown', 0)}/{total} records do not state whether user is first-time or repeat",
            "explanation": "Reviews on Play Store/Reddit often reflect active app users or repeat commenters; churned users who deleted the app early rarely continue posting.",
            "safeguard": "Segment explicitly stated first-time vs repeat customers and conduct first-booking churn interviews.",
        },
        {
            "bias_name": "Silent Churn / Non-Response Bias",
            "severity": "Critical",
            "observed_metric": "0% direct visibility into customers who quietly stopped booking after 1 visit",
            "explanation": "The largest driver of missed 90-day repeat bookings is often silent disengagement: customers who had an 'okay' or mildly inconvenient experience and simply reverted to a local technician or WhatsApp referral without ever leaving a review.",
            "safeguard": "Absence of complaints is NEVER interpreted as satisfaction. Primary research with non-returning 90-day cohorts is mandatory.",
        },
    ]

    # Single-source themes
    themes = db.query(ThemeCluster).filter(ThemeCluster.data_mode == data_mode).all()
    single_source_themes = [
        {"id": t.id, "name": t.name, "mentions": t.mention_count, "sources": list((t.source_distribution_json or {}).keys())}
        for t in themes
        if t.single_source_flag
    ]

    # Conflicting opinions across themes
    conflicting = []
    for t in themes:
        for pair in (t.contradictory_examples_json or []):
            conflicting.append({"theme": t.name, **pair})

    # Overall evidence confidence score (0-100)
    source_div = min(1.0, len(platform_counts) / 6.0)
    sample_depth = min(1.0, total / 50.0)
    multi_src_theme_ratio = (
        sum(1 for t in themes if not t.single_source_flag) / len(themes) if themes else 0.0
    )
    overall_conf = round((0.4 * source_div + 0.35 * sample_depth + 0.25 * multi_src_theme_ratio) * 100, 1)

    missing_segments = [
        "Customers who completed 1 booking and silently failed to rebook within 90 days (no public review left)",
        "Tier-2 & Tier-3 city households and non-English / vernacular feedback",
        "Explicitly segmented household types (families vs bachelors vs elderly care) — currently Unknown in most public records",
        "Acquisition-channel cohorts (paid ad vs organic vs referral)",
    ]

    return {
        "total_unique_analyzed": total,
        "data_mode": data_mode,
        "evidence_confidence_score": overall_conf,
        "biases": biases,
        "source_representation": [{"platform": k, "count": v, "pct": round(v / total * 100, 1)} for k, v in platform_counts.most_common()],
        "category_representation": [{"category": k, "count": v, "pct": round(v / total * 100, 1)} for k, v in category_counts.most_common()],
        "sentiment_representation": [{"sentiment": k, "count": v, "pct": round(v / total * 100, 1)} for k, v in sentiment_counts.most_common()],
        "single_source_themes": single_source_themes,
        "conflicting_opinions": conflicting[:8],
        "missing_segments": missing_segments,
        "silent_churn_research_plan": _silent_churn_plan(),
    }


def _silent_churn_plan() -> List[Dict[str, str]]:
    return [
        {
            "method": "90-Day Non-Returning Customer Survey",
            "target_cohort": "Users with 1 completed booking in days 91–150 ago and 0 repeat bookings",
            "research_question": "When your next household service need arose, where did you go (UC, local technician, WhatsApp referral, or deferred) and why?",
            "distinction": "Hypothesis-testing primary survey (public feedback cannot measure silent defection rate).",
        },
        {
            "method": "First-Time Customer Depth Interviews (n=20)",
            "target_cohort": "First-time bookers within 14 days post-service across AC Repair, Salon, and Cleaning",
            "research_question": "What did you expect after the technician left (warranty clarity, invoice, follow-up, maintenance timeline)?",
            "distinction": "Explores unarticulated expectations absent from public reviews.",
        },
        {
            "method": "High-Frequency Repeat Customer Interviews (n=15)",
            "target_cohort": "Customers with >= 3 bookings in 90 days (including cross-category adopters)",
            "research_question": "What habit triggers bring you back to UC instead of a local vendor, and what nearly made you churn?",
            "distinction": "Validates retention drivers vs hygiene factors.",
        },
        {
            "method": "In-App Exit & Cancellation Micro-Surveys",
            "target_cohort": "Users who abandon checkout after viewing rate card or cancel a booking",
            "research_question": "Was abandonment driven by pricing opacity, slot unavailability, or inability to pick a past professional?",
            "distinction": "Captures pre-booking friction invisible in completed-service reviews.",
        },
        {
            "method": "Internal Cohort & Disintermediation Analysis",
            "target_cohort": "Booking logs segmented by first category, city, price tier, technician rating, and support ticket history",
            "research_question": "Quantify 90-day repeat drop-off for users exposed to add-on upsells, slot reschedules, or bot-handled tickets.",
            "distinction": "Requires internal telemetry; public reviews only establish directional hypotheses.",
        },
    ]
