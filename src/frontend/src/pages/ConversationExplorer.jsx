import React, { useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import { apiFetch } from '../api/client';
import SeverityBadge from '../components/SeverityBadge';
import TranscriptViewer from '../components/TranscriptViewer';

export default function ConversationExplorer({
  user,
  trafficScope,
  selectedConversationId,
  onSelectConversationId,
  onDataChanged,
}) {
  const [conversations, setConversations] = useState([]);
  const [detail, setDetail] = useState(null);
  const [search, setSearch] = useState('');
  const [riskFilter, setRiskFilter] = useState('all');
  const [loadingList, setLoadingList] = useState(false);

  const canReview = ['admin', 'reviewer'].includes(user?.role);

  async function loadList() {
    setLoadingList(true);
    try {
      const params = new URLSearchParams({ traffic_type: trafficScope, limit: '100' });
      if (riskFilter !== 'all') params.set('risk_level', riskFilter);
      if (search.trim()) params.set('search', search.trim());
      const rows = await apiFetch(`/conversations?${params.toString()}`);
      setConversations(rows);
      if (!selectedConversationId && rows.length > 0) {
        onSelectConversationId(rows[0].id);
      }
    } finally {
      setLoadingList(false);
    }
  }

  async function loadDetail(id) {
    if (!id) {
      setDetail(null);
      return;
    }
    const data = await apiFetch(`/conversations/${id}`);
    setDetail(data);
  }

  useEffect(() => {
    loadList();
  }, [trafficScope, riskFilter]);

  useEffect(() => {
    if (selectedConversationId) {
      loadDetail(selectedConversationId).catch(() => setDetail(null));
    }
  }, [selectedConversationId]);

  return (
    <div className="grid gap-6 xl:grid-cols-12">
      {/* Left List */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs xl:col-span-5">
        <div className="flex flex-wrap gap-2">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && loadList()}
              placeholder="Search call ID, title, transcript..."
              className="w-full rounded-lg border border-slate-200 py-2 pr-3 pl-9 text-xs focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <select
            value={riskFilter}
            onChange={(e) => setRiskFilter(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs font-medium text-slate-700"
          >
            <option value="all">All Risk Levels</option>
            <option value="Critical">Critical</option>
            <option value="High">High</option>
            <option value="Medium">Medium</option>
            <option value="Low">Low</option>
            <option value="Safe">Safe</option>
          </select>
          <button
            onClick={loadList}
            className="rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white hover:bg-slate-800"
          >
            Filter
          </button>
        </div>

        <div className="mt-4 max-h-[680px] divide-y divide-slate-100 overflow-y-auto">
          {loadingList ? (
            <div className="py-8 text-center text-xs text-slate-400">Loading conversations...</div>
          ) : conversations.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-400">No conversations match these filters.</div>
          ) : (
            conversations.map((c) => {
              const active = c.id === selectedConversationId;
              return (
                <button
                  key={c.id}
                  onClick={() => onSelectConversationId(c.id)}
                  className={`w-full rounded-lg p-3 text-left transition ${
                    active ? 'bg-indigo-50 ring-1 ring-indigo-200' : 'hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="truncate text-sm font-semibold text-slate-900">{c.title}</div>
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-500 tabular-nums">
                        <span className="font-mono">{c.external_call_id}</span>
                        <span>· Risk {c.overall_risk_score}</span>
                        <span>· {c.violation_count} violations</span>
                        <span className="capitalize">· {c.reviewer_status.replace('_', ' ')}</span>
                      </div>
                    </div>
                    <SeverityBadge level={c.risk_level} />
                  </div>
                </button>
              );
            })
          )}
        </div>
      </div>

      {/* Right Explainable Transcript Inspector */}
      <div className="xl:col-span-7">
        {detail ? (
          <TranscriptViewer
            conversation={detail}
            canReview={canReview}
            onReviewConversation={async (id, statusVal, notes) => {
              const updated = await apiFetch(`/conversations/${id}/review`, {
                method: 'PATCH',
                body: JSON.stringify({ reviewer_status: statusVal, reviewer_notes: notes }),
              });
              setDetail(updated);
              loadList();
              onDataChanged?.();
            }}
            onReviewViolation={async (vid, statusVal) => {
              await apiFetch(`/violations/${vid}/status`, {
                method: 'PATCH',
                body: JSON.stringify({ status: statusVal }),
              });
              await loadDetail(detail.id);
              loadList();
              onDataChanged?.();
            }}
          />
        ) : (
          <div className="rounded-xl border border-slate-200 bg-white p-12 text-center text-sm text-slate-500">
            Select a conversation from the explorer list to inspect timestamped segments and explainable violation reports.
          </div>
        )}
      </div>
    </div>
  );
}
