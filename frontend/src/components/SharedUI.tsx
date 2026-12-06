import React from 'react';
import { ExternalLink, AlertCircle, Database } from 'lucide-react';

export const SentimentBadge: React.FC<{ sentiment: string }> = ({ sentiment }) => {
  const styles: Record<string, string> = {
    Positive: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    Negative: 'bg-rose-50 text-rose-700 border-rose-200',
    Mixed: 'bg-amber-50 text-amber-700 border-amber-200',
    Neutral: 'bg-slate-100 text-slate-700 border-slate-200',
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${styles[sentiment] || styles.Neutral}`}>
      {sentiment}
    </span>
  );
};

export const ConfidenceBadge: React.FC<{ level: string; score?: number }> = ({ level, score }) => {
  const styles: Record<string, string> = {
    High: 'bg-blue-50 text-blue-700 border-blue-200',
    Medium: 'bg-purple-50 text-purple-700 border-purple-200',
    Low: 'bg-amber-50 text-amber-700 border-amber-200',
  };
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border ${styles[level] || styles.Medium}`}>
      {level} Confidence{score !== undefined ? ` (${Math.round(score * 100)}%)` : ''}
    </span>
  );
};

export const SourceStatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const styles: Record<string, string> = {
    synced: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    restricted: 'bg-amber-50 text-amber-800 border-amber-300',
    pending: 'bg-slate-100 text-slate-600 border-slate-200',
    error: 'bg-rose-50 text-rose-700 border-rose-200',
    partial: 'bg-blue-50 text-blue-700 border-blue-200',
  };
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border uppercase tracking-wide ${styles[status] || styles.pending}`}>
      {status}
    </span>
  );
};

export const SourceLink: React.FC<{ url: string; label?: string }> = ({ url, label }) => (
  <a
    href={url}
    target="_blank"
    rel="noreferrer"
    className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-800 hover:underline"
  >
    <span>{label || 'View Original Source'}</span>
    <ExternalLink className="w-3 h-3" />
  </a>
);

export const KpiCard: React.FC<{
  title: string;
  value: string | number;
  subtitle?: string;
  accent?: 'navy' | 'blue' | 'purple' | 'emerald' | 'rose' | 'amber';
}> = ({ title, value, subtitle, accent = 'navy' }) => {
  const borderAccent: Record<string, string> = {
    navy: 'border-t-navy-700',
    blue: 'border-t-blue-600',
    purple: 'border-t-purple-600',
    emerald: 'border-t-emerald-600',
    rose: 'border-t-rose-600',
    amber: 'border-t-amber-500',
  };
  return (
    <div className={`bg-white rounded-xl border border-slate-200 border-t-4 ${borderAccent[accent]} p-4 shadow-sm`}>
      <div className="text-xs font-medium text-slate-500 uppercase tracking-wider">{title}</div>
      <div className="mt-1.5 text-2xl font-bold text-slate-900">{value}</div>
      {subtitle && <div className="mt-1 text-xs text-slate-500">{subtitle}</div>}
    </div>
  );
};

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="bg-white border border-dashed border-slate-300 rounded-xl p-10 text-center max-w-xl mx-auto my-8">
    <div className="mx-auto w-11 h-11 rounded-full bg-slate-100 flex items-center justify-center text-slate-500 mb-3">
      <Database className="w-5 h-5" />
    </div>
    <h3 className="text-base font-semibold text-slate-900">{title}</h3>
    <p className="mt-1.5 text-sm text-slate-500">{description}</p>
    {action && <div className="mt-4 flex justify-center gap-2">{action}</div>}
  </div>
);

export const ErrorBanner: React.FC<{ message: string }> = ({ message }) => (
  <div className="bg-rose-50 border border-rose-200 text-rose-800 rounded-lg px-4 py-3 text-sm flex items-start gap-2.5">
    <AlertCircle className="w-4 h-4 mt-0.5 flex-shrink-0" />
    <span>{message}</span>
  </div>
);
