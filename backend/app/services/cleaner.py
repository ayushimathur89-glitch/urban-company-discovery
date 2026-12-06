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


def find_batch_near_duplicates(
    candidate_texts: List[str],
    existing_records: List[Tuple[int, str]],
    threshold: float = 0.88,
) -> List[Optional[int]]:
    """Vectorized near-duplicate check across a whole batch in one TF-IDF pass."""
    if not candidate_texts:
        return []
    cleaned_candidates = [clean_text(t) for t in candidate_texts]
    cleaned_existing = [(rid, clean_text(t)) for rid, t in existing_records if len(clean_text(t)) >= 25]

    results: List[Optional[int]] = [None] * len(cleaned_candidates)
    valid_cand_indices = [i for i, t in enumerate(cleaned_candidates) if len(t) >= 25]
    if not valid_cand_indices:
        return results

    corpus = [t for _, t in cleaned_existing] + [cleaned_candidates[i] for i in valid_cand_indices]
    if len(corpus) < 2:
        return results

    try:
        vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=8000)
        mat = vectorizer.fit_transform(corpus)
        n_exist = len(cleaned_existing)

        # Check against existing records first
        if n_exist > 0:
            cand_mat = mat[n_exist:]
            exist_mat = mat[:n_exist]
            sims = cosine_similarity(cand_mat, exist_mat)
            for pos, orig_idx in enumerate(valid_cand_indices):
                best_j = int(sims[pos].argmax())
                if sims[pos, best_j] >= threshold:
                    results[orig_idx] = cleaned_existing[best_j][0]

        # Check intra-batch duplicates in memory-safe chunks (avoids OOM on 5,000+ rows on 512MB hosts)
        cand_only = mat[n_exist:]
        n_cands = cand_only.shape[0]
        if n_cands > 1:
            chunk_size = 250
            for start in range(0, n_cands, chunk_size):
                end = min(n_cands, start + chunk_size)
                chunk_sims = cosine_similarity(cand_only[start:end], cand_only[:end])
                for local_i in range(end - start):
                    pos = start + local_i
                    orig_idx = valid_cand_indices[pos]
                    if results[orig_idx] is not None or pos == 0:
                        continue
                    row_sims = chunk_sims[local_i, :pos]
                    best_prev = int(row_sims.argmax())
                    if row_sims[best_prev] >= threshold:
                        results[orig_idx] = -(valid_cand_indices[best_prev] + 1)
    except Exception:
        pass
    return results
