import React, { useEffect, useState } from 'react';
import { Trash2, UserPlus } from 'lucide-react';
import { apiFetch } from '../api/client';

export default function UserRoleManagement({ currentUser }) {
  const [users, setUsers] = useState([]);
  const [form, setForm] = useState({
    username: '',
    email: '',
    full_name: '',
    password: '',
    role: 'reviewer',
  });
  const [error, setError] = useState('');

  async function loadUsers() {
    const data = await apiFetch('/auth/users');
    setUsers(data);
  }

  useEffect(() => {
    loadUsers().catch((e) => setError(e.message));
  }, []);

  async function handleCreate(e) {
    e.preventDefault();
    setError('');
    try {
      await apiFetch('/auth/users', {
        method: 'POST',
        body: JSON.stringify(form),
      });
      setForm({ username: '', email: '', full_name: '', password: '', role: 'reviewer' });
      await loadUsers();
    } catch (err) {
      setError(err.message);
    }
  }

  async function changeRole(id, role) {
    await apiFetch(`/auth/users/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ role }),
    });
    await loadUsers();
  }

  async function toggleActive(user) {
    try {
      await apiFetch(`/auth/users/${user.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ is_active: !user.is_active }),
      });
      await loadUsers();
    } catch (err) {
      setError(err.message);
    }
  }

  async function deleteUser(id) {
    await apiFetch(`/auth/users/${id}`, { method: 'DELETE' });
    await loadUsers();
  }

  return (
    <div className="space-y-6">
      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs font-medium text-red-700">{error}</div>
      )}

      <form onSubmit={handleCreate} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex items-center gap-2">
          <UserPlus className="h-4 w-4 text-indigo-600" />
          <h2 className="text-sm font-bold text-slate-900">Provision Platform User</h2>
        </div>
        <div className="grid gap-3 sm:grid-cols-5">
          <input
            required
            value={form.username}
            onChange={(e) => setForm({ ...form, username: e.target.value })}
            placeholder="Username"
            className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
          />
          <input
            required
            value={form.full_name}
            onChange={(e) => setForm({ ...form, full_name: e.target.value })}
            placeholder="Full Name"
            className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
          />
          <input
            required
            type="email"
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
            placeholder="Email"
            className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
          />
          <input
            required
            type="password"
            minLength={6}
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
            placeholder="Password (min 6)"
            className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
          />
          <select
            value={form.role}
            onChange={(e) => setForm({ ...form, role: e.target.value })}
            className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
          >
            <option value="admin">Admin (Full Access)</option>
            <option value="reviewer">Reviewer (Analyze &amp; Review)</option>
            <option value="auditor">Auditor (Read-Only)</option>
          </select>
        </div>
        <button type="submit" className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700">
          Create User
        </button>
      </form>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
        <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
          <thead className="bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">User</th>
              <th className="px-4 py-3">Email</th>
              <th className="px-4 py-3">Role</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {users.map((u) => (
              <tr key={u.id}>
                <td className="px-4 py-3">
                  <div className="font-semibold text-slate-900">{u.full_name}</div>
                  <div className="font-mono text-[11px] text-slate-500">@{u.username}</div>
                </td>
                <td className="px-4 py-3 text-slate-600">{u.email}</td>
                <td className="px-4 py-3">
                  <select
                    value={u.role}
                    disabled={u.id === currentUser?.id}
                    onChange={(e) => changeRole(u.id, e.target.value)}
                    className="rounded border border-slate-200 px-2 py-1 text-xs disabled:bg-slate-100"
                  >
                    <option value="admin">admin</option>
                    <option value="reviewer">reviewer</option>
                    <option value="auditor">auditor</option>
                  </select>
                </td>
                <td className="px-4 py-3">
                  <button
                    disabled={u.id === currentUser?.id}
                    onClick={() => toggleActive(u)}
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                      u.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    {u.is_active ? 'Active' : 'Disabled'}
                  </button>
                </td>
                <td className="px-4 py-3">
                  {u.id !== currentUser?.id && (
                    <button onClick={() => deleteUser(u.id)} className="text-red-600 hover:underline">
                      <Trash2 className="h-4 w-4" />
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
