import React from 'react';
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts';
import { ShieldAlert, AlertTriangle, ClipboardCheck, CheckCircle2 } from 'lucide-react';
import { KpiCard } from './SharedUI';

export const BiasTab: React.FC<{ bias: any }> = ({ bias }) => {
  if (!bias) return null;

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <KpiCard title="Evidence Confidence Score" value={`${bias.evidence_confidence_score}/100`} subtitle="Source diversity + depth + multi-source themes" accent="purple" />
        <KpiCard title="Unique Analyzed Records" value={bias.total_unique_analyzed} subtitle={`Mode: ${bias.data_mode}`} accent="navy" />
        <KpiCard title="Single-Source Theme Warnings" value={(bias.single_source_themes || []).length} subtitle="Need cross-platform corroboration" accent="amber" />
        <KpiCard title="Silent Churn Visibility" value="0%" subtitle="Cannot be observed in public reviews" accent="rose" />
      </div>

      {/* Representation Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">Source Platform Representation</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bias.source_representation || []} layout="vertical" margin={{ left: 10, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="platform" width={120} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#2563eb" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">Service Category Representation</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bias.category_representation || []} layout="vertical" margin={{ left: 10, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="category" width={175} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#6d28d9" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* 9 Bias Safeguards Audit */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <div className="flex items-center gap-2 mb-3">
          <ShieldAlert className="w-4 h-4 text-amber-600" />
          <h3 className="text-sm font-semibold text-slate-900">Research Bias &amp; Data Quality Audit (All 9 Biases Monitored)</h3>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {(bias.biases || []).map((b: any) => (
            <div key={b.bias_name} className="border border-slate-200 rounded-lg p-3.5 text-xs space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold text-slate-900">{b.bias_name}</span>
                <span
                  className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                    b.severity === 'Critical' || b.severity === 'High'
                      ? 'bg-rose-100 text-rose-800'
                      : b.severity === 'Medium'
                      ? 'bg-amber-100 text-amber-800'
                      : 'bg-slate-100 text-slate-700'
                  }`}
                >
                  {b.severity}
                </span>
              </div>
              <div className="font-medium text-navy-700">{b.observed_metric}</div>
              <p className="text-slate-600">{b.explanation}</p>
              <div className="bg-slate-50 p-2 rounded text-slate-700">
                <strong>Safeguard:</strong> {b.safeguard}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Silent Churn & Primary Research Plan */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
        <div className="flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-rose-600" />
          <h3 className="text-sm font-semibold text-slate-900">Silent Churn Research Gaps &amp; Recommended Primary Studies</h3>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          <div className="bg-rose-50/60 border border-rose-200 rounded-lg p-3.5">
            <div className="font-semibold text-rose-900 mb-1.5">Missing Customer Segments (Blind Spots)</div>
            <ul className="list-disc pl-4 space-y-1 text-rose-900/90">
              {(bias.missing_segments || []).map((m: string, i: number) => (
                <li key={i}>{m}</li>
              ))}
            </ul>
          </div>
          <div className="bg-amber-50/60 border border-amber-200 rounded-lg p-3.5">
            <div className="font-semibold text-amber-900 mb-1.5">Single-Source Themes Flagged</div>
            {(bias.single_source_themes || []).length === 0 ? (
              <p className="text-emerald-800">All discovered themes are corroborated across 2+ independent sources.</p>
            ) : (
              <ul className="list-disc pl-4 space-y-1 text-amber-900">
                {bias.single_source_themes.map((t: any) => (
                  <li key={t.id}>
                    <strong>{t.name}</strong> ({t.mentions} mentions, only on {t.sources.join(', ')})
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border border-slate-200 rounded-lg overflow-hidden">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="py-2.5 px-3 font-semibold">Recommended Research Method</th>
                <th className="py-2.5 px-3 font-semibold">Target Cohort</th>
                <th className="py-2.5 px-3 font-semibold">Core Question</th>
                <th className="py-2.5 px-3 font-semibold">Public Data vs Internal Hypothesis</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(bias.silent_churn_research_plan || []).map((row: any, i: number) => (
                <tr key={i}>
                  <td className="py-2.5 px-3 font-semibold text-slate-900">{row.method}</td>
                  <td className="py-2.5 px-3 text-slate-700">{row.target_cohort}</td>
                  <td className="py-2.5 px-3 text-slate-700">{row.research_question}</td>
                  <td className="py-2.5 px-3 text-slate-600">{row.distinction}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export const QATab: React.FC<{ validation: any; onNavigate: (tab: string) => void }> = ({ validation, onNavigate }) => {
  if (!validation) return null;

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        <KpiCard
          title="Human-Reviewed Accuracy"
          value={validation.classification_accuracy_pct !== null ? `${validation.classification_accuracy_pct}%` : 'Not Yet Measured'}
          subtitle={validation.classification_accuracy_note}
          accent={validation.classification_accuracy_pct !== null ? 'emerald' : 'amber'}
        />
        <KpiCard
          title="Source Attribution Completeness"
          value={`${validation.source_attribution_completeness_pct}%`}
          subtitle={`${validation.total_records} total records traced to URL + text`}
          accent="blue"
        />
        <KpiCard
          title="Duplicate Detection Rate"
          value={`${validation.duplicate_detection_rate_pct}%`}
          subtitle={`${validation.duplicate_records} duplicates isolated from counts`}
          accent="purple"
        />
        <KpiCard
          title="Theme Clustering Consistency"
          value={validation.theme_clustering_consistency_pct !== null ? `${validation.theme_clustering_consistency_pct}%` : 'N/A'}
          subtitle="Multi-source themes with >= 2 unique mentions"
          accent="navy"
        />
        <KpiCard
          title="Unsupported Inference Rate"
          value={`${validation.unsupported_inference_rate_pct}%`}
          subtitle="Root causes claimed without quote evidence"
          accent="rose"
        />
        <KpiCard
          title="Opportunity Citation Coverage"
          value={validation.citation_coverage_pct !== null ? `${validation.citation_coverage_pct}%` : 'N/A'}
          subtitle="Opportunities linked to verbatim records"
          accent="emerald"
        />
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <ClipboardCheck className="w-4 h-4 text-blue-600" />
            Human-in-the-Loop Validation Workflow
          </div>
          <p className="text-xs text-slate-600">
            Currently <strong>{validation.human_reviewed_count}</strong> of <strong>{validation.analyzed_count}</strong> analyzed records have been reviewed by a human researcher. Use the Customer Voice tab to approve, reclassify, or flag records.
          </p>
        </div>
        <button
          onClick={() => onNavigate('voice')}
          className="px-4 py-2 rounded-lg bg-navy-700 text-white text-xs font-medium hover:bg-navy-800"
        >
          Review Records in Customer Voice →
        </button>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <h3 className="text-sm font-semibold text-slate-900 mb-3">Human Validation Audit Trail</h3>
        {(validation.recent_audits || []).length === 0 ? (
          <p className="text-xs text-slate-500">No human reviews submitted yet. Validation accuracy will populate only once human reviews are recorded.</p>
        ) : (
          <div className="space-y-2 text-xs">
            {validation.recent_audits.map((a: any) => (
              <div key={a.id} className="flex items-center justify-between bg-slate-50 px-3 py-2 rounded-lg border border-slate-100">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                  <span>
                    <strong>{a.reviewer}</strong> performed <strong className="uppercase">{a.action}</strong> on {a.entity_type} #{a.entity_id}
                    {a.notes ? ` — "${a.notes}"` : ''}
                  </span>
                </div>
                <span className="text-slate-400">{a.created_at ? new Date(a.created_at).toLocaleString() : ''}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
