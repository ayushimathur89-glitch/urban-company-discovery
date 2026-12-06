"""Evidence-led opportunity discovery from observed customer themes.

This module deliberately contains no fixed opportunity catalogue. Candidate opportunities
are generated from the current, deduplicated feedback clusters and their linked records.
Scores describe public-feedback evidence and retention relevance proxies; they are not
estimates of actual 90-day booking lift or market prevalence.
"""
from collections import Counter
from datetime import datetime
import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

from openai import OpenAI
from sqlalchemy.orm import Session, defer

from ..config import settings
from ..models import (
    FeedbackAnalysis,
    FeedbackRecord,
    FeedbackThemeLink,
    Opportunity,
    ThemeCluster,
)


def _score_opportunity(
    pain_intensity: float,
    repeat_influence: float,
    evidence_strength: float,
    frequency: float,
    feasibility: float = 50.0,
) -> float:
    """Weighted evidence score; feasibility stays neutral until product review."""
    score = (
        0.25 * pain_intensity
        + 0.30 * repeat_influence
        + 0.20 * evidence_strength
        + 0.15 * frequency
        + 0.10 * feasibility
    )
    return round(min(100.0, max(0.0, score)), 1)


def _most_common(values: Sequence[str], fallback: str) -> str:
    cleaned = [str(v).strip() for v in values if v and str(v).strip()]
    return Counter(cleaned).most_common(1)[0][0] if cleaned else fallback


def _synthesise_opportunity(
    theme: ThemeCluster,
    members: Sequence[Tuple[FeedbackRecord, FeedbackAnalysis]],
    category_counts: Counter,
) -> Dict[str, Any]:
    """Use an LLM to turn a discovered theme into a testable hypothesis.

    Every synthesis is constrained to supplied evidence. If the LLM is unavailable or
    returns invalid output, a conservative evidence-derived fallback is used.
    """
    categories = [f"{name} ({count})" for name, count in category_counts.most_common(3)]
    sample = []
    for record, analysis in members[:7]:
        sample.append({
            "feedback_id": record.id,
            "platform": record.platform,
            "service_category": analysis.service_category,
            "sentiment": analysis.sentiment,
            "rating": record.rating,
            "text": (record.cleaned_text or "")[:700],
            "pain_point": analysis.pain_point,
            "unmet_needs": analysis.unmet_needs_json or [],
            "alternative": analysis.competitor_or_alternative,
            "repurchase_intention": analysis.repurchase_intention,
            "churn_signals": analysis.churn_signals_json or [],
            "retention_drivers": analysis.retention_drivers_json or [],
        })

    fallback_need = _most_common(
        [need for _, a in members for need in (a.unmet_needs_json or [])],
        _most_common(
            [a.pain_point for _, a in members if a.pain_point and a.pain_point.lower() not in {"none", "none reported"}],
            "A more predictable and dependable service experience",
        ),
    )
    fallback_category = category_counts.most_common(1)[0][0] if category_counts else "the relevant service"
    fallback_workaround = _most_common(
        [a.competitor_or_alternative for _, a in members if a.competitor_or_alternative != "None mentioned"],
        "No consistent workaround is explicitly stated in the available feedback.",
    )
    fallback = {
        "title": f"Improve {theme.name.lower()}",
        "customer_problem": theme.description or f"Customers repeatedly describe friction related to {theme.name.lower()}.",
        "target_segment": f"Customers discussing {fallback_category}; refine the segment with internal booking data.",
        "current_workaround": fallback_workaround,
        "unmet_need": fallback_need,
        "proposed_intervention": (
            f"Prototype a focused intervention that addresses: {fallback_need}. "
            "Validate the workflow with affected customers before scaling."
        ),
        "expected_90d_repeat_impact": (
            "Hypothesis: resolving this friction may improve willingness to book again within 90 days. "
            "The effect must be measured against internal booking cohorts."
        ),
        "validation_experiment": (
            "Run moderated concept tests with customers represented in this theme, then pilot the strongest "
            "solution against a comparable control cohort."
        ),
        "success_metric": "90-day repeat booking rate versus control; monitor resolution, cancellation and CSAT guardrails.",
        "research_gaps": [
            "Link this public-feedback theme to internal booking cohorts before estimating retention impact.",
            "Validate the proposed unmet need with interviews or a targeted survey.",
        ],
    }

    if not settings.has_openai():
        return fallback

    try:
        client = OpenAI(api_key=settings.OPENAI_API_KEY)
        prompt = {
            "theme": {"name": theme.name, "description": theme.description},
            "observed_service_categories": categories,
            "evidence_records": sample,
        }
        response = client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            response_format={"type": "json_object"},
            temperature=0.15,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a senior product discovery researcher. Turn the supplied customer-feedback "
                        "cluster into ONE testable product opportunity. Use only the evidence supplied. "
                        "Do not invent demographics, customer counts, causal explanations, competitor behaviour, "
                        "or measured retention impact. Distinguish explicit observations from hypotheses. "
                        "If a workaround is not mentioned, say it is not evidenced. Return valid JSON only."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        "Return these exact string/list keys: title, customer_problem, target_segment, "
                        "current_workaround, unmet_need, proposed_intervention, expected_90d_repeat_impact, "
                        "validation_experiment, success_metric, research_gaps. Keep the proposal specific, "
                        "actionable and falsifiable. Phrase 90-day impact as a hypothesis, not a fact. "
                        "Do not claim public reviews represent all customers.\n"
                        + json.dumps(prompt, ensure_ascii=False)
                    ),
                },
            ],
        )
        parsed = json.loads(response.choices[0].message.content or "{}")
        result = dict(fallback)
        for key in fallback:
            value = parsed.get(key)
            if key == "research_gaps":
                if isinstance(value, list):
                    result[key] = [str(x).strip() for x in value if str(x).strip()][:8] or fallback[key]
            elif isinstance(value, str) and value.strip():
                result[key] = value.strip()
        return result
    except Exception:
        # Do not fail the discovery pipeline because optional synthesis is unavailable.
        return fallback


def _evidence_scores(
    members: Sequence[Tuple[FeedbackRecord, FeedbackAnalysis]],
    total_unique: int,
) -> Dict[str, float]:
    count = len(members)
    platforms = {r.platform for r, _ in members}
    negative_or_mixed = sum(1 for _, a in members if a.sentiment in ("Negative", "Mixed"))
    low_ratings = sum(1 for r, _ in members if r.rating is not None and r.rating <= 2)
    explicit_churn = sum(
        1 for _, a in members
        if a.repurchase_intention in ("Low", "Churn / Will Not Return")
        or bool(a.churn_signals_json)
        or "Churn" in (a.journey_stages_json or [])
    )
    repeat_or_retention = sum(
        1 for _, a in members
        if "Repeat Purchase" in (a.journey_stages_json or [])
        or bool(a.retention_drivers_json)
        or a.repurchase_intention in ("High", "Medium")
    )

    pain = min(100.0, (
        55.0 * (negative_or_mixed / max(1, count))
        + 25.0 * (low_ratings / max(1, count))
        + 20.0 * min(1.0, (negative_or_mixed + low_ratings) / max(1.0, count))
    ))
    retention_relevance = min(100.0, (
        70.0 * (explicit_churn / max(1, count))
        + 30.0 * (repeat_or_retention / max(1, count))
    ))
    evidence = min(100.0, (
        55.0 * min(1.0, len(platforms) / 4.0)
        + 30.0 * min(1.0, count / 8.0)
        + 15.0 * min(1.0, len({(r.platform, r.author) for r, _ in members}) / 8.0)
    ))
    frequency = min(100.0, (count / max(1, total_unique)) / 0.20 * 100.0)

    return {
        "pain": round(pain, 1),
        "retention": round(retention_relevance, 1),
        "evidence": round(evidence, 1),
        "frequency": round(frequency, 1),
        # Not inferable from public feedback; neutral placeholder, excluded from ranking variance.
        "feasibility": 50.0,
    }


def generate_opportunities(db: Session, is_synthetic: bool = False) -> List[Opportunity]:
    """Generate opportunities from discovered theme clusters, not a fixed idea catalogue."""
    data_mode = "synthetic" if is_synthetic else "real"
    db.query(Opportunity).filter(Opportunity.data_mode == data_mode).delete(synchronize_session=False)
    db.commit()
    db.expire_all()

    total_unique = (
        db.query(FeedbackRecord)
        .filter(
            FeedbackRecord.is_synthetic == is_synthetic,
            FeedbackRecord.is_duplicate == False,  # noqa: E712
        )
        .count()
    )
    if total_unique == 0:
        return []

    themes = (
        db.query(ThemeCluster)
        .filter(ThemeCluster.data_mode == data_mode)
        .order_by(ThemeCluster.mention_count.desc())
        .all()
    )
    created: List[Opportunity] = []

    for theme in themes:
        rows = (
            db.query(FeedbackRecord, FeedbackAnalysis)
            .join(FeedbackAnalysis, FeedbackAnalysis.feedback_id == FeedbackRecord.id)
            .join(FeedbackThemeLink, FeedbackThemeLink.feedback_id == FeedbackRecord.id)
            .filter(
                FeedbackThemeLink.theme_id == theme.id,
                FeedbackRecord.is_synthetic == is_synthetic,
                FeedbackRecord.is_duplicate == False,  # noqa: E712
            )
            .options(defer(FeedbackAnalysis.embedding_json))
            .all()
        )
        # Small, single-record clusters are useful research signals, but not yet opportunities.
        if len(rows) < 2:
            continue

        platforms = {r.platform for r, _ in rows}
        category_counts = Counter(a.service_category for _, a in rows if a.service_category)
        scores = _evidence_scores(rows, total_unique)
        overall = _score_opportunity(
            scores["pain"], scores["retention"], scores["evidence"],
            scores["frequency"], scores["feasibility"],
        )
        distinct_authors = len({(r.platform, r.author) for r, _ in rows})
        root_causes = [a.root_cause for _, a in rows if a.root_cause_supported and a.root_cause]
        synthesized = _synthesise_opportunity(theme, rows, category_counts)

        if len(platforms) >= 3 and len(rows) >= 5 and scores["evidence"] >= 65:
            confidence_level = "High"
        elif len(platforms) >= 2 and len(rows) >= 3:
            confidence_level = "Medium"
        else:
            confidence_level = "Low"
        confidence_score = round(min(1.0, (
            0.50 * min(1.0, len(platforms) / 3.0)
            + 0.30 * min(1.0, len(rows) / 8.0)
            + 0.20 * min(1.0, len(root_causes) / 3.0)
        )), 2)

        quotations = [
            {
                "feedback_id": r.id,
                "platform": r.platform,
                "sentiment": a.sentiment,
                "service_category": a.service_category,
                "text": (r.cleaned_text or "")[:340],
                "source_url": r.source_url,
            }
            for r, a in rows[:6]
        ]
        research_gaps = list(synthesized.get("research_gaps") or [])
        if len(platforms) < 3:
            research_gaps.append("Evidence spans fewer than three independent platforms; seek corroboration.")
        if distinct_authors < len(rows):
            research_gaps.append("Public author identities may be incomplete; unique-author counts are approximate.")
        research_gaps.append(
            "Public feedback cannot reveal silent churn or actual repeat-booking lift; validate with internal 90-day cohorts."
        )

        opp = Opportunity(
            title=synthesized["title"][:255],
            customer_problem=synthesized["customer_problem"],
            target_segment=synthesized["target_segment"][:200],
            supporting_evidence_summary=(
                f"Derived from theme '{theme.name}': {len(rows)} deduplicated analyzed records "
                f"from {len(platforms)} platforms ({', '.join(sorted(platforms))}). "
                f"Most represented categories: {', '.join(f'{k} ({v})' for k, v in category_counts.most_common(3)) or 'Not classified'}. "
                "Counts describe this collected public-feedback sample, not customer-population prevalence."
            ),
            supporting_feedback_ids_json=[r.id for r, _ in rows],
            quotations_json=quotations,
            current_workaround=synthesized["current_workaround"],
            unmet_need=synthesized["unmet_need"],
            proposed_intervention=synthesized["proposed_intervention"],
            expected_90d_repeat_impact=synthesized["expected_90d_repeat_impact"],
            confidence_level=confidence_level,
            confidence_score=confidence_score,
            is_hypothesis=True,
            research_gaps_json=list(dict.fromkeys(research_gaps)),
            validation_experiment=synthesized["validation_experiment"],
            success_metric=synthesized["success_metric"][:255],
            pain_intensity_score=scores["pain"],
            repeat_influence_score=scores["retention"],
            evidence_strength_score=scores["evidence"],
            frequency_score=scores["frequency"],
            feasibility_score=scores["feasibility"],
            overall_score=overall,
            status="proposed",
            data_mode=data_mode,
            updated_at=datetime.utcnow(),
        )
        db.add(opp)
        created.append(opp)

    db.commit()
    return sorted(created, key=lambda opportunity: opportunity.overall_score, reverse=True)
