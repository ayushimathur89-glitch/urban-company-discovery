import React from 'react';
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts';
import { CheckCircle2, XCircle, Repeat, Users } from 'lucide-react';
import { EmptyState, SourceLink } from './SharedUI';

export const RetentionTab: React.FC<{
  discovery: any;
}> = ({ discovery }) => {
  if (!discovery || discovery.total_records === 0) {
    return (
      <EmptyState
        title="No Retention Intelligence Available Yet"
        description="Ingest and analyze customer feedback to compare retention drivers, churn signals, and external alternatives."
      />
    );
  }

  const retChurn = discovery.retention_vs_churn || {};
  const alts = discovery.alternatives_outside_app || [];
  const lang = discovery.customer_language || {};
  const seg = discovery.segmentation || {};

  return (
    <div className="space-y-6">
      {/* Retention Drivers vs Churn Signals */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center gap-2 mb-3">
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            <h3 className="text-sm font-semibold text-slate-900">
              Retention Drivers (Loyal / Positive Cohort n={retChurn.loyal_cohort_size || 0})
            </h3>
          </div>
          <div className="space-y-2">
            {(retChurn.top_retention_drivers || []).map((d: any, i: number) => (
              <div key={i} className="flex items-center justify-between text-xs bg-emerald-50/70 border border-emerald-100 rounded-lg px-3 py-2">
                <span className="font-medium text-slate-800">{d.driver}</span>
                <span className="font-semibold text-emerald-700">{d.mentions} mentions</span>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center gap-2 mb-3">
            <XCircle className="w-4 h-4 text-rose-600" />
            <h3 className="text-sm font-semibold text-slate-900">
              Churn Signals &amp; Repeat Barriers (At-Risk Cohort n={retChurn.churn_risk_cohort_size || 0})
            </h3>
          </div>
          <div className="space-y-2">
            {(retChurn.top_churn_signals || []).map((c: any, i: number) => (
              <div key={i} className="flex items-center justify-between text-xs bg-rose-50/70 border border-rose-100 rounded-lg px-3 py-2">
                <span className="font-medium text-slate-800">{c.signal}</span>
                <span className="font-semibold text-rose-700">{c.mentions} mentions</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Alternatives Outside the App */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Alternatives Customers Use Outside Urban Company</h3>
            <p className="text-xs text-slate-500">Where customers turn when they don&apos;t rebook UC within 90 days.</p>
          </div>
          <div className="flex items-center gap-3 text-xs bg-blue-50 text-blue-800 px-3 py-1.5 rounded-lg">
            <Repeat className="w-4 h-4" />
            <span>
              Same-category repeat mentions: <strong>{retChurn.same_vs_cross_category?.same_category_repeat_mentions || 0}</strong> · Cross-category: <strong>{retChurn.same_vs_cross_category?.cross_category_repeat_mentions || 0}</strong>
            </span>
          </div>
        </div>
        {alts.length === 0 ? (
          <p className="text-xs text-slate-500">No external alternatives explicitly named yet in this dataset.</p>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <div className="lg:col-span-5 h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={alts} layout="vertical" margin={{ left: 10, right: 16 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="alternative" width={180} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="mentions" fill="#6d28d9" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="lg:col-span-7 space-y-2.5 max-h-60 overflow-y-auto pr-1">
              {alts.map((a: any) => (
                <div key={a.alternative} className="border border-slate-200 rounded-lg p-3 text-xs space-y-1.5">
                  <div className="flex justify-between font-semibold text-slate-900">
                    <span>{a.alternative}</span>
                    <span className="text-purple-700">{a.mentions} mentions ({a.pct_of_total}%)</span>
                  </div>
                  {a.citations?.[0] && (
                    <div className="text-slate-600">
                      &ldquo;{a.citations[0].quote}&rdquo; — <SourceLink url={a.citations[0].source_url} label={`#${a.citations[0].feedback_id} ${a.citations[0].platform}`} />
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Customer Language: Verbatim Repeat vs Non-Repeat */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <h3 className="text-sm font-semibold text-slate-900">Customer Language: Why They Book Again</h3>
          {(lang.repeat_quotes || []).map((q: any, i: number) => (
            <div key={i} className="text-xs bg-emerald-50/40 border border-emerald-200 rounded-lg p-3 space-y-1">
              <p className="text-slate-800">&ldquo;{q.quote}&rdquo;</p>
              <div className="flex justify-between text-slate-500">
                <span>{q.service_category} · {q.platform}</span>
                <SourceLink url={q.source_url} label={`#${q.feedback_id}`} />
              </div>
            </div>
          ))}
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <h3 className="text-sm font-semibold text-slate-900">Customer Language: Why They Do Not Return</h3>
          {(lang.non_repeat_quotes || []).map((q: any, i: number) => (
            <div key={i} className="text-xs bg-rose-50/40 border border-rose-200 rounded-lg p-3 space-y-1">
              <p className="text-slate-800">&ldquo;{q.quote}&rdquo;</p>
              <div className="flex justify-between text-slate-500">
                <span>{q.service_category} · {q.platform}</span>
                <SourceLink url={q.source_url} label={`#${q.feedback_id}`} />
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Explicit Segmentation Breakdown (Never Inferred) */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <div className="flex items-center gap-2 mb-1">
          <Users className="w-4 h-4 text-navy-700" />
          <h3 className="text-sm font-semibold text-slate-900">Customer Segmentation (Explicitly Supported Attributes Only)</h3>
        </div>
        <p className="text-xs text-slate-500 mb-4">
          Attributes not explicitly stated in customer text are strictly marked <strong>Unknown</strong>—never guessed.
        </p>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
          {[
            { title: 'By Service Category', rows: seg.by_service_category || [] },
            { title: 'By City (Explicit Only)', rows: seg.by_city || [] },
            { title: 'By First-Time vs Repeat', rows: seg.by_customer_type || [] },
          ].map((panel) => (
            <div key={panel.title} className="border border-slate-200 rounded-lg p-3">
              <div className="font-semibold text-slate-800 mb-2">{panel.title}</div>
              <div className="space-y-1.5">
                {panel.rows.map((r: any) => (
                  <div key={r.segment} className="flex items-center justify-between bg-slate-50 px-2.5 py-1.5 rounded">
                    <span className="text-slate-700 truncate pr-2">{r.segment}</span>
                    <span className="font-semibold text-slate-900 whitespace-nowrap">
                      {r.count} ({r.pct}%) · <span className="text-rose-600">{r.negative_pct}% neg</span>
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
