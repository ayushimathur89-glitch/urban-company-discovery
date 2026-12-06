"""Text cleaning, city extraction (strictly explicit), and duplicate / near-duplicate detection."""

import hashlib
import re
from typing import List, Optional, Tuple
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

KNOWN_INDIAN_CITIES = [
    "Bengaluru", "Bangalore", "Mumbai", "Delhi", "New Delhi", "NCR", "Gurgaon", "Gurugram",
    "Noida", "Hyderabad", "Chennai", "Pune", "Kolkata", "Ahmedabad", "Jaipur", "Chandigarh",
    "Lucknow", "Kochi", "Indore", "Thane", "Navi Mumbai", "Surat", "Vadodara", "Nagpur",
    "Coimbatore", "Bhopal", "Patna", "Visakhapatnam", "Ludhiana", "Dubai", "Singapore",
]


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def compute_dedup_hash(text: str) -> str:
    normalized = re.sub(r"[^a-z0-9]", "", clean_text(text).lower())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def extract_explicit_city(text: str) -> Optional[str]:
    """Only return a city if explicitly named in the feedback text. Never infer."""
    if not text:
        return None
    lower = text.lower()
    for city in KNOWN_INDIAN_CITIES:
        if re.search(rf"\b{re.escape(city.lower())}\b", lower):
            if city.lower() == "bangalore":
                return "Bengaluru"
            if city.lower() == "gurgaon":
                return "Gurugram"
            return city
    return None


def detect_near_duplicates(
    candidate_text: str,
    existing_records: List[Tuple[int, str]],
    threshold: float = 0.88,
) -> Optional[int]:
    """Return existing record ID if candidate is a near-duplicate (cosine >= threshold)."""
    cleaned = clean_text(candidate_text)
    if not cleaned or len(cleaned) < 25 or not existing_records:
        return None
    texts = [cleaned] + [clean_text(t) for _, t in existing_records]
    try:
        vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
        matrix = vectorizer.fit_transform(texts)
        sims = cosine_similarity(matrix[0:1], matrix[1:]).flatten()
        best_idx = int(sims.argmax())
        if sims[best_idx] >= threshold:
            return existing_records[best_idx][0]
    except Exception:
        return None
    return None
