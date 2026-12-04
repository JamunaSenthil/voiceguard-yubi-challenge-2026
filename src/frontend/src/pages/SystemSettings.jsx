import React, { useEffect, useState } from 'react';
import { CheckCircle2, Cpu, Database, Save, Shield, XCircle } from 'lucide-react';
import { apiFetch } from '../api/client';

function StatusPill({ active, labelTrue = 'Active', labelFalse = 'Not Configured' }) {
  return active ? (
    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
      <CheckCircle2 className="h-3.5 w-3.5" /> {labelTrue}
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-semibold text-slate-600">
      <XCircle className="h-3.5 w-3.5" /> {labelFalse}
    </span>
  );
}

export default function SystemSettings({ user }) {
  const [capabilities, setCapabilities] = useState(null);
  const [settingsList, setSettingsList] = useState([]);
  const [edits, setEdits] = useState({});
  const [savedMsg, setSavedMsg] = useState('');

  const isAdmin = user?.role === 'admin';

  async function loadAll() {
    const [cap, list] = await Promise.all([
      apiFetch('/settings/capabilities/status'),
      apiFetch('/settings'),
    ]);
    setCapabilities(cap);
    setSettingsList(list);
    const map = {};
    for (const s of list) {
      map[s.key] = JSON.stringify(s.value_json, null, 2);
    }
    setEdits(map);
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function saveSetting(item) {
    setSavedMsg('');
    const parsed = JSON.parse(edits[item.key]);
    await apiFetch(`/settings/${item.key}`, {
      method: 'PUT',
      body: JSON.stringify({ value_json: parsed, description: item.description }),
    });
    setSavedMsg(`Saved '${item.key}'`);
    await loadAll();
  }

  return (
    <div className="space-y-6">
      {capabilities && (
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-2.5">
            <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <Cpu className="h-4 w-4 text-indigo-600" /> NLP &amp; Optional LLM Stack
            </div>
            <div className="flex items-center justify-between text-xs">
              <span>spaCy ({capabilities.nlp.spacy_model})</span>
              <StatusPill active={capabilities.nlp.spacy_installed} />
            </div>
            <div className="flex items-center justify-between text-xs">
              <span>TF-IDF Semantic Similarity</span>
              <StatusPill active={capabilities.nlp.tfidf_semantic_similarity_active} />
            </div>
            <div className="flex items-center justify-between text-xs">
              <span>Sentence Transformers</span>
              <StatusPill active={capabilities.nlp.sentence_transformers_installed} labelFalse="Not Installed" />
            </div>
            <div className="flex items-center justify-between text-xs">
              <span>Optional LLM Verifier</span>
              <StatusPill active={capabilities.nlp.llm_integration_configured} labelFalse="API Key Unset" />
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-2.5">
            <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <Database className="h-4 w-4 text-indigo-600" /> Speech, Storage &amp; Queue
            </div>
            <div className="flex items-center justify-between text-xs">
              <span>Database Engine</span>
              <span className="font-mono font-semibold text-slate-800">{capabilities.database_backend}</span>
            </div>
            <div className="flex items-center justify-between text-xs">
              <span>SpeechRecognition + WAV PCM</span>
              <StatusPill active={capabilities.speech_to_text.speech_recognition_installed} />
            </div>
            <div className="flex items-center justify-between text-xs">
              <span>PocketSphinx Offline STT</span>
              <StatusPill active={capabilities.speech_to_text.pocketsphinx_offline_available} labelFalse="Not Installed" />
            </div>
            <div className="flex items-center justify-between text-xs">
              <span>Redis Queue</span>
              <StatusPill active={capabilities.queue_and_cache.redis_connected} labelFalse="Using Async Queue" />
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-2.5">
            <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <Shield className="h-4 w-4 text-indigo-600" /> Security &amp; Access Controls
            </div>
            <div className="flex items-center justify-between text-xs">
              <span>Authentication</span>
              <span className="font-mono font-semibold">{capabilities.security.jwt_auth}</span>
            </div>
            <div className="flex items-center justify-between text-xs">
              <span>Password Hashing</span>
              <span className="font-mono text-[11px]">{capabilities.security.password_hashing}</span>
            </div>
            <div className="flex items-center justify-between text-xs">
              <span>PII Redaction Engine</span>
              <StatusPill active={capabilities.security.pii_masking_active} />
            </div>
          </div>
        </div>
      )}

      {savedMsg && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs font-semibold text-emerald-700">
          {savedMsg}
        </div>
      )}

      <div className="space-y-4">
        {settingsList.map((item) => (
          <div key={item.key} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="font-mono text-sm font-bold text-slate-900">{item.key}</h3>
                <p className="text-xs text-slate-500">{item.description}</p>
              </div>
              {isAdmin && (
                <button
                  onClick={() => saveSetting(item)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700"
                >
                  <Save className="h-3.5 w-3.5" />
                  Save Config
                </button>
              )}
            </div>
            <textarea
              rows={5}
              disabled={!isAdmin}
              value={edits[item.key] || ''}
              onChange={(e) => setEdits({ ...edits, [item.key]: e.target.value })}
              className="w-full rounded-lg border border-slate-200 p-3 font-mono text-xs disabled:bg-slate-50"
            />
          </div>
        ))}
      </div>
    </div>
  );
}
