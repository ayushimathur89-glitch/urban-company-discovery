"""Semantic Theme Discovery & Pattern Identification Engine."""

from collections import Counter, defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session, defer

from ..models import FeedbackAnalysis, FeedbackRecord, FeedbackThemeLink, ThemeCluster

SEED_THEMES: List[Dict[str, Any]] = [
    {
        "name": "Unexpected Additional Charges & Price Opacity",
        "description": "Customers report unexpected add-on fees, spare-part markups, or total bills exceeding upfront app estimates.",
        "keywords": ["extra charge", "additional charge", "overcharged", "hidden", "spare part", "inflated", "upsell", "visiting fee", "visiting charge", "bill"],
    },
    {
        "name": "High Service Pricing vs Local Alternatives",
        "description": "Perceived cost premium relative to neighbourhood technicians, local salons, or independent professionals.",
        "keywords": ["expensive", "overpriced", "costly", "cheaper outside", "local technician", "rate card", "price", "high pricing"],
    },
    {
        "name": "Poor Service Quality & Rework Issues",
        "description": "Incomplete fixes, recurring faults shortly after service, or substandard execution.",
        "keywords": ["poor quality", "stopped working", "not fixed", "half done", "rushed", "worst service", "bad job", "problem came back", "leak again"],
    },
    {
        "name": "Technician Professionalism, Hygiene & Safety",
        "description": "Comments on technician behavior, punctuality, hygiene, background verification, and in-home trust.",
        "keywords": ["polite", "professional", "hygiene", "neat", "rude", "unprofessional", "verified", "safe", "trust", "behavior", "attitude"],
    },
    {
        "name": "Late Arrivals, Cancellations & Slot Unavailability",
        "description": "Last-minute partner cancellations, delayed arrivals, rescheduling loops, and missing slot availability.",
        "keywords": ["late", "cancelled", "canceled", "rescheduled", "no show", "didn't arrive", "no slot", "unavailable", "waiting"],
    },
    {
        "name": "Difficult Refunds & Automated Bot Support",
        "description": "Friction obtaining refunds, closed tickets without resolution, and inability to reach human customer support.",
        "keywords": ["refund", "chatbot", "bot", "customer support", "customer care", "no response", "ticket closed", "escalation", "helpless"],
    },
    {
        "name": "Damage to Household Appliances & Property",
        "description": "Accidental damage to ACs, refrigerators, furniture, or interiors during inspection or service without accountability.",
        "keywords": ["damaged", "broke", "broken", "scratch", "short circuit", "burnt", "destroyed", "compensation", "consumer court"],
    },
    {
        "name": "Warranty & Service Guarantee Friction",
        "description": "Expectations and disputes around post-service warranty periods, free revisits, and guarantee enforcement.",
        "keywords": ["warranty", "guarantee", "revisit", "30 days", "7 days", "claim", "refused revisit"],
    },
    {
        "name": "Inconsistent Experience Across Bookings",
        "description": "Sharp variance in service quality between one Urban Company booking and the next depending on assigned partner.",
        "keywords": ["inconsistent", "hit or miss", "depends on technician", "last time was good", "lottery", "sometimes good"],
    },
    {
        "name": "Lack of Post-Service Follow-Up & Maintenance Tracking",
        "description": "Absence of proactive post-service check-ins, digital service history, or preventive maintenance reminders.",
        "keywords": ["follow up", "follow-up", "reminder", "history", "maintenance", "schedule", "check in", "after service"],
    },
    {
        "name": "Preference for Local Technicians & Off-Platform Disintermediation",
        "description": "Customers switching to society WhatsApp referrals, direct technician phone numbers, or local shops for repeat needs.",
        "keywords": ["whatsapp group", "neighbour", "local guy", "direct number", "his number", "outside app", "local plumber", "local electrician", "local salon"],
    },
    {
        "name": "Repeat Booking Friction & Technician Continuity",
        "description": "Difficulty rebooking the exact same trusted professional or friction during repeat booking workflows.",
        "keywords": ["same technician", "same person", "rebook", "favorite", "prefer same", "different person every time", "repeat booking"],
    },
]


def _compute_confidence(mention_count: int, source_count: int, total_unique: int) -> Tuple[float, str]:
    if total_unique == 0:
        return 0.0, "Low"
    vol_score = min(1.0, mention_count / max(4.0, total_unique * 0.2))
    div_score = min(1.0, source_count / 3.0)
    score = round(0.55 * div_score + 0.45 * vol_score, 2)
    if score >= 0.72 and source_count >= 2 and mention_count >= 3:
        level = "High"
    elif score >= 0.45 and mention_count >= 2:
        level = "Medium"
    else:
        level = "Low"
    return score, level


def _trend_from_dates(dates: List[Optional[datetime]]) -> Tuple[str, List[Dict[str, Any]]]:
    dated = [d for d in dates if d is not None]
    if not dated:
        return "stable", []
    buckets: Counter = Counter()
    for d in dated:
        buckets[d.strftime("%Y-%m")] += 1
    ordered = sorted(buckets.items())
    series = [{"period": k, "mentions": v} for k, v in ordered]
    if len(ordered) >= 2:
        first_half = sum(v for _, v in ordered[: len(ordered) // 2])
        second_half = sum(v for _, v in ordered[len(ordered) // 2 :])
        if second_half > first_half * 1.25:
            return "increasing", series
        if second_half < first_half * 0.75:
            return "decreasing", series
    return "stable", series


def discover_and_cluster_themes(db: Session, is_synthetic: bool = False) -> List[ThemeCluster]:
    """Cluster deduplicated analyzed feedback into seed + emerging semantic themes."""
    data_mode = "synthetic" if is_synthetic else "real"

    # Clear previous clusters for this data_mode
    old_themes = db.query(ThemeCluster).filter(ThemeCluster.data_mode == data_mode).all()
    old_ids = [t.id for t in old_themes]
    if old_ids:
        db.query(FeedbackThemeLink).filter(FeedbackThemeLink.theme_id.in_(old_ids)).delete(synchronize_session=False)
        db.query(ThemeCluster).filter(ThemeCluster.id.in_(old_ids)).delete(synchronize_session=False)
        db.commit()
        db.expire_all()

    rows = (
        db.query(FeedbackRecord, FeedbackAnalysis)
        .join(FeedbackAnalysis, FeedbackAnalysis.feedback_id == FeedbackRecord.id)
        .options(defer(FeedbackAnalysis.embedding_json))
        .filter(
            FeedbackRecord.is_synthetic == is_synthetic,
            FeedbackRecord.is_duplicate == False,  # noqa: E712 Deduplicate before calculating counts!
        )
        .all()
    )
    if not rows:
        return []

    total_unique = len(rows)

    # 1. Assign records to seed themes via semantic + keyword similarity
    theme_buckets: Dict[str, List[Tuple[FeedbackRecord, FeedbackAnalysis, float]]] = defaultdict(list)
    unassigned: List[Tuple[FeedbackRecord, FeedbackAnalysis]] = []

    # Prepare TF-IDF embeddings for semantic matching against seed descriptions
    seed_texts = [f"{t['name']}. {t['description']} {' '.join(t['keywords'])}" for t in SEED_THEMES]
    rec_texts = [f"{r.title} {r.cleaned_text} {a.pain_point} {a.primary_issue_or_motivation}" for r, a in rows]

    vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", max_features=3000)
    tfidf = vec.fit_transform(seed_texts + rec_texts)
    seed_mat = tfidf[: len(SEED_THEMES)]
    rec_mat = tfidf[len(SEED_THEMES) :]
    sim_matrix = cosine_similarity(rec_mat, seed_mat)

    for idx, (rec, analysis) in enumerate(rows):
        lower = f"{rec.title} {rec.cleaned_text}".lower()
        matched_any = False
        for t_idx, seed in enumerate(SEED_THEMES):
            kw_hits = sum(1 for kw in seed["keywords"] if kw in lower)
            sem_sim = float(sim_matrix[idx, t_idx])
            score = sem_sim + 0.12 * kw_hits
            if kw_hits >= 1 or sem_sim >= 0.18:
                theme_buckets[seed["name"]].append((rec, analysis, round(min(1.0, score), 3)))
                matched_any = True
        if not matched_any:
            unassigned.append((rec, analysis))

    # 2. Discover emerging themes from remaining / cross-cutting feedback using KMeans on TF-IDF / embeddings
    emerging_clusters: List[Dict[str, Any]] = []
    if len(unassigned) >= 3:
        sample_unassigned = unassigned[:1500]
        n_clusters = min(3, max(1, len(sample_unassigned) // 3))
        # Prefer stored OpenAI semantic embeddings when every member has a
        # compatible vector. Fall back to TF-IDF for mixed/missing embeddings.
        vectors = [a.embedding_json for _, a in sample_unassigned]
        use_embeddings = bool(vectors) and all(
            isinstance(v, list) and len(v) > 0 and len(v) == len(vectors[0])
            for v in vectors
        )
        if use_embeddings:
            try:
                mat = np.asarray(vectors, dtype=float)
                use_embeddings = mat.ndim == 2 and np.isfinite(mat).all() and np.any(mat)
            except (TypeError, ValueError):
                use_embeddings = False
        if not use_embeddings:
            try:
                u_vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", max_features=128)
                mat = u_vec.fit_transform([r.cleaned_text for r, _ in sample_unassigned]).toarray()
            except Exception:
                mat = np.zeros((0, 1))
        if mat.shape[0] >= n_clusters and np.any(mat):
            km = KMeans(n_clusters=n_clusters, random_state=42, n_init=5)
            labels = km.fit_predict(mat)
            for c_id in range(n_clusters):
                members = [sample_unassigned[i] for i, lbl in enumerate(labels) if lbl == c_id]
                if not members:
                    continue
                # Extract top distinguishing phrases via TF-IDF
                sub_texts = [m[0].cleaned_text for m in members]
                try:
                    sub_vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", max_features=8)
                    sub_matrix = sub_vec.fit_transform(sub_texts)
                    term_scores = np.asarray(sub_matrix.mean(axis=0)).ravel()
                    feature_names = sub_vec.get_feature_names_out()
                    top_indices = term_scores.argsort()[::-1][:4]
                    top_terms = [feature_names[i] for i in top_indices]
                except Exception:
                    top_terms = ["Customer Experience"]
                emerging_clusters.append(
                    {
                        "name": f"Emerging: {' / '.join(t.title() for t in top_terms[:3])}",
                        "description": f"AI-discovered cluster from {len(members)} feedback records sharing semantic patterns around {', '.join(top_terms)}.",
                        "members": [(r, a, 0.72) for r, a in members],
                    }
                )

    created_themes: List[ThemeCluster] = []

    def _build_theme(
        name: str,
        description: str,
        members: List[Tuple[FeedbackRecord, FeedbackAnalysis, float]],
        is_seed: bool,
        is_emerging: bool,
    ) -> Optional[ThemeCluster]:
        if not members:
            return None
        # Deduplicate by feedback ID
        seen_ids = set()
        unique_members = []
        for r, a, sim in members:
            if r.id not in seen_ids:
                seen_ids.add(r.id)
                unique_members.append((r, a, sim))

        mention_count = len(unique_members)
        unique_authors = len({f"{r.platform}:{r.author}" for r, _, _ in unique_members})
        pct = round((mention_count / total_unique) * 100.0, 1)

        sent_dist = Counter(a.sentiment for _, a, _ in unique_members)
        src_dist = Counter(r.platform for r, _, _ in unique_members)
        cat_dist = Counter(a.service_category for _, a, _ in unique_members)

        conf_score, conf_level = _compute_confidence(mention_count, len(src_dist), total_unique)
        trend_dir, trend_series = _trend_from_dates([r.published_at or r.collected_at for r, _, _ in unique_members])

        # Contradictory examples: positive vs negative inside the same theme
        pos_ex = [
            {"id": r.id, "platform": r.platform, "quote": r.cleaned_text[:240], "url": r.source_url}
            for r, a, _ in unique_members
            if a.sentiment == "Positive"
        ][:2]
        neg_ex = [
            {"id": r.id, "platform": r.platform, "quote": r.cleaned_text[:240], "url": r.source_url}
            for r, a, _ in unique_members
            if a.sentiment == "Negative"
        ][:2]
        contradictory = []
        if pos_ex and neg_ex:
            contradictory = [{"positive": pos_ex[0], "negative": neg_ex[0]}]

        # Root cause patterns supported by evidence
        rc_list = [a.root_cause for _, a, _ in unique_members if a.root_cause_supported and a.root_cause]
        sub_themes = list({a.primary_issue_or_motivation for _, a, _ in unique_members if a.primary_issue_or_motivation})[:5]

        quotes = [
            {
                "feedback_id": r.id,
                "platform": r.platform,
                "author": r.author,
                "rating": r.rating,
                "sentiment": a.sentiment,
                "service_category": a.service_category,
                "text": r.cleaned_text[:340],
                "source_url": r.source_url,
            }
            for r, a, _ in sorted(unique_members, key=lambda x: x[2], reverse=True)[:6]
        ]

        cluster = ThemeCluster(
            name=name,
            description=description,
            is_seed_hypothesis=is_seed,
            is_emerging=is_emerging,
            trend_direction=trend_dir,
            mention_count=mention_count,
            unique_customer_count=unique_authors,
            pct_of_analyzed=pct,
            confidence_score=conf_score,
            confidence_level=conf_level,
            single_source_flag=len(src_dist) <= 1,
            sentiment_distribution_json=dict(sent_dist),
            source_distribution_json=dict(src_dist),
            category_distribution_json=dict(cat_dist),
            sub_themes_json=sub_themes,
            root_cause_patterns_json=list(dict.fromkeys(rc_list))[:5],
            contradictory_examples_json=contradictory,
            representative_quotes_json=quotes,
            trend_over_time_json=trend_series,
            data_mode=data_mode,
            updated_at=datetime.utcnow(),
        )
        db.add(cluster)
        db.flush()
        for r, _, sim in unique_members:
            db.add(FeedbackThemeLink(feedback_id=r.id, theme_id=cluster.id, similarity_score=sim))
        return cluster

    for seed in SEED_THEMES:
        members = theme_buckets.get(seed["name"], [])
        if members:
            c = _build_theme(seed["name"], seed["description"], members, is_seed=True, is_emerging=False)
            if c:
                created_themes.append(c)

    for em in emerging_clusters:
        c = _build_theme(em["name"], em["description"], em["members"], is_seed=False, is_emerging=True)
        if c:
            created_themes.append(c)

    db.commit()
    return created_themes
