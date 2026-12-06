"""AI-Powered Customer Intelligence Pipeline (OpenAI LLM + strictly-grounded Local NLP fallback)."""

from datetime import datetime
import json
import re
from typing import Any, Dict, List, Optional

import numpy as np
from openai import OpenAI
from sklearn.feature_extraction.text import HashingVectorizer
from sqlalchemy.orm import Session

from ..config import settings
from ..models import FeedbackAnalysis, FeedbackRecord

JOURNEY_STAGES = [
    "Need Recognition",
    "Discovery",
    "Consideration",
    "Booking",
    "Service Delivery",
    "Post-Service",
    "Repeat Purchase",
    "Churn",
    "Advocacy",
]

SERVICE_CATEGORIES = [
    "AC & Appliance Repair",
    "Salon & Beauty",
    "Spa & Massage",
    "Home Cleaning & Pest Control",
    "Plumbing, Electrical & Carpentry",
    "Painting & Home Upgrades",
    "Native Water Purifier & Smart Locks",
    "General / Unspecified",
]

_HASH_VEC = HashingVectorizer(n_features=64, alternate_sign=False, norm="l2", ngram_range=(1, 2))


def compute_local_embedding(text: str) -> List[float]:
    vec = _HASH_VEC.transform([text]).toarray()[0]
    return [round(float(x), 4) for x in vec]


def _get_openai_client(api_key_override: Optional[str] = None) -> Optional[OpenAI]:
    key = (api_key_override or settings.OPENAI_API_KEY or "").strip()
    if not key:
        return None
    return OpenAI(api_key=key)


def _compute_openai_embedding(client: OpenAI, text: str) -> List[float]:
    resp = client.embeddings.create(model=settings.OPENAI_EMBEDDING_MODEL, input=text[:4000])
    return [float(x) for x in resp.data[0].embedding]


def _analyze_with_openai(client: OpenAI, record: FeedbackRecord) -> Dict[str, Any]:
    system_prompt = """You are a Senior UX Researcher & Product Data Scientist analyzing Urban Company customer feedback.
Goal: Understand 90-day repeat booking drivers, retention barriers, post-service expectations, and alternatives.
CRITICAL RULES:
1. Never invent demographic attributes (city, household_type, acquisition_channel, customer_type, price_sensitivity, service_frequency). Use "Unknown" unless explicitly stated in the feedback text.
2. Only state a root_cause when directly supported by evidence in the text; otherwise set root_cause="Insufficient evidence in text" and root_cause_supported=false.
3. Classify journey_stages as a non-empty array chosen strictly from:
["Need Recognition", "Discovery", "Consideration", "Booking", "Service Delivery", "Post-Service", "Repeat Purchase", "Churn", "Advocacy"].
4. Output valid JSON matching the exact requested keys."""

    user_prompt = f"""Platform: {record.platform}
Rating: {record.rating if record.rating is not None else 'Not provided'}
Title: {record.title or 'None'}
Feedback Text: {record.cleaned_text}

Return JSON with keys:
- sentiment: one of "Positive", "Negative", "Neutral", "Mixed"
- customer_intent: concise string
- service_category: one of {SERVICE_CATEGORIES}
- journey_stages: list of strings from {JOURNEY_STAGES}
- primary_issue_or_motivation: concise string
- customer_expectation: concise string
- pain_point: concise string (or "None reported")
- root_cause: evidence-backed string or "Insufficient evidence in text"
- root_cause_supported: boolean
- root_cause_evidence_quote: verbatim short quote supporting root cause or ""
- competitor_or_alternative: mentioned competitor/local technician/neighbour/WhatsApp group/Google/etc. or "None mentioned"
- repurchase_intention: one of "High", "Medium", "Low", "Churn / Will Not Return", "Unknown"
- churn_signals: list of strings
- retention_drivers: list of strings
- unmet_needs: list of strings
- emotional_state: concise string (e.g., "Frustrated", "Satisfied", "Anxious", "Delighted", "Disappointed", "Betrayed", "Neutral")
- experience_type: "Actual Experience" or "Hypothetical Opinion"
- customer_type: "First-time", "Repeat", or "Unknown"
- price_sensitivity: "High", "Medium", "Low", or "Unknown"
- household_type: explicit household context or "Unknown"
- acquisition_channel: explicit channel or "Unknown"
- service_frequency: explicit frequency (e.g. "Monthly", "Seasonal", "One-off") or "Unknown"
- confidence_score: float 0.0 to 1.0"""

    resp = client.chat.completions.create(
        model=settings.OPENAI_MODEL,
        response_format={"type": "json_object"},
        temperature=0.1,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    parsed = json.loads(resp.choices[0].message.content or "{}")
    parsed["ai_model_used"] = settings.OPENAI_MODEL
    try:
        parsed["embedding"] = _compute_openai_embedding(client, record.cleaned_text)
    except Exception:
        parsed["embedding"] = compute_local_embedding(record.cleaned_text)
    return parsed


def _analyze_with_local_nlp(record: FeedbackRecord) -> Dict[str, Any]:
    """Evidence-grounded deterministic NLP analyzer when OpenAI API key is absent."""
    text = f"{record.title} {record.cleaned_text}".strip()
    lower = text.lower()

    # 1. Service category detection
    category = "General / Unspecified"
    cat_rules = [
        ("Native Water Purifier & Smart Locks", ["native", "water purifier", "ro purifier", "smart lock", "ro service"]),
        ("AC & Appliance Repair", ["ac ", "air conditioner", "fridge", "refrigerator", "washing machine", "microwave", "geyser", "appliance", "tv ", "chimney", "gas refill", "pcb", "compressor"]),
        ("Salon & Beauty", ["salon", "haircut", "waxing", "facial", "manicure", "pedicure", "makeup", "threading", "grooming", "beautician"]),
        ("Spa & Massage", ["massage", "spa", "therapy", "therapist"]),
        ("Home Cleaning & Pest Control", ["cleaning", "bathroom", "kitchen", "sofa", "carpet", "deep clean", "pest", "cockroach", "termite", "bedbug", "maid", "instahelp"]),
        ("Plumbing, Electrical & Carpentry", ["plumber", "plumbing", "electrician", "wiring", "tap", "leak", "carpenter", "drill", "switch", "door"]),
        ("Painting & Home Upgrades", ["paint", "painting", "waterproofing", "wall", "renovation"]),
    ]
    for cat_name, kws in cat_rules:
        if any(kw in lower for kw in kws):
            category = cat_name
            break

    # 2. Sentiment
    pos_words = ["great", "excellent", "professional", "polite", "punctual", "clean", "satisfied", "recommend", "awesome", "convenient", "best", "smooth", "quick", "trust", "reliable", "impressed", "love", "happy", "neat"]
    neg_words = ["worst", "terrible", "pathetic", "scam", "fraud", "damaged", "broke", "broken", "overcharged", "extra charge", "hidden", "cancelled", "late", "rude", "refund", "no response", "bot", "useless", "unprofessional", "never again", "uninstall", "cheated", "expensive", "poor", "waste", "horrible", "nightmare"]
    pos_hits = sum(1 for w in pos_words if w in lower)
    neg_hits = sum(1 for w in neg_words if w in lower)

    if pos_hits > 0 and neg_hits > 0:
        sentiment = "Mixed"
    elif record.rating is not None:
        if record.rating >= 4 and neg_hits == 0:
            sentiment = "Positive"
        elif record.rating <= 2 and pos_hits == 0:
            sentiment = "Negative"
        elif pos_hits > neg_hits:
            sentiment = "Mixed" if neg_hits > 0 else "Positive"
        elif neg_hits > pos_hits:
            sentiment = "Mixed" if pos_hits > 0 else "Negative"
        else:
            sentiment = "Neutral"
    else:
        if neg_hits > pos_hits:
            sentiment = "Negative"
        elif pos_hits > neg_hits:
            sentiment = "Positive"
        else:
            sentiment = "Neutral"

    # 3. Journey stages (multi-label)
    stages: List[str] = []
    if any(k in lower for k in ["needed", "broke down", "stopped working", "emergency", "summer", "monsoon", "before guests", "monthly", "seasonal", "urgent", "wedding", "moving in"]):
        stages.append("Need Recognition")
    if any(k in lower for k in ["searched", "heard about", "saw ad", "friend suggested", "discovered", "found on google"]):
        stages.append("Discovery")
    if any(k in lower for k in ["compared", "local", "neighbour", "whatsapp group", "instead of", "cheaper outside", "before booking", "reviews"]):
        stages.append("Consideration")
    if any(k in lower for k in ["booked", "slot", "rescheduled", "cancelled", "availability", "no slot", "app ui", "checkout", "quote", "visiting fee"]):
        stages.append("Booking")
    if any(k in lower for k in ["technician", "professional", "beautician", "arrived", "work", "inspection", "damaged", "quality", "hygiene", "polite", "rude", "upsell", "spare part"]):
        stages.append("Service Delivery")
    if any(k in lower for k in ["warranty", "guarantee", "after service", "follow up", "follow-up", "refund", "complaint", "support", "ticket", "bot", "reminder", "history", "invoice", "stopped working again"]):
        stages.append("Post-Service")
    if any(k in lower for k in ["book again", "booked again", "every month", "regular", "repeat", "rebook", "same technician", "next time", "subscribed", "plus membership"]):
        stages.append("Repeat Purchase")
    if any(k in lower for k in ["never again", "won't use", "will not book", "switched to", "deleted app", "uninstall", "going back to local", "never booking", "lost a customer"]):
        stages.append("Churn")
    if any(k in lower for k in ["recommend", "warn", "avoid", "tell everyone", "must try", "beware"]):
        stages.append("Advocacy")
    if not stages:
        stages.append("Service Delivery")

    # 4. Alternatives / Competitors
    alt_patterns = [
        ("Local technician / independent professional", ["local technician", "local electrician", "local plumber", "local ac", "local mechanic", "local guy", "local vendor", "independent", "neighbourhood technician", "nearby shop"]),
        ("Society WhatsApp group / Neighbours", ["whatsapp group", "society group", "neighbour", "neighbor", "watchman", "guard"]),
        ("Family & Friends referral", ["friend", "family", "relative", "colleague"]),
        ("Local salon / parlour", ["local salon", "local parlour", "nearby parlour"]),
        ("NoBroker / Justdial / Google Search", ["nobroker", "justdial", "google search", "sulekha", "housejoy", "yes madam", "yesmadam"]),
        ("Brand authorized service center", ["brand service", "lg service", "samsung service", "daikin", "voltas", "authorized service"]),
    ]
    competitor = "None mentioned"
    for label, kws in alt_patterns:
        if any(kw in lower for kw in kws):
            competitor = label
            break

    # 5. Pain points, expectations, unmet needs, churn signals, retention drivers
    churn_signals: List[str] = []
    retention_drivers: List[str] = []
    unmet_needs: List[str] = []

    if any(k in lower for k in ["never again", "will not", "won't book", "uninstall", "deleted", "never booking", "last time"]):
        churn_signals.append("Explicit intent to stop using Urban Company")
    if any(k in lower for k in ["local", "cheaper outside", "direct number", "took his number", "switched"]):
        churn_signals.append("Disintermediation / switching to local provider")
    if any(k in lower for k in ["extra charge", "inflated", "overcharged", "spare part", "upsell", "visiting charge"]):
        churn_signals.append("Price shock / unexpected add-on charges")
    if any(k in lower for k in ["refund", "chatbot", "bot", "no resolution", "customer care", "support"]):
        churn_signals.append("Unresolved post-service support / refund friction")
    if any(k in lower for k in ["cancelled", "no show", "didn't show", "no professional", "unavailable", "rescheduled"]):
        churn_signals.append("Slot unreliability / cancellations")

    if any(k in lower for k in ["on time", "punctual", "hygiene", "neat", "polite", "professional", "background verified", "safe"]):
        retention_drivers.append("Verified professionalism, safety, and hygiene standards")
    if any(k in lower for k in ["convenient", "easy to book", "transparent", "app", "fixed rate"]):
        retention_drivers.append("App convenience and upfront rate card")
    if any(k in lower for k in ["same technician", "rebook", "favorite", "regular"]):
        retention_drivers.append("Continuity with a trusted professional")
    if any(k in lower for k in ["warranty", "rework", "fixed immediately", "free revisit"]):
        retention_drivers.append("Accountability and post-service warranty honor")

    if any(k in lower for k in ["same technician", "same person", "choose technician", "prefer the same"]):
        unmet_needs.append("Ability to reliably rebook the exact preferred technician")
    if any(k in lower for k in ["warranty", "guarantee", "stopped working after", "7 days", "30 days"]):
        unmet_needs.append("Transparent, friction-free post-service warranty & rework coverage")
    if any(k in lower for k in ["follow up", "follow-up", "check in", "reminder", "maintenance", "schedule", "history"]):
        unmet_needs.append("Proactive post-service follow-up, service history & maintenance reminders")
    if any(k in lower for k in ["human", "escalat", "customer support", "bot", "talk to someone"]):
        unmet_needs.append("Accessible human resolution for damage, safety, or billing disputes")
    if any(k in lower for k in ["rate card", "price", "overcharged", "hidden", "estimate", "spare part"]):
        unmet_needs.append("Upfront itemized pricing including spare parts before work begins")
    if any(k in lower for k in ["bundle", "subscription", "package", "annual", "amc"]):
        unmet_needs.append("Predictable recurring maintenance plans / AMC bundles")

    # 6. Root cause (ONLY when evidence markers exist)
    root_cause = "Insufficient evidence in text"
    root_cause_supported = False
    root_cause_quote = ""
    causal_match = re.search(r"([^.]*\b(?:because|due to|after the|resulted in|caused|since they|when the technician|no human)\b[^.]*\.?)", record.cleaned_text, re.IGNORECASE)
    if causal_match:
        root_cause_supported = True
        root_cause_quote = causal_match.group(1).strip()[:280]
        root_cause = f"Observed in feedback: {root_cause_quote}"
    elif "bot" in lower and ("support" in lower or "refund" in lower):
        root_cause_supported = True
        root_cause = "Automated support bot blocked dispute resolution"
        root_cause_quote = record.cleaned_text[:240]
    elif "damaged" in lower or "broke" in lower:
        root_cause_supported = True
        root_cause = "Appliance/property damage during technician visit without accountability"
        root_cause_quote = record.cleaned_text[:240]

    # 7. Primary issue / motivation & expectation
    if sentiment == "Positive":
        primary_issue = retention_drivers[0] if retention_drivers else "Satisfactory booking and service execution"
        expectation = "Consistent professional quality and repeat reliability on future bookings"
        pain_point = "None reported"
    else:
        primary_issue = churn_signals[0] if churn_signals else "Service quality, pricing, or support breakdown"
        expectation = unmet_needs[0] if unmet_needs else "Transparent pricing, reliable arrival, and accountable post-service support"
        pain_point = primary_issue

    # 8. Repurchase intention
    if "Churn" in stages or any(k in lower for k in ["never again", "uninstall", "won't use", "will not book"]):
        repurchase = "Churn / Will Not Return"
    elif "Repeat Purchase" in stages or (sentiment == "Positive" and any(k in lower for k in ["again", "regular", "every month", "always"])):
        repurchase = "High"
    elif sentiment == "Positive":
        repurchase = "Medium"
    elif sentiment in ("Negative", "Mixed") and neg_hits >= 2:
        repurchase = "Low"
    else:
        repurchase = "Unknown"

    # 9. Emotional state
    if any(k in lower for k in ["scam", "fraud", "cheated", "furious", "nightmare"]):
        emotion = "Anger / Betrayal"
    elif any(k in lower for k in ["disappointed", "frustrated", "annoyed", "waste", "helpless"]):
        emotion = "Frustrated / Disappointed"
    elif any(k in lower for k in ["worried", "unsafe", "scared", "anxious"]):
        emotion = "Anxious / Distrustful"
    elif any(k in lower for k in ["love", "awesome", "delighted", "impressed", "amazing"]):
        emotion = "Delighted / Reassured"
    elif sentiment == "Positive":
        emotion = "Satisfied"
    else:
        emotion = "Neutral"

    # 10. Actual vs Hypothetical
    exp_type = "Hypothetical Opinion" if any(k in lower for k in ["thinking of booking", "should i book", "anyone tried", "planning to use", "hypothetically"]) and not any(k in lower for k in ["booked", "technician came", "visited", "paid", "my ac", "my fridge"]) else "Actual Experience"

    # 11. Explicit segmentation ONLY (never infer!)
    customer_type = "Unknown"
    if any(k in lower for k in ["first time", "first-time", "1st time", "new user"]):
        customer_type = "First-time"
    elif any(k in lower for k in ["repeat", "multiple times", "using since", "regular customer", "last 2 years", "every month", "always book", "booked again", "many times"]):
        customer_type = "Repeat"

    price_sens = "Unknown"
    if any(k in lower for k in ["expensive", "overpriced", "cheaper outside", "budget", "too costly", "high price"]):
        price_sens = "High"
    elif any(k in lower for k in ["worth the price", "happy to pay", "don't mind paying"]):
        price_sens = "Low"

    household = "Unknown"
    if any(k in lower for k in ["family", "kids", "elderly", "parents"]):
        household = "Family household (explicitly mentioned)"
    elif any(k in lower for k in ["bachelor", "flatmate", "pg ", "hostel", "living alone"]):
        household = "Single / Shared flat (explicitly mentioned)"

    freq = "Unknown"
    if any(k in lower for k in ["every month", "monthly"]):
        freq = "Monthly"
    elif any(k in lower for k in ["every 3 months", "quarterly", "seasonal", "every summer", "twice a year"]):
        freq = "Seasonal / Quarterly"
    elif any(k in lower for k in ["weekly", "every week"]):
        freq = "Weekly"

    acq = "Unknown"
    if "ad " in lower or "instagram" in lower or "youtube" in lower:
        acq = "Social / Ad (mentioned)"
    elif "friend recommended" in lower or "referred" in lower:
        acq = "Word-of-mouth referral (mentioned)"

    intent = "Share service complaint & seek resolution" if sentiment == "Negative" else (
        "Share repeat experience / recommendation" if sentiment == "Positive" else "Evaluate or discuss Urban Company experience"
    )

    return {
        "sentiment": sentiment,
        "customer_intent": intent,
        "service_category": category,
        "journey_stages": stages,
        "primary_issue_or_motivation": primary_issue,
        "customer_expectation": expectation,
        "pain_point": pain_point,
        "root_cause": root_cause,
        "root_cause_supported": root_cause_supported,
        "root_cause_evidence_quote": root_cause_quote,
        "competitor_or_alternative": competitor,
        "repurchase_intention": repurchase,
        "churn_signals": churn_signals,
        "retention_drivers": retention_drivers,
        "unmet_needs": unmet_needs,
        "emotional_state": emotion,
        "experience_type": exp_type,
        "customer_type": customer_type,
        "price_sensitivity": price_sens,
        "household_type": household,
        "acquisition_channel": acq,
        "service_frequency": freq,
        "confidence_score": 0.78 if (pos_hits + neg_hits) >= 2 else 0.62,
        "ai_model_used": "local-nlp-analyzer",
        "embedding": compute_local_embedding(record.cleaned_text),
    }


def analyze_records(
    db: Session,
    is_synthetic: bool = False,
    limit: int = 200,
    reanalyze: bool = False,
    api_key_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Run AI analysis incrementally on un-analyzed (or all) feedback records."""
    query = db.query(FeedbackRecord).filter(FeedbackRecord.is_synthetic == is_synthetic)
    if not reanalyze:
        analyzed_ids = {r[0] for r in db.query(FeedbackAnalysis.feedback_id).all()}
        if analyzed_ids:
            query = query.filter(~FeedbackRecord.id.in_(analyzed_ids))
    records = query.order_by(FeedbackRecord.id.asc()).limit(limit).all()

    client = _get_openai_client(api_key_override)
    processed = 0
    errors = 0
    model_used = settings.OPENAI_MODEL if client else "local-nlp-analyzer"

    # Compute semantic embeddings in batches. The prior implementation defined an
    # OpenAI embedding helper but always stored local hashing vectors, so clustering
    # never received the configured semantic embeddings.
    embedding_map: Dict[int, List[float]] = {}
    if client and records:
        for offset in range(0, len(records), 100):
            batch = records[offset : offset + 100]
            try:
                response = client.embeddings.create(
                    model=settings.OPENAI_EMBEDDING_MODEL,
                    input=[(r.cleaned_text or r.title or " ")[:4000] for r in batch],
                )
                for item in response.data:
                    if 0 <= item.index < len(batch):
                        embedding_map[batch[item.index].id] = [float(v) for v in item.embedding]
            except Exception:
                # Fall back per record to deterministic local embeddings below.
                continue

    existing_map = (
        {a.feedback_id: a for a in db.query(FeedbackAnalysis).all()} if reanalyze else {}
    )

    for rec in records:
        try:
            if client:
                try:
                    res = _analyze_with_openai(client, rec)
                except Exception:
                    res = _analyze_with_local_nlp(rec)
            else:
                res = _analyze_with_local_nlp(rec)

            analysis = existing_map.get(rec.id)
            if analysis is None:
                analysis = FeedbackAnalysis(feedback_id=rec.id)
                db.add(analysis)

            analysis.sentiment = res.get("sentiment", "Neutral")
            analysis.customer_intent = res.get("customer_intent", "")
            analysis.service_category = res.get("service_category", "General / Unspecified")
            stages = [s for s in (res.get("journey_stages") or []) if s in JOURNEY_STAGES]
            analysis.journey_stages_json = stages or ["Service Delivery"]
            analysis.primary_issue_or_motivation = res.get("primary_issue_or_motivation", "")
            analysis.customer_expectation = res.get("customer_expectation", "")
            analysis.pain_point = res.get("pain_point", "")
            analysis.root_cause = res.get("root_cause", "Insufficient evidence in text")
            analysis.root_cause_supported = bool(res.get("root_cause_supported", False))
            analysis.root_cause_evidence_quote = res.get("root_cause_evidence_quote", "")
            analysis.competitor_or_alternative = res.get("competitor_or_alternative", "None mentioned")
            analysis.repurchase_intention = res.get("repurchase_intention", "Unknown")
            analysis.churn_signals_json = res.get("churn_signals") or []
            analysis.retention_drivers_json = res.get("retention_drivers") or []
            analysis.unmet_needs_json = res.get("unmet_needs") or []
            analysis.emotional_state = res.get("emotional_state", "Neutral")
            analysis.experience_type = res.get("experience_type", "Actual Experience")
            analysis.customer_type = res.get("customer_type", "Unknown")
            analysis.price_sensitivity = res.get("price_sensitivity", "Unknown")
            analysis.household_type = res.get("household_type", "Unknown")
            analysis.acquisition_channel = res.get("acquisition_channel", "Unknown")
            analysis.service_frequency = res.get("service_frequency", "Unknown")
            analysis.confidence_score = float(res.get("confidence_score", 0.72))
            analysis.ai_model_used = res.get("ai_model_used", model_used)
            analysis.analyzed_at = datetime.utcnow()
            analysis.embedding_json = embedding_map.get(rec.id) or res.get("embedding") or compute_local_embedding(rec.cleaned_text)
            processed += 1
            if processed % 500 == 0:
                db.commit()
        except Exception:
            errors += 1

    db.commit()
    return {"processed": processed, "errors": errors, "model_used": model_used}
