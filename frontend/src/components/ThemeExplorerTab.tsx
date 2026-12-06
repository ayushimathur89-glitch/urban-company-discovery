import React, { useState } from 'react';
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, LineChart, Line } from 'recharts';
import { Sparkles, AlertTriangle, ChevronRight, X } from 'lucide-react';
import { ThemeItem } from '../types';
import { api } from '../api';
import { ConfidenceBadge, EmptyState, SentimentBadge, SourceLink } from './SharedUI';

export const ThemeExplorerTab: React.FC<{
  themes: ThemeItem[];
}> = ({ themes }) => {
  const [selectedTheme, setSelectedTheme] = useState<ThemeItem | null>(themes[0] || null);
  const [drilldownRecords, setDrilldownRecords] = useState<any[]>([]);
  const [loadingDrilldown, setLoadingDrilldown] = useState(false);

  const openThemeDrilldown = async (theme: ThemeItem) => {
    setSelectedTheme(theme);
    setLoadingDrilldown(true);
    try {
      const res = await api.themeFeedback(theme.id);
      setDrilldownRecords(res.records || []);
    } finally {
      setLoadingDrilldown(false);
    }
  };

  if (!themes || themes.length === 0) {
    return (
      <EmptyState
        title="No Theme Clusters Discovered Yet"
        description="Ingest feedback records and click 'Run AI Analysis' to automatically cluster semantic themes."
      />
    );
  }

  const chartData = themes.map((t) => ({
    name: t.name.length > 26 ? t.name.slice(0, 26) + '…' : t.name,
    mentions: t.mention_count,
    pct: t.pct_of_analyzed,
  }));

  const active = selectedTheme || themes[0];

  return (
    <div className="space-y-6">
      {/* Top Frequency Chart */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <div className="flex items-center justify-between mb-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Deduplicated Theme Frequency Across Feedback</h3>
            <p className="text-xs text-slate-500">Click any theme card below to inspect underlying verbatim customer records, contradictory views, and root-cause patterns.</p>
          </div>
        </div>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ left: 10, right: 16, bottom: 20 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="name" tick={{ fontSize: 10 }} angle={-15} textAnchor="end" height={60} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="mentions" fill="#2563eb" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Theme List */}
        <div className="lg:col-span-5 space-y-2.5">
          {themes.map((t) => {
            const isActive = active?.id === t.id;
            return (
              <button
                key={t.id}
                onClick={() => openThemeDrilldown(t)}
                className={`w-full text-left p-4 rounded-xl border transition ${
                  isActive ? 'bg-navy-50/70 border-navy-600 shadow-sm' : 'bg-white border-slate-200 hover:border-blue-300'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="font-semibold text-sm text-slate-900">{t.name}</div>
                  <ChevronRight className="w-4 h-4 text-slate-400 flex-shrink-0 mt-0.5" />
                </div>
                <p className="text-xs text-slate-600 mt-1 line-clamp-2">{t.description}</p>
                <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[11px]">
                  <span className="px-2 py-0.5 rounded bg-navy-700 text-white font-semibold">
                    {t.mention_count} mentions ({t.pct_of_analyzed}%)
                  </span>
                  <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                    {t.unique_customer_count} unique users
                  </span>
                  <ConfidenceBadge level={t.confidence_level} score={t.confidence_score} />
                  {t.is_emerging && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-purple-100 text-purple-800 font-semibold">
                      <Sparkles className="w-3 h-3" /> Emerging
                    </span>
                  )}
                  {t.single_source_flag && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-100 text-amber-800 font-medium">
                      <AlertTriangle className="w-3 h-3" /> Single-source
                    </span>
                  )}
                </div>
              </button>
            );
          })}
        </div>

        {/* Selected Theme Detail & Underlying Feedback Drilldown */}
        <div className="lg:col-span-7 bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-5">
          {active && (
            <>
              <div className="border-b border-slate-100 pb-4">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h3 className="text-base font-bold text-slate-900">{active.name}</h3>
                    <p className="text-xs text-slate-600 mt-1">{active.description}</p>
                  </div>
                  <span className="text-xs px-2.5 py-1 rounded-full bg-slate-100 font-semibold text-slate-700 capitalize">
                    Trend: {active.trend_direction}
                  </span>
                </div>

                {/* Source, Category & Sentiment Breakdown */}
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-4 text-xs">
                  <div className="bg-slate-50 p-3 rounded-lg">
                    <div className="font-semibold text-slate-700 mb-1.5">By Platform</div>
                    {Object.entries(active.source_distribution).map(([k, v]) => (
                      <div key={k} className="flex justify-between py-0.5">
                        <span className="text-slate-600">{k}</span>
                        <span className="font-semibold">{v}</span>
                      </div>
                    ))}
                  </div>
                  <div className="bg-slate-50 p-3 rounded-lg">
                    <div className="font-semibold text-slate-700 mb-1.5">By Category</div>
                    {Object.entries(active.category_distribution).map(([k, v]) => (
                      <div key={k} className="flex justify-between py-0.5">
                        <span className="text-slate-600 truncate pr-2">{k}</span>
                        <span className="font-semibold">{v}</span>
                      </div>
                    ))}
                  </div>
                  <div className="bg-slate-50 p-3 rounded-lg">
                    <div className="font-semibold text-slate-700 mb-1.5">By Sentiment</div>
                    {Object.entries(active.sentiment_distribution).map(([k, v]) => (
                      <div key={k} className="flex justify-between py-0.5">
                        <span className="text-slate-600">{k}</span>
                        <span className="font-semibold">{v}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* Trend Over Time */}
              {active.trend_over_time && active.trend_over_time.length > 1 && (
                <div>
                  <h4 className="text-xs font-semibold text-slate-700 uppercase tracking-wider mb-2">Mentions Over Time</h4>
                  <div className="h-36">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={active.trend_over_time}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                        <YAxis tick={{ fontSize: 11 }} />
                        <Tooltip />
                        <Line type="monotone" dataKey="mentions" stroke="#6d28d9" strokeWidth={2} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              )}

              {/* Contradictory Experiences */}
              {active.contradictory_examples && active.contradictory_examples.length > 0 && (
                <div className="bg-amber-50/60 border border-amber-200 rounded-lg p-3.5 text-xs space-y-2">
                  <div className="font-semibold text-amber-900">Contradictory Customer Experiences Detected</div>
                  {active.contradictory_examples.map((pair: any, i: number) => (
                    <div key={i} className="grid grid-cols-1 md:grid-cols-2 gap-2">
                      <div className="bg-white p-2.5 rounded border border-emerald-200">
                        <span className="font-semibold text-emerald-700">Positive ({pair.positive.platform}):</span>{' '}
                        &ldquo;{pair.positive.quote}&rdquo;
                      </div>
                      <div className="bg-white p-2.5 rounded border border-rose-200">
                        <span className="font-semibold text-rose-700">Negative ({pair.negative.platform}):</span>{' '}
                        &ldquo;{pair.negative.quote}&rdquo;
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Underlying Feedback Records */}
              <div>
                <h4 className="text-xs font-semibold text-slate-700 uppercase tracking-wider mb-2.5">
                  Underlying Traceable Customer Feedback ({drilldownRecords.length > 0 ? drilldownRecords.length : active.representative_quotes.length} shown)
                </h4>
                {loadingDrilldown ? (
                  <p className="text-xs text-slate-500">Loading supporting customer feedback...</p>
                ) : (
                  <div className="space-y-2.5 max-h-96 overflow-y-auto pr-1">
                    {(drilldownRecords.length > 0 ? drilldownRecords : active.representative_quotes).map((q: any, idx: number) => (
                      <div key={idx} className="border border-slate-200 rounded-lg p-3 text-xs space-y-1.5 bg-slate-50/50">
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-slate-400">#{q.feedback_id}</span>
                            <span className="font-semibold text-slate-800">{q.platform}</span>
                            <SentimentBadge sentiment={q.sentiment} />
                            <span className="text-slate-500">{q.service_category}</span>
                          </div>
                          <SourceLink url={q.source_url} label="Source" />
                        </div>
                        <p className="text-slate-700 leading-relaxed">&ldquo;{q.text}&rdquo;</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
