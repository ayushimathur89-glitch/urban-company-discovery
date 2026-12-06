"""Multi-source data ingestion engine for Urban Company customer feedback and company context."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
import io
import json
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

import httpx
import pandas as pd
from bs4 import BeautifulSoup
from google_play_scraper import Sort, reviews as gplay_reviews
from pypdf import PdfReader
from sqlalchemy.orm import Session
from youtube_transcript_api import YouTubeTranscriptApi

from ..config import settings
from ..models import CompanyContextDoc, DataSource, FeedbackRecord, IngestionLog
from .cleaner import (
    clean_text,
    compute_dedup_hash,
    extract_explicit_city,
    find_batch_near_duplicates,
)
from .sources_registry import SOURCES_REGISTRY


def ensure_sources_registered(db: Session) -> None:
    """Seed all required sources into data_sources table if missing."""
    existing_slugs = {s.slug for s in db.query(DataSource.slug).all()}
    for item in SOURCES_REGISTRY:
        if item["slug"] not in existing_slugs:
            db.add(
                DataSource(
                    slug=item["slug"],
                    name=item["name"],
                    platform=item["platform"],
                    source_group=item["source_group"],
                    url=item["url"],
                    ingestion_method=item["ingestion_method"],
                    status="pending",
                    status_message="Ready for initial sync",
                    notes=item.get("notes", ""),
                    next_scheduled_sync_at=datetime.utcnow() + timedelta(minutes=settings.SYNC_INTERVAL_MINUTES),
                )
            )
    db.commit()


def _parse_date(val: Any) -> Optional[datetime]:
    if not val:
        return None
    if isinstance(val, datetime):
        return val
    if isinstance(val, (int, float)):
        try:
            return datetime.utcfromtimestamp(val)
        except Exception:
            return None
    text = str(val).strip()
    for fmt in (
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
        "%d %b %Y",
        "%B %d, %Y",
    ):
        try:
            dt = datetime.strptime(text[:25], fmt)
            return dt.replace(tzinfo=None)
        except Exception:
            continue
    try:
        parsed = pd.to_datetime(text, errors="coerce")
        if pd.notna(parsed):
            return parsed.to_pydatetime().replace(tzinfo=None)
    except Exception:
        pass
    return None


def _store_records(
    db: Session,
    source: Optional[DataSource],
    raw_items: List[Dict[str, Any]],
    is_synthetic: bool = False,
) -> Tuple[int, int, List[int]]:
    """Clean, deduplicate, and insert records. Returns (new_count, dup_count, new_ids)."""
    existing_hashes = {
        r[0]: r[1]
        for r in db.query(FeedbackRecord.dedup_hash, FeedbackRecord.id)
        .filter(FeedbackRecord.is_synthetic == is_synthetic)
        .all()
    }
    existing_ext = {
        r[0]
        for r in db.query(FeedbackRecord.external_id)
        .filter(
            FeedbackRecord.is_synthetic == is_synthetic,
            FeedbackRecord.external_id.isnot(None),
        )
        .all()
    }
    existing_corpus = [
        (r[0], r[1])
        for r in db.query(FeedbackRecord.id, FeedbackRecord.cleaned_text)
        .filter(
            FeedbackRecord.is_synthetic == is_synthetic,
            FeedbackRecord.is_duplicate == False,  # noqa: E712
        )
        .order_by(FeedbackRecord.id.desc())
        .limit(400)
        .all()
    ]

    new_count = 0
    dup_count = 0
    new_ids: List[int] = []

    # Pre-filter valid candidates so we can run vectorized near-duplicate detection in one fast pass
    valid_items: List[Dict[str, Any]] = []
    for item in raw_items:
        orig = (item.get("text") or item.get("original_text") or "").strip()
        if not orig or len(orig) < 12:
            continue
        ext_id = item.get("external_id")
        if ext_id and str(ext_id) in existing_ext:
            continue
        cleaned = clean_text(orig)
        valid_items.append({**item, "_orig": orig, "_cleaned": cleaned, "_hash": compute_dedup_hash(cleaned)})

    near_matches = find_batch_near_duplicates(
        [it["_cleaned"] for it in valid_items],
        existing_corpus,
        threshold=0.88,
    )
    inserted_records: List[FeedbackRecord] = []
    batch_hash_pending: Dict[str, FeedbackRecord] = {}

    for idx, item in enumerate(valid_items):
        orig = item["_orig"]
        cleaned = item["_cleaned"]
        ext_id = item.get("external_id")
        d_hash = item["_hash"]
        is_dup = False
        dup_of = None

        if d_hash in existing_hashes:
            is_dup = True
            dup_of = existing_hashes[d_hash]
            dup_count += 1
        elif d_hash in batch_hash_pending:
            is_dup = True
            dup_of = batch_hash_pending[d_hash].id
            dup_count += 1
        elif near_matches[idx] is not None:
            is_dup = True
            match_val = near_matches[idx]
            if match_val is not None and match_val < 0:
                earlier_idx = (-match_val) - 1
                if earlier_idx < len(inserted_records):
                    dup_of = inserted_records[earlier_idx].id
            else:
                dup_of = match_val
            dup_count += 1

        city = item.get("city") or extract_explicit_city(cleaned)
        rating_val = item.get("rating")
        try:
            rating_val = float(rating_val) if rating_val is not None and str(rating_val) != "" else None
        except Exception:
            rating_val = None

        record = FeedbackRecord(
            source_id=source.id if source else None,
            external_id=str(ext_id) if ext_id else None,
            platform=item.get("platform") or (source.platform if source else "Manual Import"),
            source_url=item.get("source_url") or (source.url if source else "local://manual-import"),
            author=(item.get("author") or "Anonymous")[:200],
            title=clean_text(item.get("title") or "")[:500],
            original_text=orig,
            cleaned_text=cleaned,
            rating=rating_val,
            published_at=_parse_date(item.get("published_at")),
            collected_at=datetime.utcnow(),
            city=city,
            service_category_raw=item.get("service_category_raw"),
            dedup_hash=d_hash,
            is_duplicate=is_dup,
            duplicate_of_id=dup_of,
            is_synthetic=is_synthetic,
            language=item.get("language") or "en",
            metadata_json=item.get("metadata") or {},
        )
        db.add(record)
        inserted_records.append(record)
        if ext_id:
            existing_ext.add(str(ext_id))
        if not is_dup:
            batch_hash_pending[d_hash] = record
            new_count += 1
        if (idx + 1) % 250 == 0:
            db.flush()
            for bh, rec_obj in batch_hash_pending.items():
                if rec_obj.id is not None:
                    existing_hashes[bh] = rec_obj.id
            batch_hash_pending.clear()

    db.flush()
    new_ids = [r.id for r in inserted_records]
    db.commit()
    return new_count, dup_count, new_ids


def _refresh_source_counts(db: Session, source: DataSource) -> None:
    total = (
        db.query(FeedbackRecord)
        .filter(FeedbackRecord.source_id == source.id, FeedbackRecord.is_synthetic == False)  # noqa: E712
        .count()
    )
    unique = (
        db.query(FeedbackRecord)
        .filter(
            FeedbackRecord.source_id == source.id,
            FeedbackRecord.is_synthetic == False,  # noqa: E712
            FeedbackRecord.is_duplicate == False,  # noqa: E712
        )
        .count()
    )
    source.record_count = total
    source.unique_record_count = unique
    db.commit()


def _fetch_google_play(url: str = "", max_count: int = 5000) -> List[Dict[str, Any]]:
    app_id = "com.urbanclap.urbanclap"
    if url:
        qs = parse_qs(urlparse(url).query)
        if "id" in qs and qs["id"]:
            app_id = qs["id"][0]
    result, _ = gplay_reviews(
        app_id,
        lang="en",
        country="in",
        sort=Sort.NEWEST,
        count=max_count,
    )
    items = []
    for r in result:
        items.append(
            {
                "external_id": f"gplay_{app_id}_{r.get('reviewId')}",
                "platform": "Google Play",
                "source_url": url or f"https://play.google.com/store/apps/details?id={app_id}&hl=en_IN",
                "author": r.get("userName") or "Play Store User",
                "title": "",
                "text": r.get("content") or "",
                "rating": r.get("score"),
                "published_at": r.get("at"),
                "metadata": {"thumbsUpCount": r.get("thumbsUpCount"), "appVersion": r.get("reviewCreatedVersion")},
            }
        )
    return items


def _fetch_apple_app_store(url: str = "", max_count: int = 5000) -> List[Dict[str, Any]]:
    app_id = "1032480595"
    if url:
        m = re.search(r"id(\d+)", url)
        if m:
            app_id = m.group(1)

    items: List[Dict[str, Any]] = []
    seen_ids = set()
    # Fetch pages 1-10 concurrently per storefront/sort to stay well under HTTP proxy timeouts
    countries = ["in", "ae", "sg", "sa", "gb", "us", "au", "ca"]

    def _fetch_page(client: httpx.Client, country: str, sort_by: str, page: int) -> List[Dict[str, Any]]:
        rss_url = f"https://itunes.apple.com/{country}/rss/customerreviews/page={page}/id={app_id}/sortBy={sort_by}/json"
        try:
            resp = client.get(rss_url)
            if resp.status_code != 200:
                return []
            entries = resp.json().get("feed", {}).get("entry", [])
            if isinstance(entries, dict):
                entries = [entries]
            return entries or []
        except Exception:
            return []

    with httpx.Client(timeout=8.0, headers={"User-Agent": settings.USER_AGENT}, follow_redirects=True) as client:
        for country in countries:
            if len(items) >= max_count:
                break
            # Probe page 1 first so empty storefronts take only 1 fast call
            p1 = _fetch_page(client, country, "mostRecent", 1)
            if not p1:
                continue
            all_entries_batches = [p1]
            for sort_by in ("mostRecent", "mostHelpful"):
                if len(items) >= max_count:
                    break
                start_p = 2 if sort_by == "mostRecent" else 1
                with ThreadPoolExecutor(max_workers=5) as pool:
                    futs = [pool.submit(_fetch_page, client, country, sort_by, p) for p in range(start_p, 11)]
                    for fut in as_completed(futs):
                        batch = fut.result()
                        if batch:
                            all_entries_batches.append(batch)

                for entries in all_entries_batches:
                    for entry in entries:
                        if "im:rating" not in entry:
                            continue
                        rid = str(entry.get("id", {}).get("label") or "")
                        if not rid or rid in seen_ids:
                            continue
                        seen_ids.add(rid)
                        items.append(
                            {
                                "external_id": f"appstore_{app_id}_{rid}",
                                "platform": "Apple App Store",
                                "source_url": url or f"https://apps.apple.com/in/app/id{app_id}",
                                "author": entry.get("author", {}).get("name", {}).get("label", "App Store User"),
                                "title": entry.get("title", {}).get("label", ""),
                                "text": entry.get("content", {}).get("label", ""),
                                "rating": entry.get("im:rating", {}).get("label"),
                                "published_at": entry.get("updated", {}).get("label"),
                                "metadata": {
                                    "version": entry.get("im:version", {}).get("label"),
                                    "storefront": country,
                                    "sort": sort_by,
                                },
                            }
                        )
                        if len(items) >= max_count:
                            break
                all_entries_batches = []

    if not items:
        raise ValueError(f"No App Store reviews returned for app id {app_id}")
    return items


def _fetch_reddit(url: str) -> List[Dict[str, Any]]:
    parsed = urlparse(url.split("?")[0].rstrip("/"))
    path = parsed.path or "/"
    ua = "UrbanCompanyDiscoveryResearch/1.0 (by /u/uc_research)"

    # Use official Reddit OAuth API when REDDIT_CLIENT_ID & REDDIT_CLIENT_SECRET are configured
    if settings.REDDIT_CLIENT_ID and settings.REDDIT_CLIENT_SECRET:
        with httpx.Client(timeout=20.0, headers={"User-Agent": ua}) as client:
            token_resp = client.post(
                "https://www.reddit.com/api/v1/access_token",
                auth=(settings.REDDIT_CLIENT_ID.strip(), settings.REDDIT_CLIENT_SECRET.strip()),
                data={"grant_type": "client_credentials"},
            )
            token_resp.raise_for_status()
            access_token = token_resp.json().get("access_token")
            oauth_url = f"https://oauth.reddit.com{path}.json?limit=100"
            resp = client.get(oauth_url, headers={"Authorization": f"bearer {access_token}", "User-Agent": ua})
            resp.raise_for_status()
            payload = resp.json()
    else:
        clean_u = url.split("?")[0].rstrip("/")
        json_url = f"{clean_u}.json?limit=100"
        with httpx.Client(timeout=20.0, headers={"User-Agent": ua}, follow_redirects=True) as client:
            resp = client.get(json_url)
            if resp.status_code in (400, 401, 403, 429):
                raise PermissionError(
                    f"HTTP {resp.status_code} restricted by Reddit (set REDDIT_CLIENT_ID & REDDIT_CLIENT_SECRET for official Reddit OAuth API, or import CSV)."
                )
            resp.raise_for_status()
            if "json" not in resp.headers.get("content-type", "").lower():
                raise PermissionError(
                    "Reddit returned an anti-bot HTML challenge instead of JSON (configure Reddit OAuth credentials or import CSV)."
                )
            payload = resp.json()

    items: List[Dict[str, Any]] = []

    def extract_comments(children: List[Dict[str, Any]], post_url: str, post_title: str):
        for child in children:
            if child.get("kind") != "t1":
                continue
            d = child.get("data", {})
            body = (d.get("body") or "").strip()
            if body and body not in ("[deleted]", "[removed]") and len(body) >= 20:
                items.append(
                    {
                        "external_id": f"reddit_c_{d.get('id')}",
                        "platform": "Reddit",
                        "source_url": f"https://www.reddit.com{d.get('permalink', '')}" if d.get("permalink") else post_url,
                        "author": d.get("author") or "Redditor",
                        "title": f"Comment on: {post_title}"[:200],
                        "text": body,
                        "published_at": d.get("created_utc"),
                        "metadata": {"score": d.get("score"), "type": "comment"},
                    }
                )
            replies = d.get("replies")
            if isinstance(replies, dict):
                extract_comments(replies.get("data", {}).get("children", []), post_url, post_title)

    if isinstance(payload, list) and len(payload) >= 1:
        # Specific thread JSON
        post_children = payload[0].get("data", {}).get("children", [])
        post_title = ""
        for p in post_children:
            d = p.get("data", {})
            post_title = d.get("title", "")
            text = f"{post_title}\n{d.get('selftext', '')}".strip()
            if text and len(text) >= 20:
                items.append(
                    {
                        "external_id": f"reddit_p_{d.get('id')}",
                        "platform": "Reddit",
                        "source_url": url,
                        "author": d.get("author") or "Redditor",
                        "title": post_title,
                        "text": text,
                        "published_at": d.get("created_utc"),
                        "metadata": {"score": d.get("score"), "num_comments": d.get("num_comments"), "type": "post"},
                    }
                )
        if len(payload) >= 2:
            extract_comments(payload[1].get("data", {}).get("children", []), url, post_title)
    elif isinstance(payload, dict):
        # Subreddit listing
        for child in payload.get("data", {}).get("children", []):
            d = child.get("data", {})
            title = d.get("title", "")
            selftext = d.get("selftext", "")
            combined = f"{title}. {selftext}".strip()
            if len(combined) >= 20:
                items.append(
                    {
                        "external_id": f"reddit_p_{d.get('id')}",
                        "platform": "Reddit",
                        "source_url": f"https://www.reddit.com{d.get('permalink', '')}",
                        "author": d.get("author") or "Redditor",
                        "title": title,
                        "text": combined,
                        "published_at": d.get("created_utc"),
                        "metadata": {"score": d.get("score"), "num_comments": d.get("num_comments")},
                    }
                )
    return items


def _extract_youtube_id(url: str) -> str:
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    if "v" in qs:
        return qs["v"][0]
    return parsed.path.strip("/").split("/")[-1]


def _fetch_youtube_transcript(url: str) -> List[Dict[str, Any]]:
    video_id = _extract_youtube_id(url)
    title = f"YouTube Video {video_id}"
    author = "YouTube Creator"
    try:
        with httpx.Client(timeout=15.0, headers={"User-Agent": settings.USER_AGENT}) as client:
            oembed = client.get(f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json")
            if oembed.status_code == 200:
                od = oembed.json()
                title = od.get("title") or title
                author = od.get("author_name") or author
    except Exception:
        pass

    transcript_text = ""
    lang_used = "en"
    try:
        ytt_api = YouTubeTranscriptApi()
        t_list = ytt_api.list(video_id)
        chosen = None
        for lang in ("en", "en-IN", "en-US", "en-GB"):
            try:
                chosen = t_list.find_transcript([lang])
                lang_used = lang
                break
            except Exception:
                continue
        if chosen is not None:
            fetched = chosen.fetch()
        else:
            # Pick first available track (e.g., hi / bn) and translate to English if possible
            first_track = next(iter(t_list))
            lang_used = first_track.language_code
            try:
                fetched = first_track.translate("en").fetch()
                lang_used = f"{first_track.language_code}->en"
            except Exception:
                fetched = first_track.fetch()
        transcript_text = " ".join(
            (chunk.text if hasattr(chunk, "text") else chunk.get("text", "")) for chunk in fetched
        )
    except Exception as exc:
        raise PermissionError(f"YouTube transcript unavailable or restricted for {video_id}: {exc}")

    if not transcript_text or len(transcript_text.strip()) < 30:
        raise ValueError(f"No usable transcript text extracted for YouTube video {video_id}")

    # Chunk long transcripts into coherent ~700-char experience segments so evidence remains traceable
    words = transcript_text.split()
    chunks = []
    chunk_size = 140
    for idx in range(0, min(len(words), chunk_size * 6), chunk_size):
        seg = " ".join(words[idx : idx + chunk_size]).strip()
        if len(seg) >= 35:
            chunks.append(
                {
                    "external_id": f"yt_{video_id}_part_{idx // chunk_size}",
                    "platform": "YouTube",
                    "source_url": url,
                    "author": author,
                    "title": f"{title} (Transcript Segment {idx // chunk_size + 1})",
                    "text": seg,
                    "language": lang_used,
                    "metadata": {"video_id": video_id, "segment": idx // chunk_size + 1, "transcript_lang": lang_used},
                }
            )
    return chunks


def _fetch_html_reviews(source: DataSource) -> List[Dict[str, Any]]:
    headers = {
        "User-Agent": settings.USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
    }
    with httpx.Client(timeout=20.0, headers=headers, follow_redirects=True) as client:
        resp = client.get(source.url)

    if resp.status_code in (400, 401, 403, 429, 999):
        raise PermissionError(f"Source blocked automated access (HTTP {resp.status_code}). Use manual CSV/JSON import.")
    resp.raise_for_status()

    html = resp.text
    lower_html = html.lower()
    if any(marker in lower_html for marker in ("you must log in", "authwall", "captcha", "cf-browser-verification", "just a moment...")):
        raise PermissionError("Source requires login or anti-bot verification. Marked as restricted; manual import supported.")

    soup = BeautifulSoup(html, "lxml")
    items: List[Dict[str, Any]] = []

    # 1. Try JSON-LD structured reviews (Trustpilot, PissedConsumer, etc.)
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "{}")
            objs = data if isinstance(data, list) else [data]
            for obj in objs:
                reviews = obj.get("review") or []
                if isinstance(reviews, dict):
                    reviews = [reviews]
                for idx, rv in enumerate(reviews):
                    body = rv.get("reviewBody") or rv.get("description") or ""
                    if body and len(body) >= 20:
                        items.append(
                            {
                                "external_id": f"{source.slug}_ld_{idx}_{hash(body) % 100000}",
                                "platform": source.platform,
                                "source_url": source.url,
                                "author": (rv.get("author") or {}).get("name", "Reviewer") if isinstance(rv.get("author"), dict) else str(rv.get("author") or "Reviewer"),
                                "title": rv.get("headline") or rv.get("name") or "",
                                "text": body,
                                "rating": (rv.get("reviewRating") or {}).get("ratingValue") if isinstance(rv.get("reviewRating"), dict) else None,
                                "published_at": rv.get("datePublished"),
                            }
                        )
        except Exception:
            continue

    # 2. Platform-specific HTML extractors
    if not items and "trustpilot" in source.slug:
        for idx, card in enumerate(soup.select("article[data-service-review-card-paper], section.styles_reviewContentwrapper__zH_9M")):
            text_el = card.select_one("p[data-service-review-text-typography]") or card.find("p")
            title_el = card.select_one("h2")
            if text_el and len(text_el.get_text(strip=True)) >= 20:
                items.append(
                    {
                        "external_id": f"tp_{idx}_{hash(text_el.get_text()) % 100000}",
                        "platform": "Trustpilot",
                        "source_url": source.url,
                        "title": title_el.get_text(strip=True) if title_el else "",
                        "text": text_el.get_text(" ", strip=True),
                    }
                )

    if not items and "consumercourt" in source.slug:
        for idx, msg in enumerate(soup.select("article.message, div.bbWrapper")):
            txt = msg.get_text(" ", strip=True)
            if len(txt) >= 35:
                items.append(
                    {
                        "external_id": f"ccourt_{idx}_{hash(txt) % 100000}",
                        "platform": "Consumer Court",
                        "source_url": source.url,
                        "title": "Consumer Court Thread Post",
                        "text": txt[:3000],
                    }
                )

    if not items and "pissedconsumer" in source.slug:
        for idx, el in enumerate(soup.select("div.f-component-review, div.question-text, div.review-text, p.review-text")):
            txt = el.get_text(" ", strip=True)
            if len(txt) >= 25:
                items.append(
                    {
                        "external_id": f"{source.slug}_{idx}_{hash(txt) % 100000}",
                        "platform": "PissedConsumer",
                        "source_url": source.url,
                        "text": txt[:2500],
                    }
                )

    if not items and ("consumercomplaints" in source.slug or "mouthshut" in source.slug or "justdial" in source.slug):
        for idx, el in enumerate(soup.select("div.compl-text, td.compl-text, div.moredata, p.review-desc, div.rev-text, article")):
            txt = el.get_text(" ", strip=True)
            if 30 <= len(txt) <= 4000 and ("urban" in txt.lower() or "service" in txt.lower() or "booking" in txt.lower()):
                items.append(
                    {
                        "external_id": f"{source.slug}_{idx}_{hash(txt) % 100000}",
                        "platform": source.platform,
                        "source_url": source.url,
                        "text": txt,
                    }
                )

    # 3. Generic public review/discussion page fallback (for custom user-supplied URLs)
    if not items and source.slug.startswith("custom-"):
        page_title = soup.title.get_text(strip=True) if soup.title else source.platform
        for idx, el in enumerate(soup.select("article, div[class*='review'], div[class*='comment'], p, li")):
            txt = el.get_text(" ", strip=True)
            if 40 <= len(txt) <= 3500:
                items.append(
                    {
                        "external_id": f"{source.slug}_{idx}_{hash(txt) % 100000}",
                        "platform": source.platform,
                        "source_url": source.url,
                        "title": page_title[:250],
                        "text": txt,
                    }
                )
            if len(items) >= 40:
                break

    if not items:
        raise PermissionError(
            f"No public review elements accessible from {source.platform} (likely JS-rendered or access-restricted). Use manual CSV/JSON import."
        )
    return items


def _fetch_company_context_pdf(db: Session, source: DataSource) -> int:
    headers = {
        "User-Agent": settings.USER_AGENT,
        "Referer": "https://www.nseindia.com/",
    }
    with httpx.Client(timeout=25.0, headers=headers, follow_redirects=True) as client:
        resp = client.get(source.url)
    if resp.status_code in (401, 403):
        raise PermissionError(f"NSE India PDF blocked automated download (HTTP {resp.status_code}). Upload PDF text manually if needed.")
    resp.raise_for_status()
    reader = PdfReader(io.BytesIO(resp.content))
    pages_text = [page.extract_text() or "" for page in reader.pages]
    full_text = "\n".join(pages_text).strip()
    if len(full_text) < 100:
        raise ValueError("Extracted PDF text was empty.")

    doc = db.query(CompanyContextDoc).filter(CompanyContextDoc.source_url == source.url).first()
    if not doc:
        doc = CompanyContextDoc(title=source.name, source_url=source.url)
        db.add(doc)
    doc.extracted_text = full_text[:30000]
    doc.status = "synced"
    doc.fetched_at = datetime.utcnow()
    doc.service_categories_json = [
        "Salon & Beauty", "Spa & Massage", "AC & Appliance Repair",
        "Home Cleaning & Pest Control", "Plumbing, Electrical & Carpentry",
        "Painting & Home Upgrades", "Native Water Purifier & Smart Locks",
    ]
    doc.strategic_priorities_json = [
        "Core India consumer services repeat retention & frequency expansion",
        "Native hardware products (RO water purifiers, smart locks) driving recurring maintenance touchpoints",
        "InstaHelp / high-frequency household services and subscription/warranty-backed trust",
        "Service quality standardization via partner training and full-stack fulfillment",
    ]
    db.commit()
    return 1


def sync_source(db: Session, source: DataSource) -> Dict[str, Any]:
    """Run live ingestion for a single DataSource with honest status tracking."""
    log = IngestionLog(source_id=source.id, started_at=datetime.utcnow(), status="running")
    db.add(log)
    db.commit()

    source.last_attempted_at = datetime.utcnow()
    source.next_scheduled_sync_at = datetime.utcnow() + timedelta(minutes=settings.SYNC_INTERVAL_MINUTES)

    try:
        if source.ingestion_method == "manual":
            source.status = "synced"
            source.status_message = "Ready for CSV / Excel / JSON manual uploads."
            log.status = "synced"
            log.finished_at = datetime.utcnow()
            db.commit()
            return {"status": "synced", "fetched": 0, "new": 0, "duplicates": 0}

        if source.ingestion_method == "pdf":
            _fetch_company_context_pdf(db, source)
            source.status = "synced"
            source.status_message = "Shareholder Letter PDF parsed and indexed."
            source.last_sync_at = datetime.utcnow()
            source.error_log = ""
            log.status = "synced"
            log.records_fetched = 1
            log.records_new = 1
            log.finished_at = datetime.utcnow()
            db.commit()
            return {"status": "synced", "fetched": 1, "new": 1, "duplicates": 0}

        if source.slug == "google-play-store" or "play.google.com" in source.url:
            raw_items = _fetch_google_play(source.url)
        elif source.slug == "apple-app-store" or "apps.apple.com" in source.url:
            raw_items = _fetch_apple_app_store(source.url)
        elif source.platform == "Reddit" or "reddit.com" in source.url:
            raw_items = _fetch_reddit(source.url)
        elif source.ingestion_method == "youtube_transcript" or "youtube.com" in source.url or "youtu.be" in source.url:
            raw_items = _fetch_youtube_transcript(source.url)
        else:
            raw_items = _fetch_html_reviews(source)

        new_count, dup_count, _ = _store_records(db, source, raw_items, is_synthetic=False)
        _refresh_source_counts(db, source)
        source.status = "synced"
        source.status_message = f"Synced {len(raw_items)} items ({new_count} new unique, {dup_count} duplicates)."
        source.error_log = ""
        source.last_sync_at = datetime.utcnow()

        log.status = "synced"
        log.records_fetched = len(raw_items)
        log.records_new = new_count
        log.duplicates_found = dup_count
        log.finished_at = datetime.utcnow()
        db.commit()
        return {"status": "synced", "fetched": len(raw_items), "new": new_count, "duplicates": dup_count}

    except PermissionError as exc:
        msg = str(exc)
        source.status = "restricted"
        source.status_message = "Access restricted by source platform; manual import available."
        source.error_log = msg
        log.status = "restricted"
        log.error_message = msg
        log.finished_at = datetime.utcnow()
        db.commit()
        return {"status": "restricted", "error": msg, "fetched": 0, "new": 0, "duplicates": 0}
    except Exception as exc:
        msg = f"{type(exc).__name__}: {exc}"
        # Distinguish network restriction / DNS / SSL failures cleanly
        lower = msg.lower()
        if any(k in lower for k in ("403", "401", "429", "blocked", "nodename", "connection", "timeout", "unavailable", "restricted")):
            source.status = "restricted"
            source.status_message = "Source inaccessible or restricted from automated fetch; manual import available."
        else:
            source.status = "error"
            source.status_message = "Ingestion failed; check error log."
        source.error_log = msg
        log.status = source.status
        log.error_message = msg
        log.finished_at = datetime.utcnow()
        db.commit()
        return {"status": source.status, "error": msg, "fetched": 0, "new": 0, "duplicates": 0}


def register_and_scrape_custom_url(
    db: Session,
    url: str,
    platform_label: Optional[str] = None,
    source_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Register a user-provided URL as a DataSource and scrape it in real time."""
    clean_u = url.strip()
    if not clean_u.startswith(("http://", "https://")):
        raise ValueError("URL must start with http:// or https://")

    parsed = urlparse(clean_u)
    host = (parsed.netloc or "custom-web").replace("www.", "")
    lower_u = clean_u.lower()

    if "play.google.com" in lower_u:
        method = "api"
        platform = platform_label or "Google Play"
        group = "App Reviews"
    elif "apps.apple.com" in lower_u:
        method = "rss"
        platform = platform_label or "Apple App Store"
        group = "App Reviews"
    elif "reddit.com" in lower_u:
        method = "api"
        platform = platform_label or "Reddit"
        group = "Community Discussions"
    elif "youtube.com" in lower_u or "youtu.be" in lower_u:
        method = "youtube_transcript"
        platform = platform_label or "YouTube"
        group = "Video Sources"
    elif lower_u.endswith(".pdf"):
        method = "pdf"
        platform = platform_label or host
        group = "Company Context"
    else:
        method = "scraper"
        platform = platform_label or host
        group = "Custom Live URLs"

    existing = db.query(DataSource).filter(DataSource.url == clean_u).first()
    if existing:
        source = existing
    else:
        slug = f"custom-{abs(hash(clean_u)) % 100000000}"
        source = DataSource(
            slug=slug,
            name=source_name or f"Custom URL — {host}{parsed.path[:36]}",
            platform=platform,
            source_group=group,
            url=clean_u,
            ingestion_method=method,
            status="pending",
            status_message="Queued for real-time scraping",
            notes="Added manually for real-time URL scraping.",
        )
        db.add(source)
        db.commit()
        db.refresh(source)

    res = sync_source(db, source)
    db.refresh(source)
    return {
        "source": {
            "id": source.id,
            "slug": source.slug,
            "name": source.name,
            "platform": source.platform,
            "source_group": source.source_group,
            "url": source.url,
            "status": source.status,
            "status_message": source.status_message,
            "error_log": source.error_log,
            "record_count": source.record_count,
            "unique_record_count": source.unique_record_count,
        },
        "sync_result": res,
    }


def import_tabular_or_json(
    db: Session,
    filename: str,
    content: bytes,
    source_slug: str = "manual-uploads",
    platform_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Import CSV, Excel (.xlsx/.xls), or JSON customer feedback records."""
    source = db.query(DataSource).filter(DataSource.slug == source_slug).first()
    if not source:
        source = db.query(DataSource).filter(DataSource.slug == "manual-uploads").first()

    lower = filename.lower()
    rows: List[Dict[str, Any]] = []

    if lower.endswith(".json"):
        data = json.loads(content.decode("utf-8"))
        if isinstance(data, dict):
            data = data.get("records") or data.get("reviews") or data.get("data") or [data]
        rows = list(data)
    elif lower.endswith(".csv"):
        df = pd.read_csv(io.BytesIO(content))
        rows = df.fillna("").to_dict(orient="records")
    elif lower.endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(content))
        rows = df.fillna("").to_dict(orient="records")
    else:
        raise ValueError("Unsupported file format. Please upload CSV, Excel (.xlsx), or JSON.")

    normalized_items: List[Dict[str, Any]] = []
    for idx, row in enumerate(rows):
        lowered = {str(k).strip().lower(): v for k, v in row.items()}
        text_val = (
            lowered.get("original_text")
            or lowered.get("text")
            or lowered.get("review")
            or lowered.get("comment")
            or lowered.get("feedback")
            or lowered.get("body")
            or lowered.get("content")
            or ""
        )
        if not str(text_val).strip():
            continue
        normalized_items.append(
            {
                "external_id": lowered.get("id") or lowered.get("external_id") or f"import_{filename}_{idx}_{hash(str(text_val)) % 100000}",
                "platform": platform_override or lowered.get("platform") or (source.platform if source else "Manual Import"),
                "source_url": lowered.get("source_url") or lowered.get("url") or (source.url if source else "local://manual-import"),
                "author": lowered.get("author") or lowered.get("user") or lowered.get("username") or "Imported Customer",
                "title": lowered.get("title") or lowered.get("subject") or "",
                "text": str(text_val),
                "rating": lowered.get("rating") or lowered.get("score") or lowered.get("stars"),
                "published_at": lowered.get("published_at") or lowered.get("date") or lowered.get("timestamp") or lowered.get("created_at"),
                "city": lowered.get("city") or None,
                "service_category_raw": lowered.get("service_category") or lowered.get("category") or None,
            }
        )

    new_count, dup_count, new_ids = _store_records(db, source, normalized_items, is_synthetic=False)
    if source:
        _refresh_source_counts(db, source)
        source.status = "synced"
        source.last_sync_at = datetime.utcnow()
        source.status_message = f"Manually imported {len(normalized_items)} rows ({new_count} unique new, {dup_count} duplicates)."
        db.commit()

    return {
        "rows_parsed": len(normalized_items),
        "new_unique": new_count,
        "duplicates": dup_count,
        "new_ids": new_ids,
    }
