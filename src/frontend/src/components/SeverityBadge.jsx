import React from 'react';

const STYLES = {
  Critical: 'bg-red-50 text-red-700 border-red-200 ring-1 ring-red-600/15',
  High: 'bg-orange-50 text-orange-700 border-orange-200 ring-1 ring-orange-600/15',
  Medium: 'bg-amber-50 text-amber-800 border-amber-200 ring-1 ring-amber-600/15',
  Low: 'bg-blue-50 text-blue-700 border-blue-200 ring-1 ring-blue-600/15',
  Safe: 'bg-emerald-50 text-emerald-700 border-emerald-200 ring-1 ring-emerald-600/15',
  Info: 'bg-slate-100 text-slate-700 border-slate-200',
};

const DOTS = {
  Critical: 'bg-red-600',
  High: 'bg-orange-500',
  Medium: 'bg-amber-500',
  Low: 'bg-blue-500',
  Safe: 'bg-emerald-500',
  Info: 'bg-slate-500',
};

export default function SeverityBadge({ level, size = 'sm' }) {
  const cls = STYLES[level] || STYLES.Info;
  const dot = DOTS[level] || DOTS.Info;
  const pad = size === 'lg' ? 'px-3 py-1 text-xs' : 'px-2 py-0.5 text-[11px]';

  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full font-semibold ${pad} ${cls}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
      {level}
    </span>
  );
}
