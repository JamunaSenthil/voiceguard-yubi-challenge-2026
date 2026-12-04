import React, { useEffect, useState } from 'react';
import { Download, Search } from 'lucide-react';
import { apiFetch, downloadAuthorizedFile } from '../api/client';
import SeverityBadge from '../components/SeverityBadge';

export default function ViolationReports({ user, trafficScope, onInspectConversation, onDataChanged }) {
  const [rows, setRows] = useState([]);
  const [severity, setSeverity] = useState('all');
  const [engine, setEngine] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState(null);

  const canReview = ['admin', 'reviewer'].includes(user?.role);

  async function loadViolations() {
    const params = new URLSearchParams({ traffic_type: trafficScope });
    if (severity !== 'all') params.set('severity', severity);
    if (engine !== 'all') params.set('source_engine', engine);
    if (statusFilter !== 'all') params.set('status', statusFilter);
    if (search.trim()) params.set('search', search.trim());
    const data = await apiFetch(`/violations?${params.toString()}`);
    setRows(data);
  }

  useEffect(() => {
    loadViolations();
  }, [trafficScope, severity, engine, statusFilter]);

  async function updateStatus(id, newStatus) {
    const updated = await apiFetch(`/violations/${id}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status: newStatus }),
    });
    setRows((prev) => prev.map((r) => (r.id === id ? updated : r)));
    if (selected?.id === id) setSelected(updated);
    onDataChanged?.();
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && loadViolations()}
              placeholder="Search rule, category, reason..."
              className="w-60 rounded-lg border border-slate-200 py-2 pr-3 pl-9 text-xs focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
            className="rounded-lg border border-slate-200 px-2.5 py-2 text-xs"
          >
            <option value="all">All Severities</option>
            <option value="Critical">Critical</option>
            <option value="High">High</option>
            <option value="Medium">Medium</option>
            <option value="Low">Low</option>
          </select>
          <select
            value={engine}
            onChange={(e) => setEngine(e.target.value)}
            className="rounded-lg border border-slate-200 px-2.5 py-2 text-xs"
          >
            <option value="all">All Engines</option>
            <option value="policy">Policy</option>
            <option value="privacy">Privacy</option>
            <option value="invariant">Invariant</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-200 px-2.5 py-2 text-xs"
          >
            <option value="all">All Review Statuses</option>
            <option value="open">Open</option>
            <option value="confirmed">Confirmed</option>
            <option value="false_positive">False Positive</option>
            <option value="mitigated">Mitigated</option>
          </select>
          <button
            onClick={loadViolations}
            className="rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white"
          >
            Apply
          </button>
        </div>

        <button
          onClick={() => downloadAuthorizedFile(`/violations/export/csv?traffic_type=${trafficScope}`, 'violation_reports.csv')}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <Download className="h-3.5 w-3.5" />
          Export CSV
        </button>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Severity</th>
                <th className="px-4 py-3">Category &amp; Rule</th>
                <th className="px-4 py-3">Engine</th>
                <th className="px-4 py-3">Highlighted Evidence</th>
                <th className="px-4 py-3">Confidence</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((v) => (
                <tr key={v.id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3 whitespace-nowrap">
                    <SeverityBadge level={v.severity} />
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900">{v.category}</div>
                    <div className="font-mono text-[11px] text-slate-500">{v.rule_name}</div>
                  </td>
                  <td className="px-4 py-3 uppercase font-semibold text-indigo-700">{v.source_engine}</td>
                  <td className="max-w-xs truncate px-4 py-3 font-mono text-[11px] text-red-700">
                    {v.is_pii ? v.masked_evidence || '[REDACTED]' : v.highlighted_text}
                  </td>
                  <td className="px-4 py-3 tabular-nums font-semibold text-slate-700">
                    {(v.confidence * 100).toFixed(0)}%
                  </td>
                  <td className="px-4 py-3 capitalize text-slate-700">{v.status.replace('_', ' ')}</td>
                  <td className="px-4 py-3 whitespace-nowrap">
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => setSelected(v)}
                        className="font-semibold text-indigo-600 hover:underline"
                      >
                        Explain
                      </button>
                      <button
                        onClick={() => onInspectConversation(v.conversation_id)}
                        className="font-semibold text-slate-600 hover:underline"
                      >
                        Call #{v.conversation_id}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {rows.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                    No violation reports match the current filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selected && (
        <div className="rounded-xl border border-indigo-200 bg-white p-5 shadow-sm">
          <div className="flex items-start justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <SeverityBadge level={selected.severity} />
                <h3 className="text-sm font-bold text-slate-900">{selected.rule_name}</h3>
              </div>
              <p className="mt-2 text-xs text-slate-700">
                <strong>Original Statement:</strong>{' '}
                {selected.is_pii ? selected.masked_evidence || '[REDACTED_PII]' : selected.original_statement}
              </p>
              <p className="mt-1.5 text-xs text-slate-700">
                <strong>Reason:</strong> {selected.reason}
              </p>
              <p className="mt-1.5 text-xs text-slate-700">
                <strong>Corrective Action:</strong> {selected.corrective_action}
              </p>
            </div>
            <button onClick={() => setSelected(null)} className="text-xs font-semibold text-slate-500 hover:text-slate-900">
              Close
            </button>
          </div>

          {canReview && (
            <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-3">
              {['confirmed', 'false_positive', 'mitigated'].map((st) => (
                <button
                  key={st}
                  onClick={() => updateStatus(selected.id, st)}
                  className={`rounded-md px-3 py-1.5 text-xs font-semibold capitalize ${
                    selected.status === st
                      ? 'bg-indigo-600 text-white'
                      : 'border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  Mark {st.replace('_', ' ')}
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
