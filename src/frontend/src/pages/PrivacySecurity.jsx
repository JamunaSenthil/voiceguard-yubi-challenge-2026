import React, { useEffect, useState } from 'react';
import { Lock, ShieldCheck } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiFetch } from '../api/client';
import MetricCard from '../components/MetricCard';
import SeverityBadge from '../components/SeverityBadge';

export default function PrivacySecurity({ trafficScope, onInspectConversation }) {
  const [summary, setSummary] = useState(null);

  useEffect(() => {
    apiFetch(`/violations/privacy-summary?traffic_type=${trafficScope}`)
      .then(setSummary)
      .catch(() => {});
  }, [trafficScope]);

  if (!summary) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
        Loading privacy and PII monitoring telemetry...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          title="Total Privacy Alerts"
          value={summary.total_privacy_alerts}
          subtitle="PII, PCI & Credential exposures"
          icon={Lock}
          tone="red"
        />
        <MetricCard
          title="Critical Exposures"
          value={summary.by_severity?.Critical || 0}
          subtitle="Credentials, SSNs, Luhn-verified PANs"
          icon={ShieldCheck}
          tone="red"
        />
        <MetricCard
          title="High Severity PII"
          value={summary.by_severity?.High || 0}
          subtitle="Bank account / routing disclosures"
          tone="amber"
        />
        <MetricCard
          title="Medium / Low PII"
          value={(summary.by_severity?.Medium || 0) + (summary.by_severity?.Low || 0)}
          subtitle="DOB, email, phone readbacks (masked)"
          tone="slate"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-sm font-bold text-slate-900">PII Types Detected</h2>
          <p className="mb-4 text-xs text-slate-500">All evidence is automatically masked in reports</p>
          <div className="h-60">
            {(summary.by_pii_type || []).length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-slate-400">
                No PII exposures recorded
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={summary.by_pii_type} layout="vertical" margin={{ left: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" tick={{ fontSize: 11 }} allowDecimals={false} />
                  <YAxis dataKey="pii_type" type="category" width={110} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#dc2626" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-2">
          <h2 className="mb-3 text-sm font-bold text-slate-900">Masked Privacy Violation Feed</h2>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
                <tr>
                  <th className="px-3 py-2.5">Severity</th>
                  <th className="px-3 py-2.5">PII Type</th>
                  <th className="px-3 py-2.5">Masked Evidence</th>
                  <th className="px-3 py-2.5">Rule &amp; Corrective Action</th>
                  <th className="px-3 py-2.5">Call</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(summary.recent_alerts || []).map((a) => (
                  <tr key={a.id} className="hover:bg-slate-50">
                    <td className="px-3 py-2.5">
                      <SeverityBadge level={a.severity} />
                    </td>
                    <td className="px-3 py-2.5 font-mono font-semibold text-slate-800">{a.pii_type}</td>
                    <td className="px-3 py-2.5 font-mono text-red-700">{a.masked_evidence}</td>
                    <td className="px-3 py-2.5">
                      <div className="font-semibold text-slate-900">{a.rule_name}</div>
                      <div className="text-[11px] text-slate-500">{a.corrective_action}</div>
                    </td>
                    <td className="px-3 py-2.5">
                      <button
                        onClick={() => onInspectConversation(a.conversation_id)}
                        className="font-semibold text-indigo-600 hover:underline"
                      >
                        #{a.conversation_id}
                      </button>
                    </td>
                  </tr>
                ))}
                {(summary.recent_alerts || []).length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-3 py-8 text-center text-slate-400">
                      No privacy alerts found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
