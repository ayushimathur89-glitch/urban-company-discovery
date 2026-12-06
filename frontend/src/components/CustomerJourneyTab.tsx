import React from 'react';
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts';
import { EmptyState, SentimentBadge, SourceLink } from './SharedUI';

export const CustomerJourneyTab: React.FC<{
  discovery: any;
}> = ({ discovery }) => {
  if (!discovery || discovery.total_records === 0) {
    return (
      <EmptyState
        title="No Customer Journey Data Yet"
        description="Analyze customer feedback to map multi-label journey stages, need triggers, and post-booking expectations."
      />
    );
  }

  const stages = discovery.journey_breakdown || [];
  const postBooking = discovery.post_booking_expectations || {};
  const triggers = discovery.need_recognition?.triggers || [];

  return (
    <div className="space-y-6">
      {/* 9-Stage Journey Visualization */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <div className="mb-3">
          <h3 className="text-sm font-semibold text-slate-900">9-Stage Multi-Label Customer Journey Coverage</h3>
          <p className="text-xs text-slate-500">
            Feedback items can belong to multiple stages (e.g., Service Delivery + Post-Service + Churn). Total unique analyzed: {discovery.total_records}.
          </p>
        </div>
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={stages} margin={{ left: 10, right: 16, bottom: 20 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="stage" tick={{ fontSize: 11 }} angle={-15} textAnchor="end" height={55} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="count" fill="#1b2c54" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Need Recognition & Post-Booking Expectations */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Need Recognition: What Triggers a Booking?</h3>
            <p className="text-xs text-slate-500">Evidence-backed triggers observed across customer stories.</p>
          </div>
          <div className="space-y-3">
            {triggers.map((t: any) => (
              <div key={t.trigger} className="border border-slate-200 rounded-lg p-3">
                <div className="flex items-center justify-between text-xs font-semibold text-slate-900">
                  <span>{t.trigger}</span>
                  <span className="text-blue-700">{t.mentions} mentions ({t.pct}%)</span>
                </div>
                {t.citations?.[0] && (
                  <p className="text-xs text-slate-600 mt-1.5 italic">
                    &ldquo;{t.citations[0].quote}&rdquo; — <SourceLink url={t.citations[0].source_url} label={t.citations[0].platform} />
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Post-Booking Expectations & Unmet Needs</h3>
            <p className="text-xs text-slate-500">
              What customers expect after a service ends ({postBooking.evidence_count || 0} relevant records).
            </p>
          </div>
          <div className="space-y-2">
            <h4 className="text-xs font-semibold text-slate-700 uppercase">Repeatedly Expressed Unmet Needs</h4>
            {(postBooking.unmet_post_service_needs || []).map((n: any, idx: number) => (
              <div key={idx} className="flex items-center justify-between text-xs bg-purple-50/70 border border-purple-100 rounded-lg px-3 py-2">
                <span className="font-medium text-slate-800">{n.need}</span>
                <span className="font-semibold text-purple-700">{n.count} mentions</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Stage-by-Stage Friction & Evidence Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {stages.filter((s: any) => s.count > 0).map((s: any) => (
          <div key={s.stage} className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between">
                <h4 className="text-sm font-bold text-slate-900">{s.stage}</h4>
                <span className="text-xs font-semibold px-2 py-0.5 rounded bg-navy-50 text-navy-700">
                  {s.count} ({s.pct}%)
                </span>
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5 text-[11px]">
                {Object.entries(s.sentiment || {}).map(([sent, cnt]) => (
                  <span key={sent} className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700">
                    {sent}: {String(cnt)}
                  </span>
                ))}
              </div>
              <div className="mt-3 space-y-2">
                {(s.sample_evidence || []).slice(0, 2).map((ev: any, i: number) => (
                  <div key={i} className="text-xs bg-slate-50 rounded p-2 border border-slate-100 space-y-1">
                    <div className="flex items-center justify-between">
                      <SentimentBadge sentiment={ev.sentiment} />
                      <SourceLink url={ev.source_url} label={`#${ev.feedback_id} ${ev.platform}`} />
                    </div>
                    <p className="text-slate-700 line-clamp-3">&ldquo;{ev.quote}&rdquo;</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
