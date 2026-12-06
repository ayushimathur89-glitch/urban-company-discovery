import React, { useState, useEffect, useRef } from 'react';
import {
  RefreshCw,
  Upload,
  PlusCircle,
  ExternalLink,
  AlertTriangle,
  Loader2,
  Radio,
  Search,
  Globe,
  Smartphone,
  Youtube,
  MessageSquareWarning,
  Users,
  Star,
  FileText,
  FolderOpen,
  Download,
  Link2,
  FileSpreadsheet,
  X,
} from 'lucide-react';
import { DataSourceItem, FeedbackItem } from '../types';
import { api } from '../api';
import { SourceStatusBadge, SentimentBadge, SourceLink, ErrorBanner } from './SharedUI';

const GROUP_ICONS: Record<string, any> = {
  'App Reviews': Smartphone,
  'Video Sources': Youtube,
  'Consumer Complaint Platforms': MessageSquareWarning,
  'Community Discussions': Users,
  'Reviews and Ratings': Star,
  'Company Context': FileText,
  'Custom Live URLs': Link2,
  'Manual & Primary Research': FolderOpen,
};

const CONTEXT_PRESETS = [
  { label: 'All Scraped Reviews', value: '' },
  { label: 'Repeat Booking & Continuity', value: 'repeat rebook again regular same' },
  { label: 'Post-Service & Warranty', value: 'warranty follow reminder history support revisit' },
  { label: 'Pricing & Hidden Charges', value: 'price expensive charge extra spare bill' },
  { label: 'Local Alternatives', value: 'local neighbour whatsapp google salon' },
  { label: 'AC & Appliance Repair', value: 'ac fridge washing geyser appliance' },
  { label: 'Salon & Grooming', value: 'salon haircut waxing facial massage' },
  { label: 'Cancellations & Support', value: 'cancel late bot refund complaint' },
];

export const SourcesTab: React.FC<{
  sources: DataSourceItem[];
  logs: any[];
  realRecordsCount: number;
  onRefresh: () => Promise<void>;
}> = ({ sources, logs, realRecordsCount, onRefresh }) => {
  const [selectedGroup, setSelectedGroup] = useState<string>('All');
  const [selectedSourceId, setSelectedSourceId] = useState<number | null>(null);
  const [contextQuery, setContextQuery] = useState<string>('');
  const [customContext, setCustomContext] = useState<string>('');
  const [contextReviews, setContextReviews] = useState<FeedbackItem[]>([]);
  const [loadingReviews, setLoadingReviews] = useState(false);

  // Real-time SSE streaming state
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamEvents, setStreamEvents] = useState<any[]>([]);
  const [currentlyVisiting, setCurrentlyVisiting] = useState<string | null>(null);
  const [streamProgress, setStreamProgress] = useState<{ index: number; total: number } | null>(null);
  const autoTriggeredRef = useRef(false);

  // Manual URL real-time scraper modal & form state
  const [showUrlModal, setShowUrlModal] = useState(false);
  const [manualUrlInput, setManualUrlInput] = useState('');
  const [manualUrlPlatform, setManualUrlPlatform] = useState('');
  const [scrapingCustomUrl, setScrapingCustomUrl] = useState(false);

  const [syncingId, setSyncingId] = useState<number | null>(null);
  const [uploadSlug, setUploadSlug] = useState('manual-uploads');
  const [platformOverride, setPlatformOverride] = useState('');
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Manual single feedback form
  const [manualPlatform, setManualPlatform] = useState('Facebook');
  const [manualAuthor, setManualAuthor] = useState('');
  const [manualRating, setManualRating] = useState('');
  const [manualText, setManualText] = useState('');
  const [manualUrl, setManualUrl] = useState('');

  const groups = Array.from(new Set(sources.map((s) => s.source_group)));

  const loadContextualReviews = async (
    grp = selectedGroup,
    srcId = selectedSourceId,
    ctx = customContext || contextQuery
  ) => {
    setLoadingReviews(true);
    try {
      const params: Record<string, string | boolean> = { mode: 'real', limit: '60' };
      if (srcId !== null) params.source_id = String(srcId);
      else if (grp !== 'All') params.source_group = grp;
      if (ctx.trim()) params.context = ctx.trim();
      const res = await api.feedback(params);
      setContextReviews(res.items || []);
    } catch {
      // ignore transient
    } finally {
      setLoadingReviews(false);
    }
  };

  useEffect(() => {
    loadContextualReviews(selectedGroup, selectedSourceId, customContext || contextQuery);
  }, [selectedGroup, selectedSourceId, contextQuery, customContext]);

  const pollTimerRef = useRef<number | null>(null);

  const stopPolling = () => {
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  };

  useEffect(() => {
    return () => stopPolling();
  }, []);

  const pollSyncStatus = () => {
    stopPolling();
    let lastEventCount = 0;
    pollTimerRef.current = window.setInterval(async () => {
      try {
        const st = await api.syncStatus();
        setCurrentlyVisiting(st.currently_visiting || null);
        if (st.total > 0) {
          setStreamProgress({ index: st.index || 0, total: st.total });
        }
        if (Array.isArray(st.events)) {
          setStreamEvents(st.events);
          if (st.events.length > lastEventCount) {
            lastEventCount = st.events.length;
            loadContextualReviews();
          }
        }
        if (st.status === 'complete') {
          stopPolling();
          setIsStreaming(false);
          setCurrentlyVisiting(null);
          setMessage(
            `Real-time scrape complete: visited ${st.total} source links, ingested ${st.total_new_unique} new unique records, AI analyzed ${st.ai_processed} records.`
          );
          await onRefresh();
          await loadContextualReviews();
        } else if (st.status === 'error') {
          stopPolling();
          setIsStreaming(false);
          setCurrentlyVisiting(null);
          setError(st.error || 'Background sync encountered an error.');
        }
      } catch {
        // Keep polling across transient network blips
      }
    }, 2000);
  };

  const startRealtimeScrape = async (opts?: { group?: string; sourceId?: number }) => {
    if (isStreaming) return;
    setIsStreaming(true);
    setError(null);
    setMessage(null);
    setStreamEvents([]);
    setStreamProgress(null);

    try {
      const st = await api.startSync(opts?.group, opts?.sourceId);
      setCurrentlyVisiting(st.currently_visiting || 'Starting live scrape...');
      if (st.total > 0) setStreamProgress({ index: st.index || 0, total: st.total });
      pollSyncStatus();
    } catch (e: any) {
      setIsStreaming(false);
      setError(e.message || 'Failed to start background scraping.');
    }
  };

  // Reconnect to any in-progress sync or auto-start on initial empty DB
  useEffect(() => {
    if (sources.length === 0) return;
    api.syncStatus().then((st) => {
      if (st.status === 'running' || st.status === 'analyzing') {
        autoTriggeredRef.current = true;
        setIsStreaming(true);
        setCurrentlyVisiting(st.currently_visiting || 'Resuming live scrape...');
        if (st.total > 0) setStreamProgress({ index: st.index || 0, total: st.total });
        if (Array.isArray(st.events)) setStreamEvents(st.events);
        pollSyncStatus();
      } else if (!autoTriggeredRef.current && realRecordsCount === 0) {
        const hasAttempted = sources.some((s) => s.last_attempted_at !== null);
        if (!hasAttempted) {
          autoTriggeredRef.current = true;
          startRealtimeScrape();
        }
      }
    }).catch(() => {});
  }, [sources, realRecordsCount]);

  const handleScrapeManualUrl = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!manualUrlInput.trim()) return;
    setScrapingCustomUrl(true);
    setError(null);
    setMessage(null);
    try {
      const res = await api.scrapeCustomUrl(manualUrlInput.trim(), manualUrlPlatform.trim() || undefined);
      setShowUrlModal(false);
      setManualUrlInput('');
      setManualUrlPlatform('');
      const sr = res.sync_result;
      if (sr.status === 'synced') {
        setMessage(
          `Real-time scrape of ${res.source.url} succeeded: fetched ${sr.fetched}, ${sr.new} new unique reviews ingested and AI-analyzed.`
        );
      } else {
        setError(
          `URL ${res.source.url} returned status "${sr.status}": ${sr.error || res.source.status_message}`
        );
      }
      setSelectedGroup(res.source.source_group);
      setSelectedSourceId(res.source.id);
      await onRefresh();
      await loadContextualReviews(res.source.source_group, res.source.id, customContext || contextQuery);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setScrapingCustomUrl(false);
    }
  };

  const handleSyncSingle = async (id: number) => {
    setSelectedSourceId(id);
    await startRealtimeScrape({ sourceId: id });
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setError(null);
    setMessage(null);
    try {
      const res = await api.importFile(file, uploadSlug, platformOverride || undefined);
      setMessage(
        `Imported ${res.import_result.rows_parsed} rows (${res.import_result.new_unique} new unique, ${res.import_result.duplicates} duplicates). AI analyzed ${res.ai_analysis.processed} records.`
      );
      await onRefresh();
      await loadContextualReviews();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  const handleManualSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!manualText.trim()) return;
    setError(null);
    setMessage(null);
    try {
      const slugMatch = sources.find((s) => s.platform.toLowerCase() === manualPlatform.toLowerCase())?.slug || 'manual-uploads';
      const res = await api.importManualRecord({
        source_slug: slugMatch,
        platform: manualPlatform,
        author: manualAuthor || 'Manual Customer Entry',
        rating: manualRating ? Number(manualRating) : null,
        source_url: manualUrl || undefined,
        text: manualText,
      });
      setMessage(`Saved manual record (${res.new_unique} unique new). AI analyzed.`);
      setManualText('');
      setManualAuthor('');
      await onRefresh();
      await loadContextualReviews();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const filteredSources = sources.filter((s) => selectedGroup === 'All' || s.source_group === selectedGroup);

  return (
    <div className="space-y-6">
      {/* Hero Banner: Real-Time Scraping Controls + Manual URL Button */}
      <div className="bg-gradient-to-r from-navy-900 via-navy-800 to-blue-900 text-white rounded-xl p-5 shadow-md flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-blue-300">
            <Radio className={`w-4 h-4 ${isStreaming ? 'animate-pulse text-emerald-400' : ''}`} />
            Real-Time Multi-Source Scraping &amp; CSV Ingestion
          </div>
          <h2 className="text-lg font-bold mt-1">
            Scrape Public Categories, Enter a Manual URL Live, or Import a Reviews CSV
          </h2>
          <p className="text-xs text-slate-300 mt-1">
            100% live real-time data only — visits backend URLs live, extracts reviews &amp; transcripts, and lets you inspect reviews by source &amp; business context.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            onClick={() => setShowUrlModal(true)}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-white text-navy-900 text-xs font-bold hover:bg-blue-50 shadow"
          >
            <Link2 className="w-4 h-4 text-blue-600" />
            Scrape Manual URL Live
          </button>
          <button
            onClick={() => startRealtimeScrape()}
            disabled={isStreaming}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-emerald-500 text-slate-950 text-xs font-bold hover:bg-emerald-400 disabled:opacity-70 shadow"
          >
            {isStreaming ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
            {isStreaming ? 'Scraping Public URLs Live...' : 'Scrape All Public Links Live'}
          </button>
        </div>
      </div>

      {/* Live Scraping Stream Console */}
      {(isStreaming || streamEvents.length > 0) && (
        <div className="bg-slate-900 text-slate-100 rounded-xl p-4 border border-slate-700 space-y-2.5 text-xs">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 font-semibold text-emerald-400">
              <Globe className={`w-4 h-4 ${isStreaming ? 'animate-spin' : ''}`} />
              {currentlyVisiting ? `Live Fetching: ${currentlyVisiting}` : 'Real-Time Scraping Stream Summary'}
            </div>
            {streamProgress && (
              <span className="font-mono text-slate-300">
                {streamProgress.index} / {streamProgress.total} sources
              </span>
            )}
          </div>
          {streamProgress && (
            <div className="w-full bg-slate-800 h-1.5 rounded-full overflow-hidden">
              <div
                className="bg-emerald-400 h-full transition-all duration-300"
                style={{ width: `${Math.round((streamProgress.index / Math.max(1, streamProgress.total)) * 100)}%` }}
              />
            </div>
          )}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-1.5 max-h-36 overflow-y-auto pt-1">
            {streamEvents.map((ev, idx) => (
              <div key={idx} className="bg-slate-800/80 px-2.5 py-1.5 rounded flex items-center justify-between gap-2">
                <span className="truncate text-slate-200">{ev.name}</span>
                <span
                  className={`font-semibold whitespace-nowrap ${
                    ev.status === 'synced' ? 'text-emerald-400' : 'text-amber-300'
                  }`}
                >
                  {ev.status === 'synced' ? `+${ev.new} new (${ev.fetched} fetched)` : 'restricted'}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {message && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-lg px-4 py-3 text-sm">{message}</div>
      )}
      {error && <ErrorBanner message={error} />}

      {/* Homepage Prominent CSV Import + Schema Instructions + Sample CSV Download */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-6 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <FileSpreadsheet className="w-5 h-5 text-blue-600" />
              <h3 className="text-sm font-bold text-slate-900">Import Customer Reviews CSV / Excel / JSON</h3>
            </div>
            <a
              href="/api/import/sample-csv"
              download="sample_urban_company_reviews.csv"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-50 border border-blue-200 text-blue-700 text-xs font-semibold hover:bg-blue-100"
            >
              <Download className="w-3.5 h-3.5" /> Download Sample CSV
            </a>
          </div>
          <p className="text-xs text-slate-600 leading-relaxed">
            Upload your own customer reviews file (`.csv`, `.xlsx`, `.json`) to ingest, deduplicate, and run AI classification &amp; 90-day retention discovery immediately.
          </p>
          <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 text-[11px] space-y-1.5">
            <div className="font-semibold text-slate-800">Required &amp; Supported CSV Columns:</div>
            <ul className="space-y-1 text-slate-600">
              <li>
                <span className="font-mono font-semibold text-rose-700">text</span> (Required — or <code>review</code> / <code>comment</code> / <code>original_text</code>): Verbatim customer review text.
              </li>
              <li>
                <span className="font-mono font-semibold text-slate-800">platform</span>, <span className="font-mono font-semibold text-slate-800">rating</span> (1–5), <span className="font-mono font-semibold text-slate-800">author</span>, <span className="font-mono font-semibold text-slate-800">title</span>: Optional metadata.
              </li>
              <li>
                <span className="font-mono font-semibold text-slate-800">source_url</span>, <span className="font-mono font-semibold text-slate-800">published_at</span> (YYYY-MM-DD), <span className="font-mono font-semibold text-slate-800">city</span>, <span className="font-mono font-semibold text-slate-800">service_category</span>: Optional traceability &amp; segmentation fields.
              </li>
            </ul>
          </div>
        </div>

        <div className="lg:col-span-6 flex flex-col justify-between space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Attribute Upload to Source</label>
              <select
                value={uploadSlug}
                onChange={(e) => setUploadSlug(e.target.value)}
                className="w-full text-xs border border-slate-300 rounded-lg px-2.5 py-2 bg-white"
              >
                {sources.map((s) => (
                  <option key={s.slug} value={s.slug}>
                    {s.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Platform Label Override (Optional)</label>
              <input
                type="text"
                placeholder="e.g. Facebook, Survey, PlayStore"
                value={platformOverride}
                onChange={(e) => setPlatformOverride(e.target.value)}
                className="w-full text-xs border border-slate-300 rounded-lg px-2.5 py-2"
              />
            </div>
          </div>

          <label className="flex-1 flex flex-col items-center justify-center gap-1.5 border-2 border-dashed border-blue-300 bg-blue-50/30 rounded-xl p-5 cursor-pointer hover:border-blue-500 hover:bg-blue-50/70 transition">
            <Upload className="w-5 h-5 text-blue-600" />
            <span className="text-xs font-semibold text-slate-800">
              {uploading ? 'Importing CSV & Running AI Discovery Pipeline...' : 'Click to Upload .csv, .xlsx, or .json Reviews File'}
            </span>
            <span className="text-[11px] text-slate-500">Automatically deduplicates &amp; analyzes every row</span>
            <input type="file" accept=".csv,.xlsx,.xls,.json" onChange={handleFileUpload} className="hidden" />
          </label>
        </div>
      </div>

      {/* Step 1: Source Category Cards */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-bold text-slate-900">1. Source Categories (Click a category to filter links &amp; scraped reviews)</h3>
          {selectedGroup !== 'All' && (
            <button
              onClick={() => {
                setSelectedGroup('All');
                setSelectedSourceId(null);
              }}
              className="text-xs font-medium text-blue-600 hover:underline"
            >
              Show All Categories
            </button>
          )}
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {groups.map((grp) => {
            const grpSources = sources.filter((s) => s.source_group === grp);
            const totalUnique = grpSources.reduce((acc, s) => acc + (s.unique_record_count || 0), 0);
            const syncedCount = grpSources.filter((s) => s.status === 'synced').length;
            const restrictedCount = grpSources.filter((s) => s.status === 'restricted').length;
            const Icon = GROUP_ICONS[grp] || Globe;
            const active = selectedGroup === grp;

            return (
              <div
                key={grp}
                onClick={() => {
                  setSelectedGroup(grp);
                  setSelectedSourceId(null);
                }}
                className={`cursor-pointer rounded-xl border p-4 transition flex flex-col justify-between ${
                  active
                    ? 'bg-navy-50 border-navy-600 shadow-sm ring-1 ring-navy-600'
                    : 'bg-white border-slate-200 hover:border-blue-400'
                }`}
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <div className={`p-2 rounded-lg ${active ? 'bg-navy-700 text-white' : 'bg-slate-100 text-navy-700'}`}>
                        <Icon className="w-4 h-4" />
                      </div>
                      <div className="text-xs font-bold text-slate-900">{grp}</div>
                    </div>
                    <span className="text-xs font-bold px-2 py-0.5 rounded-full bg-blue-50 text-blue-700">
                      {totalUnique} reviews
                    </span>
                  </div>
                  <div className="mt-2.5 text-[11px] text-slate-500 flex items-center gap-2">
                    <span>{grpSources.length} URLs</span>
                    <span>·</span>
                    <span className="text-emerald-700 font-medium">{syncedCount} synced</span>
                    {restrictedCount > 0 && (
                      <>
                        <span>·</span>
                        <span className="text-amber-700 font-medium">{restrictedCount} restricted</span>
                      </>
                    )}
                  </div>
                </div>
                {grp !== 'Manual & Primary Research' && (
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setSelectedGroup(grp);
                      setSelectedSourceId(null);
                      startRealtimeScrape({ group: grp });
                    }}
                    disabled={isStreaming}
                    className="mt-3 w-full py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-[11px] font-semibold text-slate-700"
                  >
                    Scrape {grp} Live
                  </button>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Step 2: Backend Links & Live Reviews Side-by-Side */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Configured Source Links for Selected Category */}
        <div className="lg:col-span-5 bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden flex flex-col">
          <div className="p-4 border-b border-slate-200 bg-slate-50 flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-slate-900">
                2. Source Links ({selectedGroup === 'All' ? 'All Categories' : selectedGroup})
              </h3>
              <p className="text-[11px] text-slate-500 mt-0.5">
                Click any source row to inspect reviews scraped from that URL.
              </p>
            </div>
            <button
              onClick={() => setShowUrlModal(true)}
              className="px-2.5 py-1.5 rounded-lg bg-blue-600 text-white text-[11px] font-semibold hover:bg-blue-700 whitespace-nowrap"
            >
              + Manual URL
            </button>
          </div>
          <div className="divide-y divide-slate-100 max-h-[540px] overflow-y-auto">
            {filteredSources.map((s) => {
              const isSelected = selectedSourceId === s.id;
              return (
                <div
                  key={s.id}
                  onClick={() => setSelectedSourceId(isSelected ? null : s.id)}
                  className={`p-3.5 cursor-pointer transition ${
                    isSelected ? 'bg-blue-50/80 border-l-4 border-l-blue-600' : 'hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="text-xs font-bold text-slate-900">{s.name}</div>
                      {s.url.startsWith('http') && (
                        <a
                          href={s.url}
                          target="_blank"
                          rel="noreferrer"
                          onClick={(e) => e.stopPropagation()}
                          className="text-[11px] text-blue-600 hover:underline inline-flex items-center gap-1 mt-0.5 break-all"
                        >
                          <span className="truncate max-w-[260px]">{s.url}</span>
                          <ExternalLink className="w-2.5 h-2.5 flex-shrink-0" />
                        </a>
                      )}
                    </div>
                    <SourceStatusBadge status={s.status} />
                  </div>
                  <div className="mt-2 flex items-center justify-between gap-2 text-[11px]">
                    <span className="text-slate-600 font-medium">
                      {s.unique_record_count} unique ({s.record_count} total)
                    </span>
                    {s.ingestion_method !== 'manual' && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleSyncSingle(s.id);
                        }}
                        disabled={syncingId === s.id || isStreaming}
                        className="px-2.5 py-1 rounded border border-slate-300 bg-white hover:bg-slate-50 font-semibold text-slate-700 disabled:opacity-50"
                      >
                        {syncingId === s.id ? 'Scraping...' : 'Scrape Link Live'}
                      </button>
                    )}
                  </div>
                  {s.error_log && (
                    <div className="mt-1.5 text-[11px] text-amber-700 flex items-start gap-1">
                      <AlertTriangle className="w-3 h-3 mt-0.5 flex-shrink-0" />
                      <span className="line-clamp-2">{s.error_log}</span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* Right: Context-Based Reviews Extracted from the Selected Link / Category */}
        <div className="lg:col-span-7 bg-white rounded-xl border border-slate-200 shadow-sm p-5 flex flex-col">
          <div className="border-b border-slate-100 pb-3 mb-3 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-slate-900">
                  3. Live Scraped &amp; Imported Reviews by Context
                </h3>
                <p className="text-xs text-slate-500">
                  Showing reviews from:{' '}
                  <strong>
                    {selectedSourceId !== null
                      ? sources.find((s) => s.id === selectedSourceId)?.name
                      : selectedGroup === 'All'
                      ? 'All Scraped & Imported Sources'
                      : selectedGroup}
                  </strong>
                </p>
              </div>
              <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-navy-50 text-navy-700">
                {contextReviews.length} matching reviews
              </span>
            </div>

            {/* Context Filter Chips */}
            <div className="flex flex-wrap gap-1.5">
              {CONTEXT_PRESETS.map((preset) => {
                const active = contextQuery === preset.value && !customContext;
                return (
                  <button
                    key={preset.label}
                    onClick={() => {
                      setCustomContext('');
                      setContextQuery(preset.value);
                    }}
                    className={`px-2.5 py-1 rounded-full text-[11px] font-medium transition ${
                      active ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                    }`}
                  >
                    {preset.label}
                  </button>
                );
              })}
            </div>

            {/* Custom Context Input */}
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                value={customContext}
                onChange={(e) => setCustomContext(e.target.value)}
                placeholder="Filter reviews by any context (e.g. gas refill, chatbot refund, same technician, salon hygiene)..."
                className="w-full pl-8 pr-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
          </div>

          <div className="flex-1 space-y-3 max-h-[440px] overflow-y-auto pr-1">
            {loadingReviews ? (
              <div className="flex items-center justify-center py-16 text-xs text-slate-500 gap-2">
                <Loader2 className="w-4 h-4 animate-spin text-blue-600" />
                Loading reviews by context...
              </div>
            ) : contextReviews.length === 0 ? (
              <div className="text-center py-12 text-xs text-slate-500 space-y-2">
                <p>No reviews match this source &amp; context filter yet.</p>
                <p>
                  If this source is marked <strong>restricted</strong> by the external site (anti-bot/login wall), use the CSV uploader above or select <strong>App Reviews</strong> to view live scraped reviews.
                </p>
              </div>
            ) : (
              contextReviews.map((item) => (
                <div key={item.id} className="border border-slate-200 rounded-lg p-3.5 text-xs space-y-2 bg-slate-50/50">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono text-slate-400">#{item.id}</span>
                      <span className="px-2 py-0.5 rounded bg-navy-700 text-white font-semibold text-[11px]">{item.platform}</span>
                      {item.analysis && <SentimentBadge sentiment={item.analysis.sentiment} />}
                      {item.analysis && (
                        <span className="px-2 py-0.5 rounded bg-blue-50 text-blue-700 font-medium text-[11px]">
                          {item.analysis.service_category}
                        </span>
                      )}
                      {item.rating !== null && (
                        <span className="font-semibold text-amber-600">★ {item.rating}</span>
                      )}
                    </div>
                    <SourceLink url={item.source_url} label="Source Link" />
                  </div>
                  {item.title && <div className="font-semibold text-slate-900">{item.title}</div>}
                  <p className="text-slate-700 leading-relaxed">&ldquo;{item.original_text}&rdquo;</p>
                  {item.analysis && (
                    <div className="flex flex-wrap items-center gap-2 pt-1 text-[11px] text-slate-500">
                      <span><strong>Intent:</strong> {item.analysis.customer_intent}</span>
                      <span>·</span>
                      <span><strong>Repurchase:</strong> {item.analysis.repurchase_intention}</span>
                      <span>·</span>
                      <span><strong>Stages:</strong> {item.analysis.journey_stages.join(', ')}</span>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Quick Paste Review Form + Execution Logs */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form onSubmit={handleManualSubmit} className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <div className="flex items-center gap-2">
            <PlusCircle className="w-4 h-4 text-purple-600" />
            <h3 className="text-sm font-semibold text-slate-900">Quick Paste Single Review / Customer Quote</h3>
          </div>
          <div className="grid grid-cols-3 gap-2">
            <select
              value={manualPlatform}
              onChange={(e) => setManualPlatform(e.target.value)}
              className="text-xs border border-slate-300 rounded-lg px-2.5 py-2"
            >
              <option>Facebook</option>
              <option>LinkedIn</option>
              <option>Reddit</option>
              <option>Trustpilot</option>
              <option>Consumer Court</option>
              <option>MouthShut</option>
              <option>Justdial</option>
              <option>Customer Interview</option>
            </select>
            <input
              type="text"
              placeholder="Author (optional)"
              value={manualAuthor}
              onChange={(e) => setManualAuthor(e.target.value)}
              className="text-xs border border-slate-300 rounded-lg px-2.5 py-2"
            />
            <input
              type="number"
              min="1"
              max="5"
              step="0.5"
              placeholder="Rating 1-5"
              value={manualRating}
              onChange={(e) => setManualRating(e.target.value)}
              className="text-xs border border-slate-300 rounded-lg px-2.5 py-2"
            />
          </div>
          <input
            type="url"
            placeholder="Original post/comment URL"
            value={manualUrl}
            onChange={(e) => setManualUrl(e.target.value)}
            className="w-full text-xs border border-slate-300 rounded-lg px-2.5 py-2"
          />
          <textarea
            rows={2}
            required
            placeholder="Paste verbatim customer post, complaint, or interview quote..."
            value={manualText}
            onChange={(e) => setManualText(e.target.value)}
            className="w-full text-xs border border-slate-300 rounded-lg px-2.5 py-2"
          />
          <button type="submit" className="px-4 py-1.5 rounded-lg bg-purple-600 text-white text-xs font-medium hover:bg-purple-700">
            Import &amp; Analyze Record
          </button>
        </form>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">Recent Ingestion Execution Logs</h3>
          {logs.length === 0 ? (
            <p className="text-xs text-slate-500">No ingestion logs yet.</p>
          ) : (
            <div className="space-y-1.5 max-h-44 overflow-y-auto text-xs">
              {logs.map((l) => (
                <div key={l.id} className="flex items-center justify-between bg-slate-50 px-3 py-2 rounded-md">
                  <span>
                    Source #{l.source_id} · <strong className="uppercase">{l.status}</strong> · fetched {l.records_fetched}, new {l.records_new}, duplicates {l.duplicates_found}
                    {l.error_message ? ` — ${l.error_message.slice(0, 120)}` : ''}
                  </span>
                  <span className="text-slate-400">{l.started_at ? new Date(l.started_at).toLocaleTimeString() : ''}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Modal: Scrape Manual URL in Real Time */}
      {showUrlModal && (
        <div className="fixed inset-0 bg-slate-900/50 flex items-center justify-center z-50 p-4">
          <form onSubmit={handleScrapeManualUrl} className="bg-white rounded-xl border border-slate-200 max-w-lg w-full p-6 space-y-4 shadow-xl">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Link2 className="w-4 h-4 text-blue-600" />
                <h3 className="text-base font-bold text-slate-900">Scrape Manual URL in Real Time</h3>
              </div>
              <button type="button" onClick={() => setShowUrlModal(false)} className="text-slate-400 hover:text-slate-700">
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-xs text-slate-600">
              Enter any public webpage, Google Play / Apple App Store link, YouTube video URL, Reddit thread, or PDF URL. The engine will visit it live, extract reviews/text, run AI classification, and display the results.
            </p>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Public URL to Scrape</label>
              <input
                type="url"
                required
                placeholder="https://play.google.com/store/apps/details?id=..."
                value={manualUrlInput}
                onChange={(e) => setManualUrlInput(e.target.value)}
                className="w-full text-xs border border-slate-300 rounded-lg px-3 py-2"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Platform Label (Optional)</label>
              <input
                type="text"
                placeholder="e.g. Trustpilot, Blog, Quora, Play Store"
                value={manualUrlPlatform}
                onChange={(e) => setManualUrlPlatform(e.target.value)}
                className="w-full text-xs border border-slate-300 rounded-lg px-3 py-2"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setShowUrlModal(false)} className="px-3 py-1.5 text-xs rounded-lg border border-slate-300">
                Cancel
              </button>
              <button
                type="submit"
                disabled={scrapingCustomUrl}
                className="inline-flex items-center gap-1.5 px-4 py-1.5 text-xs rounded-lg bg-navy-700 text-white font-semibold hover:bg-navy-800 disabled:opacity-60"
              >
                {scrapingCustomUrl ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
                {scrapingCustomUrl ? 'Scraping URL Live...' : 'Scrape URL Live'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
