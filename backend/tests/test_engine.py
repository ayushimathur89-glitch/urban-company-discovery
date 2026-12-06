import io
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_discovery.db"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c
    test_db = Path(__file__).resolve().parent.parent / "data" / "test_discovery.db"
    if test_db.exists():
        test_db.unlink()


def test_sources_registered_and_real_only_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["real_records_total"] == 0
    assert "synthetic_records_total" not in data

    # Verify synthetic mode is rejected
    bad = client.get("/api/overview?mode=synthetic")
    assert bad.status_code == 400

    src_res = client.get("/api/sources")
    assert src_res.status_code == 200
    sources = src_res.json()["sources"]
    assert len(sources) >= 26
    urls = {s["url"] for s in sources}
    assert "https://play.google.com/store/apps/details?id=com.urbanclap.urbanclap&hl=en_IN" in urls


def test_sample_csv_download_and_import_and_qa_honesty(client):
    sample = client.get("/api/import/sample-csv")
    assert sample.status_code == 200
    assert "text,platform,author,rating" in sample.text

    # Import the sample CSV directly!
    res = client.post(
        "/api/import/file",
        files={"file": ("sample.csv", sample.content, "text/csv")},
        data={"source_slug": "manual-uploads"},
    )
    assert res.status_code == 200
    assert res.json()["import_result"]["new_unique"] == 3

    # Before any human review, classification accuracy must NOT be claimed!
    qa = client.get("/api/validation?mode=real").json()
    assert qa["human_reviewed_count"] == 0
    assert qa["classification_accuracy_pct"] is None
    assert "Not yet measured" in qa["classification_accuracy_note"]

    # Submit 1 approve and 1 edit review
    fb = client.get("/api/feedback?mode=real").json()["items"]
    assert len(fb) == 3
    assert client.post(f"/api/validation/feedback/{fb[0]['id']}", json={"action": "approve"}).status_code == 200
    assert client.post(
        f"/api/validation/feedback/{fb[1]['id']}",
        json={"action": "edit", "updates": {"sentiment": "Mixed"}, "notes": "Mixed review"},
    ).status_code == 200

    qa2 = client.get("/api/validation?mode=real").json()
    assert qa2["human_reviewed_count"] == 2
    assert qa2["classification_accuracy_pct"] == 50.0


def test_excel_import_context_filter_and_custom_url_scrape(client):
    df = pd.DataFrame(
        [
            {
                "platform": "MouthShut",
                "author": "Ritu",
                "rating": 1,
                "text": "Booked AC service and technician demanded Rs 1800 extra for gas refill without rate card. Next time calling local guy.",
            },
            {
                "platform": "Reddit",
                "author": "u/test_user",
                "rating": None,
                "text": "Used Salon at Home twice in 60 days. Consistent hygiene and punctual pro made me rebook.",
            },
        ]
    )
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    res_xlsx = client.post(
        "/api/import/file",
        files={"file": ("reviews.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"source_slug": "mouthshut-uc"},
    )
    assert res_xlsx.status_code == 200
    assert res_xlsx.json()["import_result"]["new_unique"] == 2

    # Context filter ranks exact multi-term matches first
    ctx_fb = client.get("/api/feedback?mode=real&context=gas+refill").json()
    assert ctx_fb["count"] >= 1
    assert "gas refill" in ctx_fb["items"][0]["original_text"].lower()

    # Custom URL live scrape (mock HTML response cleanly in unit test)
    html_sample = """
    <html><head><title>Custom Review Forum</title></head><body>
      <article>Urban Company AC repair was fast, polite technician, and transparent pricing on the app.</article>
      <article>Had to chase customer support bot for 4 days to get my refund after slot cancellation.</article>
    </body></html>
    """
    class MockResp:
        status_code = 200
        text = html_sample
        headers = {"content-type": "text/html"}
        def raise_for_status(self): pass

    with patch("app.services.ingestion.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.return_value = MockResp()
        custom_res = client.post(
            "/api/sources/scrape-url",
            json={"url": "https://example.com/uc-custom-reviews", "platform_label": "ExampleForum"},
        )
    assert custom_res.status_code == 200
    body = custom_res.json()
    assert body["sync_result"]["status"] == "synced"
    assert body["sync_result"]["new"] == 2


def test_discovery_themes_bias_opportunities_and_export(client):
    themes = client.get("/api/themes?mode=real").json()["themes"]
    assert len(themes) >= 3
    drill = client.get(f"/api/themes/{themes[0]['id']}/feedback").json()
    assert len(drill["records"]) >= 1

    disc = client.get("/api/discovery?mode=real").json()
    assert len(disc["journey_breakdown"]) == 9

    bias = client.get("/api/bias?mode=real").json()
    assert len(bias["biases"]) == 9

    opps = client.get("/api/opportunities?mode=real").json()["opportunities"]
    assert len(opps) >= 3
    for o in opps:
        s = o["scores"]
        expected = round(
            0.25 * s["pain_intensity"]
            + 0.30 * s["repeat_influence"]
            + 0.20 * s["evidence_strength"]
            + 0.15 * s["frequency"]
            + 0.10 * s["feasibility"],
            1,
        )
        assert abs(s["overall"] - expected) <= 0.15
        # Phase 2: opportunity cards must be traceable to discovered theme evidence.
        assert o["supporting_feedback_ids"]
        assert o["is_hypothesis"] is True
        # Public feedback cannot establish delivery feasibility; keep it neutral.
        assert s["feasibility"] == 50.0
        assert "Derived from theme" in o["supporting_evidence_summary"]

    # The output is now generated from discovered themes, not a fixed blueprint list.
    assert all(not title.startswith("One-Tap") for title in [o["title"] for o in opps])

    ans = client.post("/api/assistant/ask", json={"question": "Why do customers switch to local alternatives?", "mode": "real"}).json()
    assert len(ans["citations"]) >= 1

    exp_csv = client.get("/api/export?mode=real&format=csv")
    assert exp_csv.status_code == 200
    assert "gas refill" in exp_csv.text.lower()


def test_app_store_pagination_and_batch_dedup():
    import inspect
    from app.services.ingestion import _fetch_google_play, _fetch_apple_app_store
    from app.services.cleaner import find_batch_near_duplicates

    assert inspect.signature(_fetch_google_play).parameters["max_count"].default == 5000
    assert inspect.signature(_fetch_apple_app_store).parameters["max_count"].default == 5000

    # Verify intra-batch and against-existing vectorized near-duplicate detection
    matches = find_batch_near_duplicates(
        [
            "Booked AC service and technician overcharged Rs 2000 extra for gas refill.",
            "Booked AC service and technician overcharged Rs 2000 extra for gas refill.",
            "Salon service at home was punctual, hygienic, and very polite beautician.",
        ],
        existing_records=[],
    )
    assert matches[0] is None
    assert matches[1] == -1  # intra-batch duplicate pointing to index 0
    assert matches[2] is None


def test_nonblocking_sync_start_and_status_endpoints(client):
    st = client.get("/api/sources/sync-status")
    assert st.status_code == 200
    assert st.json()["status"] in ("idle", "running", "analyzing", "complete", "error")

    # Start background sync on manual-uploads (0 external sources) to verify fast non-blocking response
    start = client.post("/api/sources/sync-start?source_group=Manual+%26+Primary+Research")
    assert start.status_code == 200
    assert start.json()["status"] in ("running", "analyzing", "complete")
