import { DataMode } from './types';

const API_BASE = '/api';

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, options);
  if (!res.ok) {
    const errText = await res.text();
    try {
      const parsed = JSON.parse(errText);
      if (parsed?.detail) throw new Error(parsed.detail);
    } catch (e: any) {
      if (e instanceof Error && e.message !== errText && !errText.trim().startsWith('{')) {
        // ignore JSON parse failure
      } else if (e?.message) {
        throw e;
      }
    }
    throw new Error(errText || `HTTP ${res.status}`);
  }
  return res.json();
}

export const api = {
  health: () => request<any>('/health'),
  setOpenAIKey: (api_key: string, model?: string) =>
    request<any>('/settings/openai-key', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key, model }),
    }),
  overview: (mode: DataMode) => request<any>(`/overview?mode=${mode}`),
  sources: () => request<any>('/sources'),
  syncSource: (id: number) => request<any>(`/sources/${id}/sync`, { method: 'POST' }),
  syncAllSources: () => request<any>('/sources/sync-all', { method: 'POST' }),
  startSync: (group?: string, sourceId?: number) => {
    const qs = new URLSearchParams();
    if (sourceId !== undefined) qs.set('source_id', String(sourceId));
    else if (group && group !== 'All') qs.set('source_group', group);
    return request<any>(`/sources/sync-start?${qs.toString()}`, { method: 'POST' });
  },
  syncStatus: () => request<any>('/sources/sync-status'),
  scrapeCustomUrl: (url: string, platform_label?: string, source_name?: string) =>
    request<any>('/sources/scrape-url', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url, platform_label: platform_label || null, source_name: source_name || null }),
    }),
  importFile: async (file: File, sourceSlug: string, platformOverride?: string) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('source_slug', sourceSlug);
    if (platformOverride) fd.append('platform_override', platformOverride);
    const res = await fetch(`${API_BASE}/import/file`, { method: 'POST', body: fd });
    if (!res.ok) throw new Error(await res.text());
    return res.json();
  },
  importManualRecord: (payload: any) =>
    request<any>('/import/manual-record', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  runPipeline: (mode: DataMode, reanalyze = false) =>
    request<any>('/pipeline/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode, reanalyze }),
    }),
  feedback: (params: Record<string, string | boolean>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== '' && v !== undefined && v !== null) qs.set(k, String(v));
    });
    return request<any>(`/feedback?${qs.toString()}`);
  },
  themes: (mode: DataMode) => request<any>(`/themes?mode=${mode}`),
  themeFeedback: (themeId: number) => request<any>(`/themes/${themeId}/feedback`),
  discovery: (mode: DataMode) => request<any>(`/discovery?mode=${mode}`),
  opportunities: (mode: DataMode) => request<any>(`/opportunities?mode=${mode}`),
  bias: (mode: DataMode) => request<any>(`/bias?mode=${mode}`),
  validation: (mode: DataMode) => request<any>(`/validation?mode=${mode}`),
  reviewFeedback: (feedbackId: number, payload: any) =>
    request<any>(`/validation/feedback/${feedbackId}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  reviewEntity: (entityType: 'theme' | 'opportunity', id: number, payload: any) =>
    request<any>(`/validation/${entityType}/${id}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  askAssistant: (question: string, mode: DataMode) =>
    request<any>('/assistant/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, mode }),
    }),
  companyContext: () => request<any>('/company-context'),
};
