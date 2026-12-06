import React, { useState } from 'react';
import { Send, Bot, Loader2, ShieldCheck } from 'lucide-react';
import { DataMode } from '../types';
import { api } from '../api';
import { ConfidenceBadge, SentimentBadge, SourceLink } from './SharedUI';

const SUGGESTED_QUESTIONS = [
  'Why do customers not return after their first booking?',
  'What do customers expect after a completed service?',
  'Which service categories have the most repeat-booking complaints?',
  'What alternatives do customers use instead of Urban Company?',
  'What are the strongest retention opportunities?',
  'What are the top five unmet customer needs?',
  'What evidence supports the recommendation?',
  'Which insights have low confidence?',
  'What should we investigate next?',
];

export const AssistantTab: React.FC<{ mode: DataMode }> = ({ mode }) => {
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(false);
  const [history, setHistory] = useState<{ q: string; res: any }[]>([]);
  const [error, setError] = useState<string | null>(null);

  const ask = async (qText: string) => {
    const trimmed = qText.trim();
    if (!trimmed) return;
    setLoading(true);
    setError(null);
    setQuestion('');
    try {
      const res = await api.askAssistant(trimmed, mode);
      setHistory((prev) => [...prev, { q: trimmed, res }]);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      {/* Suggested PM Questions Sidebar */}
      <div className="lg:col-span-4 bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3 h-fit">
        <div className="flex items-center gap-2">
          <Bot className="w-4 h-4 text-purple-600" />
          <h3 className="text-sm font-semibold text-slate-900">PM Discovery Prompts</h3>
        </div>
        <p className="text-xs text-slate-500">
          Every answer retrieves directly from the <strong>{mode.toUpperCase()}</strong> database and attaches clickable source citations—never fabricated quotes.
        </p>
        <div className="space-y-1.5">
          {SUGGESTED_QUESTIONS.map((q) => (
            <button
              key={q}
              disabled={loading}
              onClick={() => ask(q)}
              className="w-full text-left text-xs px-3 py-2 rounded-lg border border-slate-200 hover:border-blue-400 hover:bg-blue-50/50 text-slate-700 transition"
            >
              {q}
            </button>
          ))}
        </div>
      </div>

      {/* Chat & Cited Synthesis Pane */}
      <div className="lg:col-span-8 bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-col min-h-[560px]">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3 mb-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900">AI Research Assistant</h3>
            <p className="text-xs text-slate-500">Evidence-grounded RAG over Urban Company customer feedback, themes &amp; opportunities</p>
          </div>
          <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
            <ShieldCheck className="w-3.5 h-3.5" /> Zero-Fabrication Citations
          </span>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto pr-1 mb-4">
          {history.length === 0 && (
            <div className="text-center py-16 text-xs text-slate-500">
              Select a discovery question on the left or type your own product research question below.
            </div>
          )}

          {history.map((turn, idx) => (
            <div key={idx} className="space-y-3">
              <div className="flex justify-end">
                <div className="bg-navy-700 text-white text-xs px-4 py-2.5 rounded-2xl rounded-tr-sm max-w-xl shadow-sm">
                  {turn.q}
                </div>
              </div>
              <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <ConfidenceBadge level={turn.res.confidence} />
                  <span className="text-[11px] font-mono text-slate-400">Engine: {turn.res.model_used}</span>
                </div>
                <div className="text-xs text-slate-800 whitespace-pre-wrap leading-relaxed">{turn.res.answer}</div>

                {turn.res.caveats && turn.res.caveats.length > 0 && (
                  <div className="text-[11px] bg-amber-50 border border-amber-200 text-amber-900 rounded-lg p-2.5">
                    <strong>Research Caveats:</strong> {turn.res.caveats.join(' · ')}
                  </div>
                )}

                {turn.res.citations && turn.res.citations.length > 0 && (
                  <div>
                    <div className="text-[11px] font-semibold text-slate-600 uppercase mb-1.5">
                      Traceable Evidence Citations ({turn.res.citations.length})
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                      {turn.res.citations.slice(0, 6).map((c: any) => (
                        <div key={c.feedback_id} className="bg-white border border-slate-200 rounded-lg p-2.5 text-[11px] space-y-1">
                          <div className="flex items-center justify-between gap-1">
                            <span className="font-semibold text-slate-800">#{c.feedback_id} · {c.platform}</span>
                            <SentimentBadge sentiment={c.sentiment} />
                          </div>
                          <p className="text-slate-600 line-clamp-2">&ldquo;{c.quote}&rdquo;</p>
                          <div className="flex items-center justify-between">
                            <span className="text-slate-400">{c.service_category}</span>
                            <SourceLink url={c.source_url} label="Source" />
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>
          ))}

          {loading && (
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <Loader2 className="w-4 h-4 animate-spin text-blue-600" />
              Retrieving evidence records and synthesizing answer...
            </div>
          )}
          {error && <div className="text-xs text-rose-700 bg-rose-50 p-2.5 rounded-lg">{error}</div>}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            ask(question);
          }}
          className="flex gap-2 border-t border-slate-100 pt-3"
        >
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a customer discovery question (e.g., What makes AC customers switch to local technicians?)..."
            className="flex-1 text-xs border border-slate-300 rounded-lg px-3.5 py-2.5 focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          <button
            type="submit"
            disabled={loading || !question.trim()}
            className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-lg bg-navy-700 text-white text-xs font-medium hover:bg-navy-800 disabled:opacity-50"
          >
            <Send className="w-3.5 h-3.5" /> Ask
          </button>
        </form>
      </div>
    </div>
  );
};
