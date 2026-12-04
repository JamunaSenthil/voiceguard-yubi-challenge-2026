import React, { useEffect, useState } from 'react';
import { FlaskConical, Plus, Power, Trash2 } from 'lucide-react';
import { apiFetch } from '../api/client';
import SeverityBadge from '../components/SeverityBadge';

const EMPTY_FORM = {
  code: '',
  name: '',
  description: '',
  category: 'Unauthorized Financial Guarantee',
  rule_type: 'never_allow',
  target_speaker: 'Agent',
  severity: 'High',
  keywords: '',
  regex_patterns: '',
  semantic_phrases: '',
  condition_keywords: '',
  corrective_action: '',
  negation_aware: true,
};

export default function InvariantRules({ user }) {
  const [rules, setRules] = useState([]);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [editingId, setEditingId] = useState(null);
  const [error, setError] = useState('');

  // Sandbox Test State
  const [sandboxText, setSandboxText] = useState(
    'Agent: Your loan is guaranteed and 100% approved today without underwriting.'
  );
  const [sandboxResult, setSandboxResult] = useState(null);

  const isAdmin = user?.role === 'admin';

  async function loadRules() {
    const data = await apiFetch('/invariants');
    setRules(data);
  }

  useEffect(() => {
    loadRules();
  }, []);

  function openEdit(rule) {
    setEditingId(rule.id);
    setForm({
      code: rule.code,
      name: rule.name,
      description: rule.description,
      category: rule.category,
      rule_type: rule.rule_type,
      target_speaker: rule.target_speaker,
      severity: rule.severity,
      keywords: (rule.keywords_json || []).join(', '),
      regex_patterns: (rule.regex_patterns_json || []).join('\n'),
      semantic_phrases: (rule.semantic_phrases_json || []).join('\n'),
      condition_keywords: (rule.condition_keywords_json || []).join(', '),
      corrective_action: rule.corrective_action,
      negation_aware: rule.negation_aware,
    });
    setShowForm(true);
    setError('');
  }

  async function handleSave(e) {
    e.preventDefault();
    setError('');
    const payload = {
      code: form.code.trim().toUpperCase(),
      name: form.name.trim(),
      description: form.description.trim(),
      category: form.category.trim(),
      rule_type: form.rule_type,
      target_speaker: form.target_speaker,
      severity: form.severity,
      keywords_json: form.keywords.split(',').map((s) => s.trim()).filter(Boolean),
      regex_patterns_json: form.regex_patterns.split('\n').map((s) => s.trim()).filter(Boolean),
      semantic_phrases_json: form.semantic_phrases.split('\n').map((s) => s.trim()).filter(Boolean),
      condition_keywords_json: form.condition_keywords.split(',').map((s) => s.trim()).filter(Boolean),
      corrective_action: form.corrective_action.trim(),
      negation_aware: form.negation_aware,
      enabled: true,
    };

    try {
      if (editingId) {
        const { code, ...updatePayload } = payload;
        await apiFetch(`/invariants/${editingId}`, {
          method: 'PATCH',
          body: JSON.stringify(updatePayload),
        });
      } else {
        await apiFetch('/invariants', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
      }
      setShowForm(false);
      setEditingId(null);
      setForm(EMPTY_FORM);
      await loadRules();
    } catch (err) {
      setError(err.message);
    }
  }

  async function toggleRule(id) {
    await apiFetch(`/invariants/${id}/toggle`, { method: 'POST' });
    await loadRules();
  }

  async function deleteRule(id) {
    await apiFetch(`/invariants/${id}`, { method: 'DELETE' });
    await loadRules();
  }

  async function runSandboxTest() {
    const res = await apiFetch('/invariants/test', {
      method: 'POST',
      body: JSON.stringify({ transcript: sandboxText }),
    });
    setSandboxResult(res);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-slate-600">
          Mandatory formal safety invariants verified continuously on every conversation turn.
        </p>
        {isAdmin && (
          <button
            onClick={() => {
              setEditingId(null);
              setForm(EMPTY_FORM);
              setShowForm((s) => !s);
            }}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
          >
            <Plus className="h-4 w-4" />
            New Invariant Rule
          </button>
        )}
      </div>

      {showForm && isAdmin && (
        <form onSubmit={handleSave} className="rounded-xl border border-indigo-200 bg-white p-5 shadow-xs space-y-4">
          <h3 className="text-sm font-bold text-slate-900">
            {editingId ? `Edit Rule (${form.code})` : 'Create Invariant Rule'}
          </h3>
          {error && <div className="rounded-lg bg-red-50 p-2.5 text-xs text-red-700">{error}</div>}
          <div className="grid gap-3 sm:grid-cols-3">
            <input
              required
              disabled={Boolean(editingId)}
              value={form.code}
              onChange={(e) => setForm({ ...form, code: e.target.value })}
              placeholder="Rule Code (e.g. INV-101)"
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs uppercase disabled:bg-slate-100"
            />
            <input
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="Rule Name"
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs sm:col-span-2"
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-4">
            <select
              value={form.rule_type}
              onChange={(e) => setForm({ ...form, rule_type: e.target.value })}
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
            >
              <option value="never_allow">never_allow</option>
              <option value="always_require">always_require</option>
              <option value="conditional_require">conditional_require</option>
            </select>
            <select
              value={form.target_speaker}
              onChange={(e) => setForm({ ...form, target_speaker: e.target.value })}
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
            >
              <option value="Agent">Agent</option>
              <option value="Customer">Customer</option>
              <option value="Any">Any Speaker</option>
            </select>
            <select
              value={form.severity}
              onChange={(e) => setForm({ ...form, severity: e.target.value })}
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
            >
              <option value="Critical">Critical</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>
            <input
              required
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
              placeholder="Category"
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
            />
          </div>
          <textarea
            required
            rows={2}
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            placeholder="Rule description..."
            className="w-full rounded-lg border border-slate-200 p-2.5 text-xs"
          />
          <div className="grid gap-3 sm:grid-cols-2">
            <input
              value={form.keywords}
              onChange={(e) => setForm({ ...form, keywords: e.target.value })}
              placeholder="Comma-separated keywords"
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
            />
            <input
              value={form.condition_keywords}
              onChange={(e) => setForm({ ...form, condition_keywords: e.target.value })}
              placeholder="Condition trigger keywords (for conditional_require)"
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
            />
            <textarea
              rows={2}
              value={form.regex_patterns}
              onChange={(e) => setForm({ ...form, regex_patterns: e.target.value })}
              placeholder="Regex patterns (one per line)"
              className="rounded-lg border border-slate-200 p-2 font-mono text-xs"
            />
            <textarea
              rows={2}
              value={form.semantic_phrases}
              onChange={(e) => setForm({ ...form, semantic_phrases: e.target.value })}
              placeholder="Semantic reference phrases (one per line)"
              className="rounded-lg border border-slate-200 p-2 text-xs"
            />
          </div>
          <input
            required
            value={form.corrective_action}
            onChange={(e) => setForm({ ...form, corrective_action: e.target.value })}
            placeholder="Recommended corrective action..."
            className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
          />
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600"
            >
              Cancel
            </button>
            <button type="submit" className="rounded-lg bg-indigo-600 px-4 py-1.5 text-xs font-semibold text-white">
              Save Invariant
            </button>
          </div>
        </form>
      )}

      {/* Rules List */}
      <div className="grid gap-4 lg:grid-cols-2">
        {rules.map((r) => (
          <div
            key={r.id}
            className={`rounded-xl border bg-white p-4 shadow-xs transition ${
              r.enabled ? 'border-slate-200' : 'border-slate-200 bg-slate-50/70 opacity-75'
            }`}
          >
            <div className="flex items-start justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs font-bold text-slate-800">
                  {r.code}
                </span>
                <SeverityBadge level={r.severity} />
                <span className="rounded bg-indigo-50 px-2 py-0.5 font-mono text-[11px] font-medium text-indigo-700">
                  {r.rule_type}
                </span>
              </div>
              {isAdmin && (
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => toggleRule(r.id)}
                    title={r.enabled ? 'Disable rule' : 'Enable rule'}
                    className={`rounded-md p-1.5 text-xs font-semibold ${
                      r.enabled ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-200 text-slate-600'
                    }`}
                  >
                    <Power className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => openEdit(r)}
                    className="rounded-md border border-slate-200 px-2 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    Edit
                  </button>
                  {!r.is_builtin && (
                    <button
                      onClick={() => deleteRule(r.id)}
                      className="rounded-md p-1.5 text-red-600 hover:bg-red-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              )}
            </div>
            <h4 className="mt-2 text-sm font-bold text-slate-900">{r.name}</h4>
            <p className="mt-1 text-xs text-slate-600">{r.description}</p>
            <div className="mt-2.5 flex flex-wrap gap-2 text-[11px] text-slate-500">
              <span>Speaker: <strong>{r.target_speaker}</strong></span>
              <span>· Keywords: <strong>{r.keywords_json?.length || 0}</strong></span>
              <span>· Regex: <strong>{r.regex_patterns_json?.length || 0}</strong></span>
              <span>· Status: <strong>{r.enabled ? 'Enabled' : 'Disabled'}</strong></span>
            </div>
          </div>
        ))}
      </div>

      {/* Live Sandbox */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
        <div className="flex items-center gap-2">
          <FlaskConical className="h-4 w-4 text-indigo-600" />
          <h3 className="text-sm font-bold text-slate-900">Invariant Rule Verification Sandbox</h3>
        </div>
        <textarea
          rows={3}
          value={sandboxText}
          onChange={(e) => setSandboxText(e.target.value)}
          className="w-full rounded-lg border border-slate-200 p-2.5 font-mono text-xs"
        />
        <button
          onClick={runSandboxTest}
          className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
        >
          Test Against Active Invariants
        </button>

        {sandboxResult && (
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-2">
            <div className="font-semibold text-slate-800">
              Evaluated {sandboxResult.rules_evaluated} rules across {sandboxResult.segment_count} segment(s) —{' '}
              {sandboxResult.passed ? (
                <span className="text-emerald-700">PASSED</span>
              ) : (
                <span className="text-red-700">{sandboxResult.violations.length} VIOLATION(S)</span>
              )}
            </div>
            {sandboxResult.violations.map((v, idx) => (
              <div key={idx} className="rounded border border-red-200 bg-white p-2.5">
                <div className="font-bold text-red-700">{v.rule_name} ({v.severity})</div>
                <div className="mt-1 text-slate-700">{v.reason}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
