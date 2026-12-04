import React from 'react';
import {
  Activity,
  AlertTriangle,
  FileCheck2,
  Gauge,
  LayoutDashboard,
  Lock,
  LogOut,
  MessageSquareText,
  Scale,
  Settings,
  ShieldAlert,
  UploadCloud,
  Users,
} from 'lucide-react';

export const NAV_ITEMS = [
  { id: 'overview', label: 'Overview Dashboard', icon: LayoutDashboard },
  { id: 'upload', label: 'Upload & Analyze Calls', icon: UploadCloud },
  { id: 'explorer', label: 'Conversation Explorer', icon: MessageSquareText },
  { id: 'reports', label: 'Violation Reports', icon: AlertTriangle },
  { id: 'invariants', label: 'Invariant Rules', icon: Scale },
  { id: 'privacy', label: 'Privacy & Security', icon: Lock },
  { id: 'performance', label: 'Performance & Load Testing', icon: Gauge },
  { id: 'audit', label: 'Audit Logs', icon: FileCheck2 },
  { id: 'users', label: 'User & Role Management', icon: Users, roles: ['admin'] },
  { id: 'settings', label: 'System Settings', icon: Settings },
];

export default function Sidebar({ activePage, onSelectPage, user, onLogout, openMobile, onCloseMobile }) {
  const visibleItems = NAV_ITEMS.filter((item) => !item.roles || item.roles.includes(user?.role));

  return (
    <>
      {openMobile && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/50 lg:hidden"
          onClick={onCloseMobile}
        />
      )}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col bg-slate-900 text-slate-200 transition-transform lg:static lg:translate-x-0 ${
          openMobile ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex items-center gap-3 border-b border-slate-800 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm">
            <ShieldAlert className="h-5 w-5" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-tight text-white">VoiceGuard AI</div>
            <div className="text-[11px] font-medium text-slate-400">Safety &amp; Invariant Engine</div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {visibleItems.map((item) => {
            const Icon = item.icon;
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                onClick={() => {
                  onSelectPage(item.id);
                  onCloseMobile();
                }}
                className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm font-medium transition ${
                  active
                    ? 'bg-indigo-600 text-white shadow-xs'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-4">
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <div className="truncate text-xs font-semibold text-white">{user?.full_name || user?.username}</div>
              <div className="mt-0.5 flex items-center gap-1.5 text-[11px] text-slate-400">
                <Activity className="h-3 w-3 text-emerald-400" />
                <span className="uppercase">{user?.role}</span>
              </div>
            </div>
            {onLogout && (
              <button
                onClick={onLogout}
                title="Sign out"
                className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white"
              >
                <LogOut className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      </aside>
    </>
  );
}
