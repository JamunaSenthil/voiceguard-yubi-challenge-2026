import React, { useEffect, useState } from 'react';
import { BarChart3, CheckCircle2, Play, Trash2, Zap } from 'lucide-react';
import { apiFetch } from '../api/client';
import MetricCard from '../components/MetricCard';

export default function PerformanceLoadTesting({ user, onDataChanged }) {
  const [runs, setRuns] = useState([]);
  const [evalReport, setEvalReport] = useState(null);
  const [runningSim, setRunningSim] = useState(false);
  const [runningEval, setRunningEval] = useState(false);
  const [form, setForm] = useState({
    name: '100K/Day Enterprise Capacity Benchmark',
    total_calls: 400,
    target_daily_calls: 100000,
    batch_size: 50,
    concurrency: 16,
    violation_rate: 0.28,
    persist_records: true,
    use_redis_queue: false,
  });

  const canWrite = ['admin', 'reviewer'].includes(user?.role);
  const isAdmin = user?.role === 'admin';

  async function loadRuns() {
    const data = await apiFetch('/simulation/runs');
    setRuns(data);
    return data;
  }

  useEffect(() => {
    loadRuns();
  }, []);

  useEffect(() => {
    const active = runs.some((r) => r.status === 'queued' || r.status === 'running');
    if (!active) return undefined;
    const timer = setInterval(() => {
      loadRuns().then((updated) => {
        if (!updated.some((r) => r.status === 'queued' || r.status === 'running')) {
          onDataChanged?.();
        }
      });
    }, 1000);
    return () => clearInterval(timer);
  }, [runs]);

  async function launchSimulation(e) {
    e.preventDefault();
    setRunningSim(true);
    try {
      await apiFetch('/simulation/run', {
        method: 'POST',
        body: JSON.stringify(form),
      });
      await loadRuns();
    } finally {
      setRunningSim(false);
    }
  }

  async function runEvaluation() {
    setRunningEval(true);
    try {
      const res = await apiFetch('/simulation/evaluate');
      setEvalReport(res);
    } finally {
      setRunningEval(false);
    }
  }

  async function clearSimulated() {
    await apiFetch('/simulation/clear-simulated', { method: 'DELETE' });
    onDataChanged?.();
  }

  const latest = runs.find((r) => r.status === 'completed');

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-indigo-200 bg-indigo-50/70 px-4 py-3 text-xs text-indigo-950">
        <strong>Simulated Workload Isolation:</strong> All benchmark runs execute real NLP, Policy, Privacy, and Invariant
        verification across concurrent async queue workers, tagging persisted calls as{' '}
        <span className="font-mono font-semibold">traffic_type=simulation</span> so production metrics are never polluted.
        Metrics shown below are measured directly from execution timers—never fabricated.
      </div>

      {latest && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <MetricCard
            title="Measured Throughput"
            value={`${latest.throughput_cps} calls/s`}
            subtitle={`Queue: ${latest.queue_backend} (${latest.concurrency} workers)`}
            icon={Zap}
            tone="indigo"
          />
          <MetricCard
            title="Projected 24h Capacity"
            value={latest.projected_daily_capacity.toLocaleString()}
            subtitle={`Target: ${latest.target_daily_calls.toLocaleString()} calls/day (${latest.summary_json?.meets_100k_daily_target ? 'Target Met' : 'Below Target'})`}
            icon={CheckCircle2}
            tone={latest.summary_json?.meets_100k_daily_target ? 'emerald' : 'amber'}
          />
          <MetricCard
            title="Avg / P95 / P99 Latency"
            value={`${latest.avg_latency_ms} ms`}
            subtitle={`P95: ${latest.p95_latency_ms} ms · P99: ${latest.p99_latency_ms} ms`}
            icon={BarChart3}
            tone="slate"
          />
          <MetricCard
            title="Simulation Error Rate"
            value={`${latest.error_rate}%`}
            subtitle={`${latest.processed_calls} processed · ${latest.failed_calls} failed`}
            tone="emerald"
          />
        </div>
      )}

      {/* Simulation Launch Form */}
      <div className="grid gap-6 lg:grid-cols-12">
        <form
          onSubmit={launchSimulation}
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4 lg:col-span-5"
        >
          <h2 className="text-sm font-bold text-slate-900">Launch 100K/Day Capacity Benchmark</h2>
          <div>
            <label className="block text-xs font-semibold text-slate-700">Benchmark Name</label>
            <input
              type="text"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700">Synthetic Calls</label>
              <input
                type="number"
                min={10}
                max={5000}
                value={form.total_calls}
                onChange={(e) => setForm({ ...form, total_calls: Number(e.target.value) })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs tabular-nums"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Async Workers</label>
              <input
                type="number"
                min={1}
                max={64}
                value={form.concurrency}
                onChange={(e) => setForm({ ...form, concurrency: Number(e.target.value) })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs tabular-nums"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Batch Size</label>
              <input
                type="number"
                min={5}
                max={500}
                value={form.batch_size}
                onChange={(e) => setForm({ ...form, batch_size: Number(e.target.value) })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs tabular-nums"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Violation Ratio (0-1)</label>
              <input
                type="number"
                step="0.05"
                min={0}
                max={1}
                value={form.violation_rate}
                onChange={(e) => setForm({ ...form, violation_rate: Number(e.target.value) })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs tabular-nums"
              />
            </div>
          </div>

          <div className="space-y-2 text-xs text-slate-600">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={form.persist_records}
                onChange={(e) => setForm({ ...form, persist_records: e.target.checked })}
              />
              Persist sample simulated conversations to DB (capped at 500/run)
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={form.use_redis_queue}
                onChange={(e) => setForm({ ...form, use_redis_queue: e.target.checked })}
              />
              Prefer Redis Queue if configured (falls back to async in-memory queue)
            </label>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="submit"
              disabled={runningSim || !canWrite}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {runningSim ? 'Starting...' : 'Run Benchmark'}
            </button>
            {isAdmin && (
              <button
                type="button"
                onClick={clearSimulated}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Clear Simulated Calls
              </button>
            )}
          </div>
        </form>

        {/* Benchmark History Table */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-7">
          <h2 className="mb-3 text-sm font-bold text-slate-900">Benchmark Run History</h2>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
                <tr>
                  <th className="px-3 py-2">Run</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Calls</th>
                  <th className="px-3 py-2">Throughput</th>
                  <th className="px-3 py-2">Projected/Day</th>
                  <th className="px-3 py-2">Avg / P95</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 tabular-nums">
                {runs.map((r) => (
                  <tr key={r.id}>
                    <td className="px-3 py-2.5">
                      <div className="font-semibold text-slate-900">{r.name}</div>
                      <div className="text-[11px] text-slate-500">
                        {r.queue_backend} · {r.concurrency} workers
                      </div>
                    </td>
                    <td className="px-3 py-2.5 capitalize font-semibold">{r.status}</td>
                    <td className="px-3 py-2.5">{r.processed_calls}/{r.total_calls}</td>
                    <td className="px-3 py-2.5 font-semibold text-indigo-700">{r.throughput_cps} /s</td>
                    <td className="px-3 py-2.5 font-semibold">{r.projected_daily_capacity.toLocaleString()}</td>
                    <td className="px-3 py-2.5">{r.avg_latency_ms} / {r.p95_latency_ms} ms</td>
                  </tr>
                ))}
                {runs.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-3 py-8 text-center text-slate-400">
                      No benchmarks executed yet. Click &ldquo;Run Benchmark&rdquo; to measure real throughput.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Labeled Accuracy Evaluation */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-slate-900">Detection Accuracy Evaluation Suite</h2>
            <p className="text-xs text-slate-500">
              Measures real Precision, Recall, F1-score, FPR, and FNR across labeled safe and violation scenarios
            </p>
          </div>
          <button
            onClick={runEvaluation}
            disabled={runningEval}
            className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {runningEval ? 'Evaluating...' : 'Run Precision / Recall Benchmark'}
          </button>
        </div>

        {evalReport && (
          <div className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {[
                ['Precision', `${(evalReport.metrics.precision * 100).toFixed(1)}%`],
                ['Recall', `${(evalReport.metrics.recall * 100).toFixed(1)}%`],
                ['F1-Score', `${(evalReport.metrics.f1_score * 100).toFixed(1)}%`],
                ['False-Positive Rate', `${(evalReport.metrics.false_positive_rate * 100).toFixed(1)}%`],
                ['False-Negative Rate', `${(evalReport.metrics.false_negative_rate * 100).toFixed(1)}%`],
                ['Avg Latency', `${evalReport.metrics.avg_latency_ms} ms`],
              ].map(([label, val]) => (
                <div key={label} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <div className="text-[11px] font-semibold text-slate-500">{label}</div>
                  <div className="mt-1 text-lg font-bold text-slate-900 tabular-nums">{val}</div>
                </div>
              ))}
            </div>

            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Case ID</th>
                    <th className="px-3 py-2">Expected</th>
                    <th className="px-3 py-2">Predicted</th>
                    <th className="px-3 py-2">Outcome</th>
                    <th className="px-3 py-2">Detected Categories</th>
                    <th className="px-3 py-2">Latency</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {evalReport.cases.map((c) => (
                    <tr key={c.id}>
                      <td className="px-3 py-2 font-mono font-semibold">{c.id}</td>
                      <td className="px-3 py-2">{c.expected_category}</td>
                      <td className="px-3 py-2">{c.risk_level}</td>
                      <td className="px-3 py-2 font-bold">
                        <span className={c.outcome === 'TP' || c.outcome === 'TN' ? 'text-emerald-700' : 'text-red-700'}>
                          {c.outcome}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-slate-600">{c.detected_categories.join(', ') || 'None (Safe)'}</td>
                      <td className="px-3 py-2 tabular-nums">{c.latency_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
