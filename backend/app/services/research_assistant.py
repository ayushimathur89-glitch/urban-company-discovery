"""Evidence-grounded AI Research Assistant (RAG over analyzed database + OpenAI / local synthesis)."""

from collections import Counter
from typing import Any, Dict, List, Optional
import numpy as np
from openai import OpenAI
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session, defer

from ..config import settings
from ..models import CompanyContextDoc, FeedbackAnalysis, FeedbackRecord, Opportunity, ThemeCluster


def _retrieve_relevant_feedback(
    db: Session,
    question: str,
    is_synthetic: bool = False,
    top_k: int = 8,
) -> List[Dict[str, Any]]:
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

    corpus = [
        f"{r.platform} {a.service_category} {a.sentiment} {' '.join(a.journey_stages_json or [])} "
        f"{a.pain_point} {a.customer_expectation} {a.competitor_or_alternative} {r.cleaned_text}"
        for r, a in rows
    ]
    vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", max_features=3000)
    mat = vec.fit_transform([question] + corpus)
    sims = cosine_similarity(mat[0:1], mat[1:]).flatten()
    ranked_idx = np.argsort(-sims)[:top_k]

    results = []
    for idx in ranked_idx:
        rec, analysis = rows[int(idx)]
        results.append(
            {
                "feedback_id": rec.id,
                "platform": rec.platform,
                "author": rec.author,
                "rating": rec.rating,
                "source_url": rec.source_url,
                "sentiment": analysis.sentiment,
                "service_category": analysis.service_category,
                "journey_stages": analysis.journey_stages_json or [],
                "repurchase_intention": analysis.repurchase_intention,
                "competitor_or_alternative": analysis.competitor_or_alternative,
                "unmet_needs": analysis.unmet_needs_json or [],
                "quote": rec.cleaned_text[:360],
                "relevance": round(float(sims[int(idx)]), 3),
            }
        )
    return results


def answer_research_question(
    db: Session,
    question: str,
    is_synthetic: bool = False,
    api_key_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Answer a PM discovery question strictly from ingested DB evidence with clickable citations."""
    data_mode = "synthetic" if is_synthetic else "real"
    total_unique = (
        db.query(FeedbackRecord)
        .filter(FeedbackRecord.is_synthetic == is_synthetic, FeedbackRecord.is_duplicate == False)  # noqa: E712
        .count()
    )
    if total_unique == 0:
        return {
            "answer": "No analyzed feedback records exist yet in this mode. Please sync data sources, upload a CSV/Excel file, or switch to Demo Mode.",
            "citations": [],
            "confidence": "Low",
            "caveats": ["0 records in database for current mode."],
            "model_used": "none",
        }

    evidence = _retrieve_relevant_feedback(db, question, is_synthetic=is_synthetic, top_k=8)
    themes = (
        db.query(ThemeCluster)
        .filter(ThemeCluster.data_mode == data_mode)
        .order_by(ThemeCluster.mention_count.desc())
        .limit(8)
        .all()
    )
    opps = (
        db.query(Opportunity)
        .filter(Opportunity.data_mode == data_mode)
        .order_by(Opportunity.overall_score.desc())
        .limit(6)
        .all()
    )
    ctx_doc = db.query(CompanyContextDoc).filter(CompanyContextDoc.status == "synced").first()

    key = (api_key_override or settings.OPENAI_API_KEY or "").strip()
    if key:
        try:
            client = OpenAI(api_key=key)
            evidence_block = "\n".join(
                f"- [Record #{e['feedback_id']} | {e['platform']} | {e['service_category']} | {e['sentiment']} | URL: {e['source_url']}] \"{e['quote']}\""
                for e in evidence
            )
            theme_block = "\n".join(
                f"- {t.name}: {t.mention_count} unique mentions ({t.pct_of_analyzed}%), Confidence={t.confidence_level}, Sources={list((t.source_distribution_json or {}).keys())}"
                for t in themes
            )
            opp_block = "\n".join(
                f"- {o.title} (Score: {o.overall_score}/100, Confidence: {o.confidence_level}): {o.proposed_intervention}"
                for o in opps
            )
            ctx_snippet = ctx_doc.extracted_text[:1500] if ctx_doc else "No company PDF ingested yet."

            sys_msg = (
                "You are an Urban Company Senior UX Researcher & Product Strategist. "
                "Answer ONLY using the provided evidence records, theme stats, and opportunity scores. "
                "NEVER fabricate quotations, sample sizes, or statistics. Cite specific records using [Record #ID - Platform]. "
                "Always note research bias (e.g., silent churn blind spots or single-source caveats) and state confidence."
            )
            user_msg = (
                f"Data Mode: {data_mode.upper()} (Total deduplicated analyzed records: {total_unique})\n\n"
                f"Question: {question}\n\n"
                f"Top Retrieved Evidence:\n{evidence_block}\n\n"
                f"Top Themes:\n{theme_block}\n\n"
                f"Top Prioritized Opportunities:\n{opp_block}\n\n"
                f"Company Context Snippet:\n{ctx_snippet}"
            )
            resp = client.chat.completions.create(
                model=settings.OPENAI_MODEL,
                temperature=0.2,
                messages=[{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
            )
            answer_text = resp.choices[0].message.content or ""
            platforms = {e["platform"] for e in evidence}
            return {
                "answer": answer_text,
                "citations": evidence,
                "confidence": "High" if len(platforms) >= 3 and len(evidence) >= 5 else "Medium",
                "caveats": [
                    f"Based on {total_unique} unique public/imported records ({data_mode} mode).",
                    "Public feedback over-represents extreme experiences and cannot directly measure silent 90-day churn.",
                ],
                "model_used": settings.OPENAI_MODEL,
            }
        except Exception:
            pass

    # Deterministic evidence-backed RAG synthesis fallback
    q_lower = question.lower()
    all_rows = (
        db.query(FeedbackRecord, FeedbackAnalysis)
        .join(FeedbackAnalysis, FeedbackAnalysis.feedback_id == FeedbackRecord.id)
        .options(defer(FeedbackAnalysis.embedding_json))
        .filter(FeedbackRecord.is_synthetic == is_synthetic, FeedbackRecord.is_duplicate == False)  # noqa: E712
        .all()
    )
    platforms_in_ev = sorted({e["platform"] for e in evidence})
    unmet_counter = Counter(u for _, a in all_rows for u in (a.unmet_needs_json or []))
    alt_counter = Counter(a.competitor_or_alternative for _, a in all_rows if a.competitor_or_alternative != "None mentioned")
    cat_neg = Counter(a.service_category for _, a in all_rows if a.sentiment in ("Negative", "Mixed"))

    lines: List[str] = []
    lines.append(f"### Evidence-Backed Synthesis ({total_unique} unique analyzed records, `{data_mode}` mode)\n")

    if "alternative" in q_lower or "instead" in q_lower or "competitor" in q_lower:
        lines.append("**Observed Alternatives Outside Urban Company:**")
        for alt, cnt in alt_counter.most_common(6):
            lines.append(f"- **{alt}**: {cnt} mentions ({round(cnt / total_unique * 100, 1)}% of unique records)")
    elif "category" in q_lower or "categories" in q_lower:
        lines.append("**Service Categories with Highest Negative / Mixed Feedback Volume:**")
        for cat, cnt in cat_neg.most_common(6):
            lines.append(f"- **{cat}**: {cnt} negative/mixed records")
    elif "unmet" in q_lower or "expect" in q_lower or "after" in q_lower:
        lines.append("**Top Expressed Post-Service Expectations & Unmet Needs:**")
        for need, cnt in unmet_counter.most_common(5):
            lines.append(f"- **{need}**: {cnt} mentions")
    elif "opportunit" in q_lower or "build" in q_lower or "retention" in q_lower or "investigate" in q_lower:
        lines.append("**Highest-Scored 90-Day Repeat Opportunities:**")
        for o in opps[:5]:
            lines.append(f"- **{o.title}** — Score **{o.overall_score}/100** (Confidence: {o.confidence_level}) — {o.proposed_intervention}")
    elif "low confidence" in q_lower or "bias" in q_lower or "gap" in q_lower:
        low_themes = [t for t in themes if t.confidence_level == "Low" or t.single_source_flag]
        lines.append("**Low-Confidence / Single-Source Themes Requiring Validation:**")
        if low_themes:
            for t in low_themes:
                lines.append(f"- **{t.name}**: {t.mention_count} mentions, single-source={t.single_source_flag}, confidence={t.confidence_level}")
        else:
            lines.append("- All currently discovered themes appear across multiple sources, though silent 90-day churn remains a primary research blind spot.")
    else:
        lines.append("**Top Observed Patterns Relevant to Your Question:**")
        for t in themes[:4]:
            lines.append(f"- **{t.name}**: {t.mention_count} unique mentions ({t.pct_of_analyzed}%), Confidence: {t.confidence_level}")
        if unmet_counter:
            lines.append("\n**Key Unmet Needs Surfaced:**")
            for need, cnt in unmet_counter.most_common(4):
                lines.append(f"- {need} ({cnt} mentions)")

    lines.append("\n**Directly Supporting Customer Evidence:**")
    for e in evidence[:4]:
        lines.append(f"- **[Record #{e['feedback_id']} · {e['platform']} · {e['service_category']}]**: \"{e['quote']}\"")

    if opps:
        lines.append(f"\n**Recommended Next Validation Action:** {opps[0].validation_experiment}")

    conf = "High" if len(platforms_in_ev) >= 3 and len(evidence) >= 5 else ("Medium" if len(evidence) >= 2 else "Low")
    return {
        "answer": "\n".join(lines),
        "citations": evidence,
        "confidence": conf,
        "caveats": [
            f"Synthesized from {len(evidence)} top matching records across {', '.join(platforms_in_ev) or 'N/A'}.",
            "Local RAG synthesis active (set OPENAI_API_KEY in Settings for full LLM narrative generation).",
            "Public reviews cannot measure silent non-returning customers; pair with a 90-day non-return survey.",
        ],
        "model_used": "local-rag-synthesizer",
    }
