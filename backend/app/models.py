from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Float,
    Boolean,
    DateTime,
    ForeignKey,
    JSON,
)
from sqlalchemy.orm import relationship
from .database import Base


class DataSource(Base):
    __tablename__ = "data_sources"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(120), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    platform = Column(String(100), nullable=False, index=True)
    source_group = Column(String(100), nullable=False)  # App Reviews, Consumer Complaints, etc.
    url = Column(String(1000), nullable=False)
    ingestion_method = Column(String(50), nullable=False)  # api, rss, scraper, youtube_transcript, pdf, manual
    status = Column(String(40), default="pending", nullable=False)  # pending, synced, restricted, partial, error
    status_message = Column(Text, default="")
    error_log = Column(Text, default="")
    record_count = Column(Integer, default=0)
    unique_record_count = Column(Integer, default=0)
    last_sync_at = Column(DateTime, nullable=True)
    last_attempted_at = Column(DateTime, nullable=True)
    next_scheduled_sync_at = Column(DateTime, nullable=True)
    is_enabled = Column(Boolean, default=True)
    notes = Column(Text, default="")

    feedback_records = relationship("FeedbackRecord", back_populates="source")
    ingestion_logs = relationship("IngestionLog", back_populates="source")


class FeedbackRecord(Base):
    __tablename__ = "feedback_records"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("data_sources.id"), nullable=True, index=True)
    external_id = Column(String(255), nullable=True, index=True)
    platform = Column(String(100), nullable=False, index=True)
    source_url = Column(String(1000), nullable=False)
    author = Column(String(200), default="Anonymous")
    title = Column(String(500), default="")
    original_text = Column(Text, nullable=False)
    cleaned_text = Column(Text, nullable=False)
    rating = Column(Float, nullable=True)
    published_at = Column(DateTime, nullable=True, index=True)
    collected_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    city = Column(String(120), nullable=True)  # Only set when explicitly mentioned in text/metadata
    service_category_raw = Column(String(120), nullable=True)
    dedup_hash = Column(String(64), nullable=False, index=True)
    is_duplicate = Column(Boolean, default=False, index=True)
    duplicate_of_id = Column(Integer, nullable=True)
    is_synthetic = Column(Boolean, default=False, nullable=False, index=True)
    language = Column(String(30), default="en")
    metadata_json = Column(JSON, default=dict)

    source = relationship("DataSource", back_populates="feedback_records")
    analysis = relationship("FeedbackAnalysis", back_populates="feedback", uselist=False, cascade="all, delete-orphan")


class FeedbackAnalysis(Base):
    __tablename__ = "feedback_analyses"

    id = Column(Integer, primary_key=True, index=True)
    feedback_id = Column(Integer, ForeignKey("feedback_records.id"), unique=True, nullable=False, index=True)
    sentiment = Column(String(30), nullable=False, index=True)  # Positive, Negative, Neutral, Mixed
    customer_intent = Column(String(255), default="")
    service_category = Column(String(120), default="General / Unspecified", index=True)
    journey_stages_json = Column(JSON, default=list)  # Multi-label from 9 stages
    primary_issue_or_motivation = Column(Text, default="")
    customer_expectation = Column(Text, default="")
    pain_point = Column(Text, default="")
    root_cause = Column(Text, default="Insufficient evidence")
    root_cause_supported = Column(Boolean, default=False)
    root_cause_evidence_quote = Column(Text, default="")
    competitor_or_alternative = Column(String(200), default="None mentioned")
    repurchase_intention = Column(String(50), default="Unknown")  # High, Medium, Low, Churn / Will Not Return, Unknown
    churn_signals_json = Column(JSON, default=list)
    retention_drivers_json = Column(JSON, default=list)
    unmet_needs_json = Column(JSON, default=list)
    emotional_state = Column(String(80), default="Neutral")
    experience_type = Column(String(60), default="Actual Experience")  # Actual Experience | Hypothetical Opinion

    # Segmentation fields (explicitly Unknown unless supported by record)
    customer_type = Column(String(50), default="Unknown")  # First-time, Repeat, Unknown
    price_sensitivity = Column(String(40), default="Unknown")  # High, Medium, Low, Unknown
    household_type = Column(String(80), default="Unknown")
    acquisition_channel = Column(String(80), default="Unknown")
    service_frequency = Column(String(80), default="Unknown")

    confidence_score = Column(Float, default=0.75)
    ai_model_used = Column(String(100), default="local-nlp-analyzer")
    analyzed_at = Column(DateTime, default=datetime.utcnow)

    # Human Validation / QA
    human_review_status = Column(String(30), default="unreviewed", index=True)  # unreviewed, approved, edited, rejected
    human_reviewer_notes = Column(Text, default="")
    human_reviewed_at = Column(DateTime, nullable=True)
    classification_consistent = Column(Boolean, nullable=True)

    # Vector embedding stored as JSON float array for portable semantic search
    embedding_json = Column(JSON, default=list)

    feedback = relationship("FeedbackRecord", back_populates="analysis")


class ThemeCluster(Base):
    __tablename__ = "theme_clusters"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, default="")
    is_seed_hypothesis = Column(Boolean, default=True)
    is_emerging = Column(Boolean, default=False)
    trend_direction = Column(String(30), default="stable")  # increasing, stable, decreasing
    mention_count = Column(Integer, default=0)  # Deduplicated count
    unique_customer_count = Column(Integer, default=0)
    pct_of_analyzed = Column(Float, default=0.0)
    confidence_score = Column(Float, default=0.7)
    confidence_level = Column(String(20), default="Medium")  # High, Medium, Low
    single_source_flag = Column(Boolean, default=False)
    sentiment_distribution_json = Column(JSON, default=dict)
    source_distribution_json = Column(JSON, default=dict)
    category_distribution_json = Column(JSON, default=dict)
    sub_themes_json = Column(JSON, default=list)
    root_cause_patterns_json = Column(JSON, default=list)
    contradictory_examples_json = Column(JSON, default=list)
    representative_quotes_json = Column(JSON, default=list)
    trend_over_time_json = Column(JSON, default=list)
    human_review_status = Column(String(30), default="unreviewed")
    human_reviewer_notes = Column(Text, default="")
    data_mode = Column(String(20), default="real", index=True)  # real | synthetic
    updated_at = Column(DateTime, default=datetime.utcnow)


class FeedbackThemeLink(Base):
    __tablename__ = "feedback_theme_links"

    id = Column(Integer, primary_key=True, index=True)
    feedback_id = Column(Integer, ForeignKey("feedback_records.id"), nullable=False, index=True)
    theme_id = Column(Integer, ForeignKey("theme_clusters.id"), nullable=False, index=True)
    similarity_score = Column(Float, default=0.0)


class Opportunity(Base):
    __tablename__ = "opportunities"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    customer_problem = Column(Text, nullable=False)
    target_segment = Column(String(200), default="All post-service customers")
    supporting_evidence_summary = Column(Text, default="")
    supporting_feedback_ids_json = Column(JSON, default=list)
    quotations_json = Column(JSON, default=list)
    current_workaround = Column(Text, default="")
    unmet_need = Column(Text, default="")
    proposed_intervention = Column(Text, default="")
    expected_90d_repeat_impact = Column(Text, default="")
    confidence_level = Column(String(20), default="Medium")
    confidence_score = Column(Float, default=0.7)
    is_hypothesis = Column(Boolean, default=True)
    research_gaps_json = Column(JSON, default=list)
    validation_experiment = Column(Text, default="")
    success_metric = Column(String(255), default="")

    # Scoring (0-100 each)
    pain_intensity_score = Column(Float, default=0.0)       # weight 25%
    repeat_influence_score = Column(Float, default=0.0)     # weight 30%
    evidence_strength_score = Column(Float, default=0.0)    # weight 20%
    frequency_score = Column(Float, default=0.0)            # weight 15%
    feasibility_score = Column(Float, default=0.0)          # weight 10%
    overall_score = Column(Float, default=0.0)

    status = Column(String(30), default="proposed")
    human_review_status = Column(String(30), default="unreviewed")
    human_reviewer_notes = Column(Text, default="")
    data_mode = Column(String(20), default="real", index=True)
    updated_at = Column(DateTime, default=datetime.utcnow)


class CompanyContextDoc(Base):
    __tablename__ = "company_context_docs"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(300), nullable=False)
    source_url = Column(String(1000), nullable=False)
    extracted_text = Column(Text, default="")
    key_metrics_json = Column(JSON, default=dict)
    service_categories_json = Column(JSON, default=list)
    strategic_priorities_json = Column(JSON, default=list)
    status = Column(String(40), default="pending")
    fetched_at = Column(DateTime, nullable=True)


class IngestionLog(Base):
    __tablename__ = "ingestion_logs"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("data_sources.id"), nullable=False, index=True)
    started_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)
    status = Column(String(40), nullable=False)
    records_fetched = Column(Integer, default=0)
    records_new = Column(Integer, default=0)
    duplicates_found = Column(Integer, default=0)
    error_message = Column(Text, default="")

    source = relationship("DataSource", back_populates="ingestion_logs")


class ValidationAudit(Base):
    __tablename__ = "validation_audits"

    id = Column(Integer, primary_key=True, index=True)
    entity_type = Column(String(50), nullable=False)  # feedback_analysis, theme, opportunity
    entity_id = Column(Integer, nullable=False, index=True)
    reviewer = Column(String(100), default="Product Researcher")
    action = Column(String(30), nullable=False)  # approve, edit, reject, reclassify
    original_json = Column(JSON, default=dict)
    updated_json = Column(JSON, default=dict)
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
