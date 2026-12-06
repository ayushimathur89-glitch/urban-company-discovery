import React from 'react';
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Tooltip,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
} from 'recharts';
import { ArrowRight, Sparkles, TrendingUp, AlertTriangle, CheckCircle2, FileText } from 'lucide-react';
import { ConfidenceBadge, EmptyState, KpiCard } from './SharedUI';

const SENTIMENT_COLORS: Record<string, string> = {
  Positive: '#10b981',
  Negative: '#ef4444',
  Mixed: '#f59e0b',
  Neutral: '#64748b',
};

export const OverviewTab: React.FC<{
  overview: any;
  companyContext: any;
  onNavigate: (tab: string) => void;
}> = ({ overview, companyContext, onNavigate }) => {
  if (!overview || overview.unique_feedback_records === 0) {
    return (
      <EmptyState
        title="No Real-Time Feedback Ingested Yet"
        description="Go to Sources & Live Scraper to scrape public URLs in real time, enter a custom URL, or import a CSV of customer reviews."
        action={
          <button
            onClick={() => onNavigate('sources')}
            className="px-4 py-2 rounded-lg bg-navy-700 text-white text-sm font-medium hover:bg-navy-800"
          >
            Go to Sources &amp; CSV Import
          </button>
        }
      />
    );
  }

  const sentimentData = Object.entries(overview.sentiment_distribution || {}).map(([name, value]) => ({
    name,
    value: Number(value),
  }));

  const painData = (overview.top_pain_points || []).map((p: any) => ({
    name: p.name.length > 32 ? p.name.slice(0, 32) + '…' : p.name,
    mentions: p.mentions,
  }));

  const ctxDoc = companyContext?.documents?.[0];

  return (
    <div className="space-y-6">
      {/* Top KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <KpiCard
          title="Total Feedback Collected"
          value={overview.total_feedback_collected}
          subtitle={`${overview.duplicates_removed} duplicate/cross-posted removed`}
          accent="navy"
        />
        <KpiCard
          title="Unique Feedback Records"
          value={overview.unique_feedback_records}
          subtitle={`${overview.analyzed_records} AI-analyzed`}
          accent="blue"
        />
        <KpiCard
          title="Sources Analyzed"
          value={`${overview.sources_with_data} active`}
          subtitle={`${overview.total_sources_registered} registered (${overview.restricted_sources_count} restricted)`}
          accent="purple"
        />
        <KpiCard
          title="Negative / Mixed Share"
          value={`${
            overview.unique_feedback_records
              ? Math.round(
                  (((overview.sentiment_distribution?.Negative || 0) +
                    (overview.sentiment_distribution?.Mixed || 0)) /
                    overview.unique_feedback_records) *
                    100
                )
              : 0
          }%`}
          subtitle="Subject to negative review bias"
          accent="rose"
        />
        <KpiCard
          title="Data Freshness"
          value={overview.data_freshness ? new Date(overview.data_freshness).toLocaleDateString() : 'Demo / Local'}
          subtitle={`Mode: ${overview.data_mode.toUpperCase()}`}
          accent="emerald"
        />
      </div>

      {/* Sentiment + Top Pain Points */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-slate-900">Sentiment Distribution (Deduplicated)</h3>
            <span className="text-xs text-slate-500">n = {overview.unique_feedback_records}</span>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={sentimentData} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={55} outerRadius={88} paddingAngle={3}>
                  {sentimentData.map((entry) => (
                    <Cell key={entry.name} fill={SENTIMENT_COLORS[entry.name] || '#64748b'} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="grid grid-cols-2 gap-2 mt-2">
            {sentimentData.map((s) => (
              <div key={s.name} className="flex items-center justify-between text-xs bg-slate-50 px-2.5 py-1.5 rounded-md">
                <span className="flex items-center gap-1.5 font-medium text-slate-700">
                  <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: SENTIMENT_COLORS[s.name] }} />
                  {s.name}
                </span>
                <span className="font-semibold text-slate-900">{s.value}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="lg:col-span-7 bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-slate-900">Top Customer Pain Points & Themes</h3>
            <button onClick={() => onNavigate('themes')} className="text-xs font-medium text-blue-600 hover:underline flex items-center gap-1">
              Explore Themes <ArrowRight className="w-3 h-3" />
            </button>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={painData} layout="vertical" margin={{ left: 12, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="name" width={190} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="mentions" fill="#253b6e" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Retention Drivers, Emerging Themes & Priority Opportunities */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center gap-2 mb-3">
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            <h3 className="text-sm font-semibold text-slate-900">Top Retention Drivers</h3>
          </div>
          <div className="space-y-2.5">
            {(overview.top_retention_drivers || []).length === 0 ? (
              <p className="text-xs text-slate-500">No explicit retention drivers detected yet.</p>
            ) : (
              overview.top_retention_drivers.map((d: any, idx: number) => (
                <div key={idx} className="flex items-start justify-between gap-2 text-xs bg-emerald-50/60 border border-emerald-100 rounded-lg p-2.5">
                  <span className="text-slate-800 font-medium">{d.driver}</span>
                  <span className="font-semibold text-emerald-700 whitespace-nowrap">{d.mentions} mentions</span>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center gap-2 mb-3">
            <TrendingUp className="w-4 h-4 text-purple-600" />
            <h3 className="text-sm font-semibold text-slate-900">Emerging & Rising Themes</h3>
          </div>
          <div className="space-y-2.5">
            {(overview.emerging_themes || []).length === 0 ? (
              <p className="text-xs text-slate-500">All themes currently stable.</p>
            ) : (
              overview.emerging_themes.map((t: any) => (
                <div key={t.id} className="flex items-start justify-between gap-2 text-xs bg-purple-50/60 border border-purple-100 rounded-lg p-2.5">
                  <div>
                    <div className="font-semibold text-slate-800">{t.name}</div>
                    <div className="text-purple-700 mt-0.5">{t.is_emerging ? 'AI-Discovered Cluster' : `Trend: ${t.trend}`}</div>
                  </div>
                  <span className="font-semibold text-slate-700 whitespace-nowrap">{t.mentions} mentions</span>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-blue-600" />
              <h3 className="text-sm font-semibold text-slate-900">Priority 90-Day Opportunities</h3>
            </div>
            <button onClick={() => onNavigate('opportunities')} className="text-xs font-medium text-blue-600 hover:underline">
              Radar →
            </button>
          </div>
          <div className="space-y-2.5">
            {(overview.highest_priority_opportunities || []).map((o: any) => (
              <div key={o.id} className="border border-slate-200 rounded-lg p-2.5 hover:border-blue-300 transition">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-slate-900">{o.title}</span>
                  <span className="px-2 py-0.5 rounded bg-navy-700 text-white text-xs font-bold">{o.overall_score}/100</span>
                </div>
                <div className="mt-1.5 flex items-center justify-between">
                  <ConfidenceBadge level={o.confidence_level} />
                  <span className="text-[11px] text-slate-500">{o.supporting_count} evidence records</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Company Strategic Context + Research Integrity Reminder */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center gap-2">
              <FileText className="w-4 h-4 text-navy-700" />
              <h3 className="text-sm font-semibold text-slate-900">Company Context: Q2 FY27 Shareholders Letter</h3>
            </div>
            <span className="text-xs px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 font-medium">
              Status: {ctxDoc ? ctxDoc.status : overview.company_context_status}
            </span>
          </div>
          {ctxDoc && ctxDoc.status === 'synced' ? (
            <div className="space-y-2 text-xs text-slate-600">
              <p className="font-medium text-slate-800">Strategic Priorities Indexed:</p>
              <ul className="list-disc pl-4 space-y-1">
                {(ctxDoc.strategic_priorities || []).map((p: string, i: number) => (
                  <li key={i}>{p}</li>
                ))}
              </ul>
            </div>
          ) : (
            <p className="text-xs text-slate-600">
              Click <strong>Sync</strong> on the NSE Q2 FY27 Shareholder Letter PDF in Data Sources to parse Urban Company&apos;s official business model, service categories, and strategic priorities directly into the RAG engine.
            </p>
          )}
        </div>

        <div className="bg-amber-50/70 rounded-xl border border-amber-200 p-5">
          <div className="flex items-center gap-2 text-amber-900 font-semibold text-sm mb-1.5">
            <AlertTriangle className="w-4 h-4 text-amber-700" />
            Research Integrity Guardrail
          </div>
          <p className="text-xs text-amber-900/90 leading-relaxed">
            Public review volume reflects vocal extreme experiences, not true market prevalence. Customers who silently discontinue booking within 90 days leave zero public complaints. Review the{' '}
            <button onClick={() => onNavigate('bias')} className="underline font-semibold">
              Bias &amp; Research Gaps
            </button>{' '}
            module before finalizing product bets.
          </p>
        </div>
      </div>
    </div>
  );
};
