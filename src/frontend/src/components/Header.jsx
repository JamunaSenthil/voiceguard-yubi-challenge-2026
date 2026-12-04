import React from 'react';
import { Menu, RefreshCw } from 'lucide-react';
import { NAV_ITEMS } from './Sidebar';

export default function Header({
  activePage,
  trafficScope,
  onChangeTrafficScope,
  onOpenMobile,
  onRefresh,
  loading,
}) {
  const current = NAV_ITEMS.find((i) => i.id === activePage);
  const showScopeSelector = ['overview', 'explorer', 'reports', 'privacy'].includes(activePage);

  return (
    <header className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white/95 px-4 py-3 backdrop-blur-xs lg:px-6">
      <div className="flex items-center gap-3">
        <button
          onClick={onOpenMobile}
          className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-4 w-4" />
        </button>
        <div>
          <h1 className="text-base font-bold text-slate-900 sm:text-lg">
            {current?.label || 'Safety Platform'}
          </h1>
          <p className="text-xs text-slate-500">
            Continuous Voice-Agent Compliance, PII Protection &amp; Invariant Verification
          </p>
        </div>
      </div>

      <div className="flex items-center gap-2.5">
        {showScopeSelector && (
          <div className="flex items-center rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs">
            {[
              { value: 'production', label: 'Production Traffic' },
              { value: 'simulation', label: 'Simulated Traffic' },
              { value: 'all', label: 'Combined' },
            ].map((opt) => (
              <button
                key={opt.value}
                onClick={() => onChangeTrafficScope(opt.value)}
                className={`rounded-md px-2.5 py-1 font-medium transition ${
                  trafficScope === opt.value
                    ? 'bg-white text-indigo-700 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        )}

        {onRefresh && (
          <button
            onClick={onRefresh}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        )}
      </div>
    </header>
  );
}
