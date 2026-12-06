export type DataMode = 'real';

export interface HealthInfo {
  status: string;
  openai_configured: boolean;
  openai_model: string;
  real_records_total: number;
  real_records_unique: number;
}

export interface DataSourceItem {
  id: number;
  slug: string;
  name: string;
  platform: string;
  source_group: string;
  url: string;
  ingestion_method: string;
  status: 'pending' | 'synced' | 'restricted' | 'partial' | 'error';
  status_message: string;
  error_log: string;
  record_count: number;
  unique_record_count: number;
  last_sync_at: string | null;
  last_attempted_at: string | null;
  next_scheduled_sync_at: string | null;
  notes: string;
}

export interface FeedbackAnalysisItem {
  sentiment: 'Positive' | 'Negative' | 'Neutral' | 'Mixed';
  customer_intent: string;
  service_category: string;
  journey_stages: string[];
  primary_issue_or_motivation: string;
  customer_expectation: string;
  pain_point: string;
  root_cause: string;
  root_cause_supported: boolean;
  root_cause_evidence_quote: string;
  competitor_or_alternative: string;
  repurchase_intention: string;
  churn_signals: string[];
  retention_drivers: string[];
  unmet_needs: string[];
  emotional_state: string;
  experience_type: string;
  customer_type: string;
  price_sensitivity: string;
  confidence_score: number;
  ai_model_used: string;
  human_review_status: string;
  human_reviewer_notes: string;
}

export interface FeedbackItem {
  id: number;
  platform: string;
  source_url: string;
  author: string;
  title: string;
  original_text: string;
  cleaned_text: string;
  rating: number | null;
  city: string;
  published_at: string | null;
  collected_at: string | null;
  is_duplicate: boolean;
  duplicate_of_id: number | null;
  is_synthetic: boolean;
  analysis: FeedbackAnalysisItem | null;
}

export interface ThemeItem {
  id: number;
  name: string;
  description: string;
  is_seed_hypothesis: boolean;
  is_emerging: boolean;
  trend_direction: string;
  mention_count: number;
  unique_customer_count: number;
  pct_of_analyzed: number;
  confidence_score: number;
  confidence_level: string;
  single_source_flag: boolean;
  sentiment_distribution: Record<string, number>;
  source_distribution: Record<string, number>;
  category_distribution: Record<string, number>;
  sub_themes: string[];
  root_cause_patterns: string[];
  contradictory_examples: any[];
  representative_quotes: any[];
  trend_over_time: { period: string; mentions: number }[];
  human_review_status: string;
  human_reviewer_notes: string;
}

export interface OpportunityItem {
  id: number;
  title: string;
  customer_problem: string;
  target_segment: string;
  supporting_evidence_summary: string;
  supporting_feedback_ids: number[];
  quotations: any[];
  current_workaround: string;
  unmet_need: string;
  proposed_intervention: string;
  expected_90d_repeat_impact: string;
  confidence_level: string;
  confidence_score: number;
  is_hypothesis: boolean;
  research_gaps: string[];
  validation_experiment: string;
  success_metric: string;
  scores: {
    pain_intensity: number;
    repeat_influence: number;
    evidence_strength: number;
    frequency: number;
    feasibility: number;
    overall: number;
  };
  status: string;
  human_review_status: string;
}
