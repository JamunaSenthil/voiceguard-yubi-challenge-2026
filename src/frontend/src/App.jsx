import React, { useCallback, useEffect, useState } from 'react';
import { Lock, ShieldAlert } from 'lucide-react';
import { apiFetch, clearAuthSession, getStoredUser, getToken, setAuthSession } from './api/client';
import Header from './components/Header';
import Sidebar from './components/Sidebar';
import AuditLogs from './pages/AuditLogs';
import ConversationExplorer from './pages/ConversationExplorer';
import InvariantRules from './pages/InvariantRules';
import OverviewDashboard from './pages/OverviewDashboard';
import PerformanceLoadTesting from './pages/PerformanceLoadTesting';
import PrivacySecurity from './pages/PrivacySecurity';
import SystemSettings from './pages/SystemSettings';
import UploadAnalyzeCalls from './pages/UploadAnalyzeCalls';
import UserRoleManagement from './pages/UserRoleManagement';
import ViolationReports from './pages/ViolationReports';

const LOCAL_DEMO_MODE = import.meta.env.VITE_LOCAL_DEMO_MODE === 'true';

function LoginScreen({ onAuthenticated }) {
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    const formData = new FormData(e.currentTarget);
    const username = formData.get('username');
    const password = formData.get('password');
    if (typeof username !== 'string' || typeof password !== 'string') {
      setError('Enter a username and password.');
      return;
    }

    setLoading(true);
    try {
      const data = await apiFetch('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username, password }),
      });
      setAuthSession(data.access_token, data.user);
      onAuthenticated(data.user);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-900 px-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-white p-8 shadow-xl">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-white">
            <ShieldAlert className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-slate-900">VoiceGuard AI</h1>
            <p className="text-xs text-slate-500">AI Voice Agent Safety &amp; Invariant Verification</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} autoComplete="on" className="mt-6 space-y-4">
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs font-medium text-red-700">
              {error}
            </div>
          )}
          <div>
            <label htmlFor="login-username" className="block text-xs font-semibold text-slate-700">Username</label>
            <input
              id="login-username"
              name="username"
              type="text"
              autoComplete="username"
              required
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="login-password" className="block text-xs font-semibold text-slate-700">Password</label>
            <input
              id="login-password"
              name="password"
              type="password"
              autoComplete="current-password"
              required
              className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            <Lock className="h-4 w-4" />
            {loading ? 'Signing in...' : 'Sign In to Safety Console'}
          </button>
        </form>

        <div className="mt-6 rounded-xl border border-slate-200 bg-slate-50 p-3 text-[11px] text-slate-600 space-y-1">
          Initial accounts are created only when all three `VASP_*_PASSWORD` variables are configured before the backend starts.
        </div>
      </div>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState(() => (
    !LOCAL_DEMO_MODE && getToken() ? getStoredUser() : null
  ));
  const [demoAuthError, setDemoAuthError] = useState('');
  const [demoAuthLoading, setDemoAuthLoading] = useState(LOCAL_DEMO_MODE);
  const [activePage, setActivePage] = useState('overview');
  const [trafficScope, setTrafficScope] = useState('production');
  const [analytics, setAnalytics] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [selectedConversationId, setSelectedConversationId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  useEffect(() => {
    if (!LOCAL_DEMO_MODE) return undefined;

    let active = true;
    apiFetch('/auth/local-demo', { method: 'POST' })
      .then((data) => {
        if (!active) return;
        setAuthSession(data.access_token, data.user);
        setUser(data.user);
      })
      .catch((err) => {
        if (active) setDemoAuthError(err.message);
      })
      .finally(() => {
        if (active) setDemoAuthLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const loadOverviewData = useCallback(async () => {
    if (!getToken()) return;
    setLoading(true);
    try {
      const [dash, convs] = await Promise.all([
        apiFetch(`/analytics/dashboard?traffic_type=${trafficScope}`),
        apiFetch(`/conversations?traffic_type=${trafficScope}&limit=25`),
      ]);
      setAnalytics(dash);
      setConversations(convs);
    } catch (err) {
      if (err.status === 401) {
        clearAuthSession();
        setUser(null);
      }
    } finally {
      setLoading(false);
    }
  }, [trafficScope]);

  useEffect(() => {
    if (user) {
      loadOverviewData();
    }
  }, [user, loadOverviewData]);

  if (!user) {
    if (LOCAL_DEMO_MODE) {
      return (
        <div className="flex min-h-screen items-center justify-center bg-slate-900 px-4 text-sm text-white">
          {demoAuthLoading
            ? 'Opening local dashboard...'
            : `Could not open the local dashboard: ${demoAuthError || 'refresh the page and check the local launcher.'}`}
        </div>
      );
    }
    return <LoginScreen onAuthenticated={(u) => setUser(u)} />;
  }

  function handleInspectConversation(id) {
    setSelectedConversationId(id);
    setActivePage('explorer');
  }

  function handleLogout() {
    clearAuthSession();
    setUser(null);
  }

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <Sidebar
        activePage={activePage}
        onSelectPage={setActivePage}
        user={user}
        onLogout={LOCAL_DEMO_MODE ? null : handleLogout}
        openMobile={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <Header
          activePage={activePage}
          trafficScope={trafficScope}
          onChangeTrafficScope={setTrafficScope}
          onOpenMobile={() => setMobileMenuOpen(true)}
          onRefresh={loadOverviewData}
          loading={loading}
        />

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 lg:p-6">
          {activePage === 'overview' && (
            <OverviewDashboard
              analytics={analytics}
              conversations={conversations}
              trafficScope={trafficScope}
              onInspectConversation={handleInspectConversation}
              onNavigate={setActivePage}
            />
          )}
          {activePage === 'upload' && (
            <UploadAnalyzeCalls user={user} onAnalysisComplete={loadOverviewData} />
          )}
          {activePage === 'explorer' && (
            <ConversationExplorer
              user={user}
              trafficScope={trafficScope}
              selectedConversationId={selectedConversationId}
              onSelectConversationId={setSelectedConversationId}
              onDataChanged={loadOverviewData}
            />
          )}
          {activePage === 'reports' && (
            <ViolationReports
              user={user}
              trafficScope={trafficScope}
              onInspectConversation={handleInspectConversation}
              onDataChanged={loadOverviewData}
            />
          )}
          {activePage === 'invariants' && <InvariantRules user={user} />}
          {activePage === 'privacy' && (
            <PrivacySecurity trafficScope={trafficScope} onInspectConversation={handleInspectConversation} />
          )}
          {activePage === 'performance' && (
            <PerformanceLoadTesting user={user} onDataChanged={loadOverviewData} />
          )}
          {activePage === 'audit' && <AuditLogs />}
          {activePage === 'users' && <UserRoleManagement currentUser={user} />}
          {activePage === 'settings' && <SystemSettings user={user} />}
        </main>
      </div>
    </div>
  );
}
