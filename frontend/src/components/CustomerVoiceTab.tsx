import React, { useState } from 'react';
import { Search, Check, Edit3, X, Star } from 'lucide-react';
import { FeedbackItem } from '../types';
import { api } from '../api';
import { SentimentBadge, SourceLink, EmptyState } from './SharedUI';

const JOURNEY_OPTIONS = [
  'Need Recognition', 'Discovery', 'Consideration', 'Booking',
  'Service Delivery', 'Post-Service', 'Repeat Purchase', 'Churn', 'Advocacy',
];

export const CustomerVoiceTab: React.FC<{
  items: FeedbackItem[];
  filters: { search: string; platform: string; sentiment: string; category: string; journey_stage: string; include_duplicates: boolean };
  onFilterChange: (next: any) => void;
  onRefresh: () => Promise<void>;
}> = ({ items, filters, onFilterChange, onRefresh }) => {
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editSentiment, setEditSentiment] = useState('Mixed');
  const [editCategory, setEditCategory] = useState('');
  const [editRepurchase, setEditRepurchase] = useState('');
  const [editNotes, setEditNotes] = useState('');
  const [saving, setSaving] = useState(false);

  const platforms = Array.from(new Set(items.map((i) => i.platform)));
  const categories = Array.from(new Set(items.map((i) => i.analysis?.service_category).filter(Boolean) as string[]));

  const handleReview = async (feedbackId: number, action: 'approve' | 'reject' | 'edit') => {
    setSaving(true);
    try {
      await api.reviewFeedback(feedbackId, {
        action,
        notes: editNotes,
        updates:
          action === 'edit'
            ? {
                sentiment: editSentiment,
                service_category: editCategory,
                repurchase_intention: editRepurchase,
              }
            : {},
      });
      setEditingId(null);
      setEditNotes('');
      await onRefresh();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Search & Multi-Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
        <div className="grid grid-cols-1 md:grid-cols-6 gap-3">
          <div className="md:col-span-2 relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              placeholder="Search verbatim feedback, issues, keywords..."
              value={filters.search}
              onChange={(e) => onFilterChange({ ...filters, search: e.target.value })}
              className="w-full pl-9 pr-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <select
            value={filters.platform}
            onChange={(e) => onFilterChange({ ...filters, platform: e.target.value })}
            className="text-xs border border-slate-300 rounded-lg px-2.5 py-2"
          >
            <option value="">All Platforms</option>
            {platforms.map((p) => (
              <option key={p} value={p}>{p}</option>
            ))}
          </select>
          <select
            value={filters.sentiment}
            onChange={(e) => onFilterChange({ ...filters, sentiment: e.target.value })}
            className="text-xs border border-slate-300 rounded-lg px-2.5 py-2"
          >
            <option value="">All Sentiments</option>
            <option value="Positive">Positive</option>
            <option value="Negative">Negative</option>
            <option value="Mixed">Mixed</option>
            <option value="Neutral">Neutral</option>
          </select>
          <select
            value={filters.category}
            onChange={(e) => onFilterChange({ ...filters, category: e.target.value })}
            className="text-xs border border-slate-300 rounded-lg px-2.5 py-2"
          >
            <option value="">All Categories</option>
            {categories.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
          <select
            value={filters.journey_stage}
            onChange={(e) => onFilterChange({ ...filters, journey_stage: e.target.value })}
            className="text-xs border border-slate-300 rounded-lg px-2.5 py-2"
          >
            <option value="">All Journey Stages</option>
            {JOURNEY_OPTIONS.map((j) => (
              <option key={j} value={j}>{j}</option>
            ))}
          </select>
        </div>
        <div className="flex items-center justify-between text-xs text-slate-500">
          <span>Showing <strong>{items.length}</strong> traceable customer records</span>
          <label className="inline-flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={filters.include_duplicates}
              onChange={(e) => onFilterChange({ ...filters, include_duplicates: e.target.checked })}
              className="rounded border-slate-300"
            />
            Include flagged duplicates / cross-posts
          </label>
        </div>
      </div>

      {items.length === 0 ? (
        <EmptyState
          title="No Matching Feedback Records"
          description="Try clearing search/filter criteria, importing records, or switching data mode."
        />
      ) : (
        <div className="space-y-3">
          {items.map((item) => {
            const a = item.analysis;
            const isEditing = editingId === item.id;
            return (
              <div key={item.id} className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm hover:border-slate-300 transition">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-mono text-slate-400">#{item.id}</span>
                    <span className="px-2 py-0.5 rounded bg-navy-50 text-navy-700 text-xs font-semibold">{item.platform}</span>
                    {a && <SentimentBadge sentiment={a.sentiment} />}
                    {a && (
                      <span className="px-2 py-0.5 rounded bg-blue-50 text-blue-700 text-xs font-medium">
                        {a.service_category}
                      </span>
                    )}
                    {item.rating !== null && (
                      <span className="inline-flex items-center gap-0.5 text-xs font-semibold text-amber-600">
                        <Star className="w-3.5 h-3.5 fill-amber-400 text-amber-400" />
                        {item.rating}
                      </span>
                    )}
                    {item.is_duplicate && (
                      <span className="px-2 py-0.5 rounded bg-rose-50 text-rose-700 text-[11px] font-medium">
                        Duplicate of #{item.duplicate_of_id}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-3 text-xs text-slate-500">
                    <span>City: <strong>{item.city}</strong></span>
                    <span>{item.author}</span>
                    <SourceLink url={item.source_url} label="Original Source" />
                  </div>
                </div>

                {item.title && <h4 className="mt-2.5 text-sm font-semibold text-slate-900">{item.title}</h4>}
                <p className="mt-1.5 text-sm text-slate-700 leading-relaxed bg-slate-50/80 border border-slate-100 rounded-lg p-3">
                  &ldquo;{item.original_text}&rdquo;
                </p>

                {a && (
                  <div className="mt-3 grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
                    <div className="space-y-1">
                      <div><span className="text-slate-500">Intent:</span> <span className="font-medium text-slate-800">{a.customer_intent}</span></div>
                      <div><span className="text-slate-500">Expectation:</span> <span className="text-slate-800">{a.customer_expectation}</span></div>
                      <div><span className="text-slate-500">Pain Point:</span> <span className="text-slate-800">{a.pain_point}</span></div>
                    </div>
                    <div className="space-y-1">
                      <div><span className="text-slate-500">Repurchase Intent:</span> <span className="font-semibold text-navy-700">{a.repurchase_intention}</span></div>
                      <div><span className="text-slate-500">Alternative Mentioned:</span> <span className="text-slate-800">{a.competitor_or_alternative}</span></div>
                      <div>
                        <span className="text-slate-500">Root Cause ({a.root_cause_supported ? 'Evidence-backed' : 'Unverified'}):</span>{' '}
                        <span className="text-slate-800">{a.root_cause}</span>
                      </div>
                    </div>
                    <div className="space-y-1.5">
                      <div className="flex flex-wrap gap-1">
                        {a.journey_stages.map((st) => (
                          <span key={st} className="px-2 py-0.5 rounded bg-purple-50 text-purple-700 border border-purple-200 text-[11px] font-medium">
                            {st}
                          </span>
                        ))}
                      </div>
                      <div className="text-[11px] text-slate-500">
                        Emotion: <strong>{a.emotional_state}</strong> · Type: <strong>{a.experience_type}</strong> · Model: <code>{a.ai_model_used}</code>
                      </div>
                    </div>
                  </div>
                )}

                {/* Human Review & Correction Controls */}
                {a && (
                  <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="text-slate-500">
                      Human QA Status:{' '}
                      <span className={`font-semibold uppercase ${
                        a.human_review_status === 'approved' ? 'text-emerald-700' :
                        a.human_review_status === 'edited' ? 'text-blue-700' :
                        a.human_review_status === 'rejected' ? 'text-rose-700' : 'text-slate-600'
                      }`}>
                        {a.human_review_status}
                      </span>
                      {a.human_reviewer_notes && <span className="ml-2 italic">({a.human_reviewer_notes})</span>}
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        disabled={saving}
                        onClick={() => handleReview(item.id, 'approve')}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-emerald-300 text-emerald-700 hover:bg-emerald-50"
                      >
                        <Check className="w-3 h-3" /> Approve AI Tags
                      </button>
                      <button
                        onClick={() => {
                          setEditingId(isEditing ? null : item.id);
                          setEditSentiment(a.sentiment);
                          setEditCategory(a.service_category);
                          setEditRepurchase(a.repurchase_intention);
                        }}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-blue-300 text-blue-700 hover:bg-blue-50"
                      >
                        <Edit3 className="w-3 h-3" /> Reclassify
                      </button>
                      <button
                        disabled={saving}
                        onClick={() => handleReview(item.id, 'reject')}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-rose-300 text-rose-700 hover:bg-rose-50"
                      >
                        <X className="w-3 h-3" /> Flag Misclassified
                      </button>
                    </div>
                  </div>
                )}

                {isEditing && a && (
                  <div className="mt-3 p-3 bg-blue-50/60 border border-blue-200 rounded-lg grid grid-cols-1 md:grid-cols-4 gap-2 text-xs">
                    <select value={editSentiment} onChange={(e) => setEditSentiment(e.target.value)} className="border border-slate-300 rounded px-2 py-1.5 bg-white">
                      <option>Positive</option>
                      <option>Negative</option>
                      <option>Mixed</option>
                      <option>Neutral</option>
                    </select>
                    <input
                      type="text"
                      value={editCategory}
                      onChange={(e) => setEditCategory(e.target.value)}
                      placeholder="Service Category"
                      className="border border-slate-300 rounded px-2 py-1.5 bg-white"
                    />
                    <input
                      type="text"
                      value={editRepurchase}
                      onChange={(e) => setEditRepurchase(e.target.value)}
                      placeholder="Repurchase Intention"
                      className="border border-slate-300 rounded px-2 py-1.5 bg-white"
                    />
                    <div className="flex gap-2">
                      <input
                        type="text"
                        value={editNotes}
                        onChange={(e) => setEditNotes(e.target.value)}
                        placeholder="Reviewer note"
                        className="flex-1 border border-slate-300 rounded px-2 py-1.5 bg-white"
                      />
                      <button
                        onClick={() => handleReview(item.id, 'edit')}
                        disabled={saving}
                        className="px-3 py-1.5 rounded bg-blue-600 text-white font-medium hover:bg-blue-700"
                      >
                        Save
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
