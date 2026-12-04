import React from 'react';
import {
  Activity,
  AlertOctagon,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Lock,
  PhoneCall,
  Zap,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import MetricCard from '../components/MetricCard';
import SeverityBadge from '../components/SeverityBadge';

const SEVERITY_COLORS = {
  Critical: '#dc2626',
  High: '#ea580c',
  Medium: '#d97706',
  Low: '#2563eb',
};

export default function OverviewDashboard({
  analytics,
  conversations,
  trafficScope,
  onInspectConversation,
  onNavigate,
}) {
  if (!analytics) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
        Loading live analytics from database...
      </div>
    );
  }

  const { kpis, traffic_breakdown, latest_simulation_benchmark, daily_trends, category_distribution, severity_distribution } = analytics;
  const nonZeroSeverities = (severity_distribution || []).filter((s) => s.count > 0);

  return (
    <div className="space-y-6">
      {trafficScope !== 'production' && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          <div>
            <strong>Traffic Scope Notice:</strong> Currently viewing{' '}
            <span className="font-semibold uppercase">{trafficScope}</span> records (Production:{' '}
            {traffic_breakdown.production_calls}, Simulated: {traffic_breakdown.simulation_calls}).
            Simulated workloads are strictly separated from production compliance metrics.
          </div>
          <button
            onClick={() => onNavigate('performance')}
            className="font-semibold text-amber-900 underline hover:text-amber-700"
          >
            Open Performance Simulator
          </button>
        </div>
      )}

      {/* KPI Row */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          title="Total Calls Processed"
          value={kpis.total_calls_processed.toLocaleString()}
          subtitle={`${kpis.compliant_calls} compliant · Prod: ${traffic_breakdown.production_calls} / Sim: ${traffic_breakdown.simulation_calls}`}
          icon={PhoneCall}
          tone="indigo"
        />
        <MetricCard
          title="Compliance Percentage"
          value={`${kpis.compliance_percentage}%`}
          subtitle="Calculated strictly from processed conversations"
          icon={CheckCircle2}
          tone="emerald"
        />
        <MetricCard
          title="Total Violations Detected"
          value={kpis.total_violations_detected.toLocaleString()}
          subtitle={`${kpis.pii_exposures} privacy / PII exposures flagged`}
          icon={AlertTriangle}
          tone="amber"
        />
        <MetricCard
          title="Critical & High Risk"
          value={kpis.critical_and_high_violations.toLocaleString()}
          subtitle={`${kpis.critical_violations} Critical · ${kpis.high_violations} High severity`}
          icon={AlertOctagon}
          tone="red"
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          title="Avg Processing Latency"
          value={`${kpis.avg_processing_latency_ms} ms`}
          subtitle={`P95 latency: ${kpis.p95_processing_latency_ms} ms`}
          icon={Clock}
          tone="slate"
        />
        <MetricCard
          title="Pipeline Throughput"
          value={`${kpis.estimated_single_worker_cps} /s`}
          subtitle={
            latest_simulation_benchmark
              ? `Last 100k benchmark: ${latest_simulation_benchmark.throughput_cps} calls/s`
              : 'Single-worker baseline rate'
          }
          icon={Zap}
          tone="indigo"
        />
        <MetricCard
          title="False-Positive Rate"
          value={`${kpis.false_positive_rate_pct}%`}
          subtitle={`${kpis.false_positive_count} FP across ${kpis.reviewed_violations_count} reviewed alerts`}
          icon={Activity}
          tone="emerald"
        />
        <MetricCard
          title="Privacy & PII Alerts"
          value={kpis.pii_exposures.toLocaleString()}
          subtitle="Credentials, SSNs, PANs & bank accounts"
          icon={Lock}
          tone="red"
        />
      </div>

      {/* Charts */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Daily Call Volume &amp; Violation Trends</h2>
              <p className="text-xs text-slate-500">Aggregated from stored call verification records</p>
            </div>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={daily_trends || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} />
                <YAxis tick={{ fontSize: 11, fill: '#64748b' }} allowDecimals={false} />
                <Tooltip />
                <Area type="monotone" dataKey="calls" name="Calls" stroke="#4f46e5" fill="#e0e7ff" strokeWidth={2} />
                <Area type="monotone" dataKey="violations" name="Violations" stroke="#dc2626" fill="#fee2e2" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-sm font-bold text-slate-900">Severity Distribution</h2>
          <p className="mb-4 text-xs text-slate-500">Deduplicated active alerts by severity</p>
          <div className="h-52">
            {nonZeroSeverities.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-slate-400">
                No violations in selected scope
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={nonZeroSeverities}
                    dataKey="count"
                    nameKey="severity"
                    innerRadius={48}
                    outerRadius={78}
                    paddingAngle={3}
                  >
                    {nonZeroSeverities.map((entry) => (
                      <Cell key={entry.severity} fill={SEVERITY_COLORS[entry.severity] || '#64748b'} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            )}
          </div>
          <div className="mt-2 grid grid-cols-2 gap-2 text-xs">
            {(severity_distribution || []).map((s) => (
              <div key={s.severity} className="flex items-center justify-between rounded-md bg-slate-50 px-2.5 py-1">
                <span className="font-medium text-slate-700">{s.severity}</span>
                <span className="font-bold text-slate-900 tabular-nums">{s.count}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Category Distribution & Recent Conversations */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-sm font-bold text-slate-900">Violation Category Distribution</h2>
          <p className="mb-4 text-xs text-slate-500">Policy, Privacy &amp; Invariant categories</p>
          <div className="h-64">
            {(category_distribution || []).length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-slate-400">
                No violation categories recorded
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={category_distribution} layout="vertical" margin={{ left: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" tick={{ fontSize: 11, fill: '#64748b' }} allowDecimals={false} />
                  <YAxis dataKey="category" type="category" width={160} tick={{ fontSize: 11, fill: '#334155' }} />
                  <Tooltip />
                  <Bar dataKey="count" name="Violations" fill="#4f46e5" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Recent Processed Conversations</h2>
              <p className="text-xs text-slate-500">Click any call to view explainable verification evidence</p>
            </div>
            <button
              onClick={() => onNavigate('explorer')}
              className="text-xs font-semibold text-indigo-600 hover:text-indigo-800"
            >
              View All
            </button>
          </div>
          <div className="divide-y divide-slate-100">
            {(conversations || []).slice(0, 6).map((c) => (
              <button
                key={c.id}
                onClick={() => onInspectConversation(c.id)}
                className="flex w-full items-center justify-between gap-3 py-2.5 text-left transition hover:bg-slate-50"
              >
                <div className="min-w-0">
                  <div className="truncate text-sm font-semibold text-slate-900">{c.title}</div>
                  <div className="mt-0.5 flex items-center gap-2 text-xs text-slate-500 tabular-nums">
                    <span className="font-mono">{c.external_call_id}</span>
                    <span>· {c.violation_count} alerts</span>
                    <span>· {c.processing_latency_ms} ms</span>
                  </div>
                </div>
                <SeverityBadge level={c.risk_level} />
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
