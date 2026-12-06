import React, { useEffect, useState, useCallback } from 'react';
import {
  LayoutDashboard,
  Database,
  MessageSquareText,
  Layers,
  GitBranch,
  Repeat,
  Target,
  ShieldAlert,
  ClipboardCheck,
  Bot,
  Play,
  Download,
  KeyRound,
  Loader2,
} from 'lucide-react';
import { api } from './api';
import { DataMode, HealthInfo } from './types';
import { OverviewTab } from './components/OverviewTab';
import { SourcesTab } from './components/SourcesTab';
import { CustomerVoiceTab } from './components/CustomerVoiceTab';
import { ThemeExplorerTab } from './components/ThemeExplorerTab';
import { CustomerJourneyTab } from './components/CustomerJourneyTab';
import { RetentionTab } from './components/RetentionTab';
import { OpportunityRadarTab } from './components/OpportunityRadarTab';
import { BiasTab, QATab } from './components/BiasAndQATabs';
import { AssistantTab } from './components/AssistantTab';
import { ErrorBanner } from './components/SharedUI';

const NAV_ITEMS = [
  { id: 'sources', label: 'Sources & Live Scraper', icon: Database },
  { id: 'overview', label: 'Executive Overview', icon: LayoutDashboard },
  { id: 'voice', label: 'Customer Voice', icon: MessageSquareText },
  { id: 'themes', label: 'Theme Explorer', icon: Layers },
  { id: 'journey', label: 'Customer Journey', icon: GitBranch },
  { id: 'retention', label: 'Retention Intelligence', icon: Repeat },
  { id: 'opportunities', label: 'Opportunity Radar', icon: Target },
  { id: 'bias', label: 'Bias & Research Gaps', icon: ShieldAlert },
  { id: 'qa', label: 'QA & Validation', icon: ClipboardCheck },
  { id: 'assistant', label: 'AI Research Assistant', icon: Bot },
];

export default function App() {
  const [activeTab, setActiveTab] = useState('sources');
  const [mode, setMode] = useState<DataMode>('real');
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [runningPipeline, setRunningPipeline] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [overview, setOverview] = useState<any>(null);
  const [sourcesData, setSourcesData] = useState<{ sources: any[]; recent_logs: any[] }>({ sources: [], recent_logs: [] });
  const [feedbackItems, setFeedbackItems] = useState<any[]>([]);
  const [themes, setThemes] = useState<any[]>([]);
  const [discovery, setDiscovery] = useState<any>(null);
  const [opportunities, setOpportunities] = useState<any[]>([]);
  const [bias, setBias] = useState<any>(null);
  const [validation, setValidation] = useState<any>(null);
  const [companyContext, setCompanyContext] = useState<any>(null);

  const [voiceFilters, setVoiceFilters] = useState({
    search: '',
    platform: '',
    sentiment: '',
    category: '',
    journey_stage: '',
    include_duplicates: false,
  });

  // OpenAI Key Modal
  const [showKeyModal, setShowKeyModal] = useState(false);
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [modelInput, setModelInput] = useState('gpt-4o-mini');

  const loadAll = useCallback(async (targetMode: DataMode, filters = voiceFilters) => {
    setLoading(true);
    setError(null);
    try {
      const [h, ov, src, fb, th, disc, opp, bi, val, ctx] = await Promise.all([
        api.health(),
        api.overview(targetMode),
        api.sources(),
        api.feedback({
          mode: targetMode,
          search: filters.search,
          platform: filters.platform,
          sentiment: filters.sentiment,
          category: filters.category,
          journey_stage: filters.journey_stage,
          include_duplicates: filters.include_duplicates,
        }),
        api.themes(targetMode),
        api.discovery(targetMode),
        api.opportunities(targetMode),
        api.bias(targetMode),
        api.validation(targetMode),
        api.companyContext(),
      ]);
      setHealth(h);
      setOverview(ov);
      setSourcesData(src);
      setFeedbackItems(fb.items || []);
      setThemes(th.themes || []);
      setDiscovery(disc);
      setOpportunities(opp.opportunities || []);
      setBias(bi);
      setValidation(val);
      setCompanyContext(ctx);
    } catch (e: any) {
      setError(e.message || 'Failed to load discovery data from backend.');
    } finally {
      setLoading(false);
    }
  }, [voiceFilters]);

  useEffect(() => {
    loadAll('real');
  }, []);

  const handleFilterChange = async (nextFilters: typeof voiceFilters) => {
    setVoiceFilters(nextFilters);
    const fb = await api.feedback({
      mode,
      search: nextFilters.search,
      platform: nextFilters.platform,
      sentiment: nextFilters.sentiment,
      category: nextFilters.category,
      journey_stage: nextFilters.journey_stage,
      include_duplicates: nextFilters.include_duplicates,
    });
    setFeedbackItems(fb.items || []);
  };

  const handleRunPipeline = async () => {
    setRunningPipeline(true);
    setError(null);
    try {
      await api.runPipeline(mode, true);
      await loadAll(mode);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setRunningPipeline(false);
    }
  };

  const handleSaveKey = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.setOpenAIKey(apiKeyInput, modelInput);
    setShowKeyModal(false);
    setApiKeyInput('');
    const h = await api.health();
    setHealth(h);
  };

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      {/* Sidebar */}
      <aside className="w-64 bg-navy-900 text-slate-200 flex-shrink-0 flex flex-col border-r border-navy-800">
        <div className="p-5 border-b border-navy-800">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-blue-500 to-purple-600 flex items-center justify-center font-bold text-white text-sm">
              UC
            </div>
            <div>
              <div className="text-sm font-bold text-white leading-tight">Urban Company</div>
              <div className="text-[11px] text-blue-300 font-medium">Customer Discovery Engine</div>
            </div>
          </div>
          <div className="mt-3 text-[11px] bg-navy-800/90 border border-navy-700 rounded-lg px-2.5 py-2 text-slate-300">
            <span className="text-blue-300 font-semibold">North Star:</span> Increase 90-day repeat bookings post-completion
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActiveTab(item.id)}
                className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-xs font-medium transition ${
                  active ? 'bg-blue-600 text-white shadow-sm' : 'text-slate-300 hover:bg-navy-800 hover:text-white'
                }`}
              >
                <Icon className="w-4 h-4 flex-shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-4 border-t border-navy-800 text-[11px] text-slate-400 space-y-1">
          <div>
            AI Engine:{' '}
            <span className={health?.openai_configured ? 'text-emerald-400 font-semibold' : 'text-amber-300 font-semibold'}>
              {health?.openai_configured ? `OpenAI (${health.openai_model})` : 'Local NLP + RAG'}
            </span>
          </div>
          <div>
            Real-Time Unique Records: <strong>{health?.real_records_unique ?? 0}</strong>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Bar */}
        <header className="bg-white border-b border-slate-200 px-6 py-3.5 flex flex-wrap items-center justify-between gap-3 sticky top-0 z-20">
          <div>
            <h1 className="text-base font-bold text-slate-900">
              {NAV_ITEMS.find((n) => n.id === activeTab)?.label}
            </h1>
            <p className="text-xs text-slate-500">COLLECT → CLEAN → CLASSIFY → CLUSTER → DISCOVER → VALIDATE → PRIORITIZE → EXPERIMENT</p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold">
              Live Real-Time Data ({health?.real_records_unique ?? 0} unique)
            </span>

            <button
              onClick={handleRunPipeline}
              disabled={runningPipeline}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-blue-600 text-white text-xs font-medium hover:bg-blue-700 disabled:opacity-60"
            >
              {runningPipeline ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
              {runningPipeline ? 'Running AI...' : 'Run AI Pipeline'}
            </button>

            <a
              href="/api/export?mode=real&format=csv"
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white text-slate-700 text-xs font-medium hover:bg-slate-50"
            >
              <Download className="w-3.5 h-3.5" /> Export CSV
            </a>

            <button
              onClick={() => setShowKeyModal(true)}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white text-slate-700 text-xs font-medium hover:bg-slate-50"
            >
              <KeyRound className="w-3.5 h-3.5" /> {health?.openai_configured ? 'OpenAI Connected' : 'Set OpenAI Key'}
            </button>
          </div>
        </header>

        <main className="flex-1 p-6 max-w-[1440px] w-full mx-auto space-y-6">
          {error && <ErrorBanner message={error} />}
          {loading ? (
            <div className="flex items-center justify-center py-24 text-sm text-slate-500 gap-2">
              <Loader2 className="w-5 h-5 animate-spin text-blue-600" />
              Loading customer intelligence workspace...
            </div>
          ) : (
            <>
              {activeTab === 'overview' && (
                <OverviewTab
                  overview={overview}
                  companyContext={companyContext}
                  onNavigate={setActiveTab}
                />
              )}
              {activeTab === 'sources' && (
                <SourcesTab
                  sources={sourcesData.sources}
                  logs={sourcesData.recent_logs}
                  realRecordsCount={health?.real_records_total ?? 0}
                  onRefresh={() => loadAll(mode)}
                />
              )}
              {activeTab === 'voice' && (
                <CustomerVoiceTab
                  items={feedbackItems}
                  filters={voiceFilters}
                  onFilterChange={handleFilterChange}
                  onRefresh={() => loadAll(mode)}
                />
              )}
              {activeTab === 'themes' && <ThemeExplorerTab themes={themes} />}
              {activeTab === 'journey' && <CustomerJourneyTab discovery={discovery} />}
              {activeTab === 'retention' && <RetentionTab discovery={discovery} />}
              {activeTab === 'opportunities' && (
                <OpportunityRadarTab opportunities={opportunities} onRefresh={() => loadAll(mode)} />
              )}
              {activeTab === 'bias' && <BiasTab bias={bias} />}
              {activeTab === 'qa' && <QATab validation={validation} onNavigate={setActiveTab} />}
              {activeTab === 'assistant' && <AssistantTab mode={mode} />}
            </>
          )}
        </main>
      </div>

      {/* OpenAI API Key Modal */}
      {showKeyModal && (
        <div className="fixed inset-0 bg-slate-900/50 flex items-center justify-center z-50 p-4">
          <form onSubmit={handleSaveKey} className="bg-white rounded-xl border border-slate-200 max-w-md w-full p-6 space-y-4 shadow-xl">
            <h3 className="text-base font-bold text-slate-900">Configure OpenAI API Credentials</h3>
            <p className="text-xs text-slate-600">
              Provide an OpenAI API key to enable live GPT classification, embeddings, and RAG narrative synthesis. Stored in backend memory for this session (or set <code>OPENAI_API_KEY</code> in <code>backend/.env</code>).
            </p>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">OpenAI API Key</label>
              <input
                type="password"
                required
                placeholder="sk-..."
                value={apiKeyInput}
                onChange={(e) => setApiKeyInput(e.target.value)}
                className="w-full text-xs border border-slate-300 rounded-lg px-3 py-2"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Model</label>
              <input
                type="text"
                value={modelInput}
                onChange={(e) => setModelInput(e.target.value)}
                className="w-full text-xs border border-slate-300 rounded-lg px-3 py-2"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setShowKeyModal(false)} className="px-3 py-1.5 text-xs rounded-lg border border-slate-300">
                Cancel
              </button>
              <button type="submit" className="px-4 py-1.5 text-xs rounded-lg bg-navy-700 text-white font-medium hover:bg-navy-800">
                Save Key
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
