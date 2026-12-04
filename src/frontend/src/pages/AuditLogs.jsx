import React, { useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import { apiFetch } from '../api/client';
import SeverityBadge from '../components/SeverityBadge';

export default function AuditLogs() {
  const [logs, setLogs] = useState([]);
  const [severity, setSeverity] = useState('all');
  const [search, setSearch] = useState('');

  async function loadLogs() {
    const params = new URLSearchParams();
    if (severity !== 'all') params.set('severity', severity);
    if (search.trim()) params.set('search', search.trim());
    const data = await apiFetch(`/audit?${params.toString()}`);
    setLogs(data);
  }

  useEffect(() => {
    loadLogs();
  }, [severity]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && loadLogs()}
            placeholder="Search action, call ID, or resource..."
            className="w-full rounded-lg border border-slate-200 py-2 pr-3 pl-9 text-xs focus:border-indigo-500 focus:outline-none"
          />
        </div>
        <select
          value={severity}
          onChange={(e) => setSeverity(e.target.value)}
          className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
        >
          <option value="all">All Severities</option>
          <option value="Critical">Critical</option>
          <option value="High">High</option>
          <option value="Medium">Medium</option>
          <option value="Low">Low</option>
          <option value="Info">Info</option>
        </select>
        <button onClick={loadLogs} className="rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white">
          Search
        </button>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead className="bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Timestamp (UTC)</th>
                <th className="px-4 py-3">Severity</th>
                <th className="px-4 py-3">Event Type</th>
                <th className="px-4 py-3">Actor</th>
                <th className="px-4 py-3">Resource</th>
                <th className="px-4 py-3">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.map((l) => (
                <tr key={l.id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5 font-mono text-[11px] text-slate-500 whitespace-nowrap">
                    {new Date(l.created_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-2.5">
                    <SeverityBadge level={l.severity} />
                  </td>
                  <td className="px-4 py-2.5 font-mono text-[11px] text-slate-700">{l.event_type}</td>
                  <td className="px-4 py-2.5">
                    <span className="font-semibold text-slate-900">{l.actor_username}</span>{' '}
                    <span className="text-slate-400">({l.actor_role})</span>
                  </td>
                  <td className="px-4 py-2.5 font-mono text-[11px] text-slate-600">
                    {l.resource_type}:{l.resource_id}
                  </td>
                  <td className="px-4 py-2.5 text-slate-700">{l.action}</td>
                </tr>
              ))}
              {logs.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                    No audit log entries match the current query.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
