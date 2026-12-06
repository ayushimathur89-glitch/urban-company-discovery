import React, { useState } from 'react';
import {
  ResponsiveContainer,
  ScatterChart,
  Scatter,
  XAxis,
  YAxis,
  ZAxis,
  Tooltip,
  CartesianGrid,
  BarChart,
  Bar,
} from 'recharts';
import { FlaskConical, Target, Check, X } from 'lucide-react';
import { OpportunityItem } from '../types';
import { api } from '../api';
import { ConfidenceBadge, EmptyState, SourceLink } from './SharedUI';

export const OpportunityRadarTab: React.FC<{
  opportunities: OpportunityItem[];
  onRefresh: () => Promise<void>;
}> = ({ opportunities, onRefresh }) => {
  const [selected, setSelected] = useState<OpportunityItem | null>(opportunities[0] || null);
  const active = opportunities.find((o) => o.id === selected?.id) || opportunities[0];

  if (!opportunities || opportunities.length === 0) {
    return (
      <EmptyState
        title="No Scored Opportunities Yet"
        description="Ingest feedback and run the AI discovery pipeline to translate customer evidence into prioritized 90-day repeat opportunities."
      />
    );
  }

  const scatterData = opportunities.map((o) => ({
    name: o.title,
    feasibility: o.scores.feasibility,
    impact: o.scores.repeat_influence,
    overall: o.scores.overall,
    evidence: o.supporting_feedback_ids.length,
  }));

  const scoreBreakdown = active
    ? [
        { metric: 'Pain Intensity (25%)', score: active.scores.pain_intensity },
        { metric: '90d Repeat Impact (30%)', score: active.scores.repeat_influence },
        { metric: 'Evidence Strength (20%)', score: active.scores.evidence_strength },
        { metric: 'Frequency (15%)', score: active.scores.frequency },
        { metric: 'Feasibility (10%)', score: active.scores.feasibility },
      ]
    : [];

  const handleReview = async (id: number, action: 'approve' | 'reject') => {
    await api.reviewEntity('opportunity', id, { action });
    await onRefresh();
  };

  return (
    <div className="space-y-6">
      {/* Impact vs Feasibility Matrix + Score Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">90-Day Repeat Impact vs. Feasibility Matrix</h3>
          <p className="text-xs text-slate-500 mb-3">
            Bubble size reflects supporting customer evidence count. Weighted Score: Pain 25% · Repeat 30% · Evidence 20% · Frequency 15% · Feasibility 10%.
          </p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <ScatterChart margin={{ top: 10, right: 20, bottom: 10, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" dataKey="feasibility" name="Feasibility" domain={[50, 100]} tick={{ fontSize: 11 }} label={{ value: 'Feasibility →', position: 'insideBottom', offset: -2, fontSize: 11 }} />
                <YAxis type="number" dataKey="impact" name="90d Repeat Influence" domain={[70, 100]} tick={{ fontSize: 11 }} label={{ value: '90d Repeat Influence ↑', angle: -90, position: 'insideLeft', fontSize: 11 }} />
                <ZAxis type="number" dataKey="overall" range={[120, 480]} name="Overall Score" />
                <Tooltip cursor={{ strokeDasharray: '3 3' }} />
                <Scatter data={scatterData} fill="#2563eb" />
              </ScatterChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="lg:col-span-5 bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Selected Opportunity Scoring Breakdown</h3>
          <p className="text-xs text-slate-500 mb-3 truncate">{active?.title}</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={scoreBreakdown} layout="vertical" margin={{ left: 10, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="metric" width={150} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="score" fill="#1b2c54" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Ranked Opportunity Cards + Deep Detail */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 space-y-2.5">
          {opportunities.map((o, idx) => {
            const isSel = active?.id === o.id;
            return (
              <button
                key={o.id}
                onClick={() => setSelected(o)}
                className={`w-full text-left p-4 rounded-xl border transition ${
                  isSel ? 'bg-navy-50/70 border-navy-600 shadow-sm' : 'bg-white border-slate-200 hover:border-blue-300'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="text-sm font-bold text-slate-900">
                    #{idx + 1} {o.title}
                  </div>
                  <span className="px-2.5 py-0.5 rounded-md bg-navy-700 text-white text-xs font-bold whitespace-nowrap">
                    {o.scores.overall}/100
                  </span>
                </div>
                <p className="text-xs text-slate-600 mt-1 line-clamp-2">{o.customer_problem}</p>
                <div className="mt-2.5 flex flex-wrap items-center gap-2">
                  <ConfidenceBadge level={o.confidence_level} score={o.confidence_score} />
                  <span className="text-[11px] px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                    {o.supporting_feedback_ids.length} evidence records
                  </span>
                  {o.is_hypothesis && (
                    <span className="text-[11px] px-2 py-0.5 rounded bg-purple-100 text-purple-800 font-medium">
                      Strategic Hypothesis
                    </span>
                  )}
                </div>
              </button>
            );
          })}
        </div>

        {active && (
          <div className="lg:col-span-7 bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
              <div>
                <div className="flex items-center gap-2">
                  <span className="px-2.5 py-0.5 rounded bg-navy-700 text-white text-xs font-bold">
                    Overall Score: {active.scores.overall}/100
                  </span>
                  <ConfidenceBadge level={active.confidence_level} score={active.confidence_score} />
                  <span className="text-xs text-slate-500 capitalize">Review: {active.human_review_status}</span>
                </div>
                <h3 className="text-lg font-bold text-slate-900 mt-2">{active.title}</h3>
                <div className="text-xs text-slate-500 mt-0.5">Target Segment: <strong>{active.target_segment}</strong></div>
              </div>
              <div className="flex gap-2 text-xs">
                <button
                  onClick={() => handleReview(active.id, 'approve')}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-emerald-300 text-emerald-700 hover:bg-emerald-50"
                >
                  <Check className="w-3.5 h-3.5" /> Validate
                </button>
                <button
                  onClick={() => handleReview(active.id, 'reject')}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-rose-300 text-rose-700 hover:bg-rose-50"
                >
                  <X className="w-3.5 h-3.5" /> Deprioritize
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              <div className="bg-slate-50 rounded-lg p-3.5 space-y-1">
                <div className="font-semibold text-slate-800">Observed Customer Problem</div>
                <p className="text-slate-600 leading-relaxed">{active.customer_problem}</p>
              </div>
              <div className="bg-slate-50 rounded-lg p-3.5 space-y-1">
                <div className="font-semibold text-slate-800">Current Customer Workaround</div>
                <p className="text-slate-600 leading-relaxed">{active.current_workaround}</p>
              </div>
              <div className="bg-purple-50/60 border border-purple-100 rounded-lg p-3.5 space-y-1">
                <div className="font-semibold text-purple-900">Unmet Need</div>
                <p className="text-purple-900/90 leading-relaxed">{active.unmet_need}</p>
              </div>
              <div className="bg-blue-50/60 border border-blue-100 rounded-lg p-3.5 space-y-1">
                <div className="font-semibold text-blue-900">Proposed Product Intervention</div>
                <p className="text-blue-900/90 leading-relaxed">{active.proposed_intervention}</p>
              </div>
            </div>

            <div className="bg-emerald-50/70 border border-emerald-200 rounded-lg p-3.5 text-xs space-y-1">
              <div className="font-semibold text-emerald-900 flex items-center gap-1.5">
                <Target className="w-4 h-4" /> Expected Impact on 90-Day Repeat Booking
              </div>
              <p className="text-emerald-900/90">{active.expected_90d_repeat_impact}</p>
            </div>

            <div className="border border-amber-200 bg-amber-50/50 rounded-lg p-3.5 text-xs space-y-2">
              <div className="font-semibold text-amber-900 flex items-center gap-1.5">
                <FlaskConical className="w-4 h-4" /> Validation Experiment &amp; Research Gaps
              </div>
              <div><strong>Experiment:</strong> {active.validation_experiment}</div>
              <div><strong>Primary Success Metric:</strong> {active.success_metric}</div>
              <div className="text-amber-900/90">
                <strong>Open Research Gaps:</strong>
                <ul className="list-disc pl-4 mt-1 space-y-0.5">
                  {active.research_gaps.map((g, i) => (
                    <li key={i}>{g}</li>
                  ))}
                </ul>
              </div>
            </div>

            <div>
              <div className="text-xs font-semibold text-slate-700 mb-1.5">Supporting Evidence &amp; Customer Quotations</div>
              <p className="text-xs text-slate-500 mb-2">{active.supporting_evidence_summary}</p>
              <div className="space-y-2">
                {active.quotations.map((q: any, idx: number) => (
                  <div key={idx} className="text-xs bg-slate-50 border border-slate-200 rounded-lg p-2.5 flex flex-col gap-1">
                    <div className="flex justify-between text-slate-500">
                      <span>#{q.feedback_id} · <strong>{q.platform}</strong> · {q.service_category}</span>
                      <SourceLink url={q.source_url} label="Source" />
                    </div>
                    <p className="text-slate-800">&ldquo;{q.text}&rdquo;</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
