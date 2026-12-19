import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  ArrowLeft,
  KeyRound,
  LogOut,
  ShieldAlert,
  ShieldCheck,
  UserPlus,
  Users,
} from 'lucide-react';
import { AuthModal } from '../../components/AuthModal';
import { LanguageTranslatorMenu } from '../../components/LanguageTranslatorMenu';
import { apiFetch, logoutSession } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import { ROLE_DEFAULT_PAGES } from '../../utils/roles';

type AdminTab = 'all' | 'users' | 'audit';

export const AdminDashboardPage: React.FC = () => {
  const qc = useQueryClient();
  const { user, setActivePage, setAuthModalOpen } = useAppStore();
  const [adminTab, setAdminTab] = useState<AdminTab>('all');
  const [newUsername, setNewUsername] = useState('');
  const [newEmail, setNewEmail] = useState('');
  const [newFullName, setNewFullName] = useState('');
  const [newRole, setNewRole] = useState('water_manager');
  const [newDistrict, setNewDistrict] = useState('Nagpur');
  const [newPassword, setNewPassword] = useState('');
  const [adminMsg, setAdminMsg] = useState<string | null>(null);
  const [adminErr, setAdminErr] = useState<string | null>(null);

  const canListUsers = Boolean(user && (user.role === 'policymaker' || user.role === 'water_manager'));
  const isAdmin = user?.role === 'policymaker';

  const { data: health } = useQuery({
    queryKey: ['system-health'],
    queryFn: async () => {
      const r = await fetch('/health');
      return r.json();
    },
  });
  const { data: usersList } = useQuery({
    queryKey: ['admin-users', user?.id],
    queryFn: () => apiFetch('/auth/users'),
    enabled: canListUsers,
  });
  const { data: auditLogs } = useQuery({
    queryKey: ['audit-logs', user?.id],
    queryFn: () => apiFetch('/auth/audit-logs?limit=50'),
    enabled: Boolean(user && user.role !== 'field_officer'),
  });

  const createUserMut = useMutation({
    mutationFn: () =>
      apiFetch('/auth/users', {
        method: 'POST',
        body: JSON.stringify({
          username: newUsername,
          email: newEmail,
          full_name: newFullName,
          role: newRole,
          district: newDistrict,
          password: newPassword,
          preferred_language: 'en',
        }),
      }),
    onSuccess: (u) => {
      setAdminErr(null);
      setAdminMsg(`Provisioned active account @${u.username} (${u.role}).`);
      setNewUsername('');
      setNewEmail('');
      setNewFullName('');
      setNewPassword('');
      qc.invalidateQueries({ queryKey: ['admin-users'] });
      qc.invalidateQueries({ queryKey: ['audit-logs'] });
    },
    onError: (e: any) => setAdminErr(e.message || 'User creation failed'),
  });

  const statusToggleMut = useMutation({
    mutationFn: ({ id, is_active }: { id: string; is_active: boolean }) =>
      apiFetch(`/auth/users/${id}/status`, { method: 'PATCH', body: JSON.stringify({ is_active }) }),
    onSuccess: (u) => {
      setAdminErr(null);
      setAdminMsg(`Account @${u.username} is now ${u.is_active ? 'ACTIVE' : 'DEACTIVATED'}.`);
      qc.invalidateQueries({ queryKey: ['admin-users'] });
      qc.invalidateQueries({ queryKey: ['audit-logs'] });
    },
    onError: (e: any) => setAdminErr(e.message || 'Status update failed'),
  });

  const exitAdmin = () => {
    const fallback = user ? ROLE_DEFAULT_PAGES[user.role] ?? 'jalrakshak-overview' : 'jalrakshak-overview';
    setActivePage(fallback);
  };

  return (
    <div className="min-h-screen p-2 sm:p-3.5 bg-gradient-to-br from-[#8B5CF6]/45 via-[#EC4899]/35 to-[#F97316]/45">
      <div className="min-h-[calc(100vh-1.75rem)] flex flex-col rounded-[26px] bg-gradient-to-b from-[#FFFCFD] via-[#FDF2F5] to-[#FEF5F2] border border-white/80 shadow-[0_24px_80px_-20px_rgba(17,17,22,0.16)] overflow-x-clip">
        {/* Standalone Admin Console Header */}
        <header className="sticky top-0 z-30 rounded-t-[26px] bg-white/90 backdrop-blur-xl border-b border-[#ECE2E7]/80 px-4 sm:px-8 shrink-0">
          <div className="max-w-[1440px] mx-auto h-14 flex items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="h-9 w-9 rounded-2xl bg-[#0E0E12] text-white flex items-center justify-center shadow-[0_6px_18px_-4px_rgba(14,14,18,0.45)]">
                <Users className="h-4 w-4 text-[#F472B6]" />
              </div>
              <div className="leading-tight">
                <div className="text-sm font-bold tracking-tight text-[#111116]">AquaSafe · Admin Dashboard</div>
                <div className="text-[10px] font-medium text-[#6B6670]">
                  Dedicated System Administration, Provisioning &amp; RBAC Audit Console
                </div>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <LanguageTranslatorMenu />
              <button
                type="button"
                onClick={exitAdmin}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold border border-[#ECE2E7] bg-white text-[#111116] hover:border-[#8B5CF6]/50 transition"
              >
                <ArrowLeft className="h-3.5 w-3.5 text-[#8B5CF6]" />
                <span>Back to Workspace</span>
              </button>
              {user && (
                <div className="flex items-center gap-2 ps-2 border-s border-[#ECE2E7]">
                  <div className="text-end leading-tight hidden md:block max-w-[180px]">
                    <div className="text-xs font-semibold text-[#111116] truncate">
                      {user.full_name.split('(')[0].trim()}
                    </div>
                    <div className="text-[10px] uppercase tracking-wider font-bold livo-gradient-text truncate">
                      {user.role.replace('_', ' ')}
                    </div>
                  </div>
                  <button
                    onClick={() => setAuthModalOpen(true)}
                    className="h-8 w-8 rounded-full border border-[#ECE2E7] bg-white hover:border-[#8B5CF6]/45 text-[#111116] flex items-center justify-center transition-colors shadow-2xs"
                    title="Session & Password"
                  >
                    <KeyRound className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={logoutSession}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border border-[#FECDD3] bg-[#FFF1F2] text-xs font-semibold text-[#BE123C] hover:bg-[#FFE4E6] transition-colors"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    <span className="hidden sm:inline">Sign Out</span>
                  </button>
                </div>
              )}
            </div>
          </div>

          {/* Dedicated Admin Sub-Navigation Strip */}
          <nav className="flex flex-wrap items-center gap-1.5 max-w-[1440px] mx-auto py-2 border-t border-[#F3EAEE]/90">
            {[
              { id: 'all' as AdminTab, label: 'All Controls', icon: Activity },
              { id: 'users' as AdminTab, label: 'Users & Provisioning', icon: Users },
              { id: 'audit' as AdminTab, label: 'Security Audit Log', icon: ShieldAlert },
            ].map((item) => {
              const Icon = item.icon;
              const active = adminTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setAdminTab(item.id)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs whitespace-nowrap transition-all ${
                    active
                      ? 'bg-[#0E0E12] text-white font-semibold shadow-sm'
                      : 'text-[#524E57] hover:text-[#111116] hover:bg-[#FDF7F9] font-medium'
                  }`}
                >
                  <Icon className={`h-3.5 w-3.5 ${active ? 'text-[#F472B6]' : 'text-[#8C858E]'}`} />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </header>

        {/* Main Admin Content */}
        <main className="flex-1 w-full">
          <div className="max-w-[1440px] mx-auto px-4 sm:px-8 py-6 space-y-5">
            {adminMsg && (
              <div className="p-3 rounded-xl bg-teal-50 border border-teal-200 text-xs text-teal-900">{adminMsg}</div>
            )}
            {adminErr && (
              <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">{adminErr}</div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
              <div className="bg-white border border-slate-200 rounded-xl p-4">
                <div className="text-slate-500">Backend Engine</div>
                <div className="text-base font-semibold text-teal-700 mt-1 flex items-center gap-1.5">
                  <ShieldCheck className="h-4 w-4" /> {health?.status?.toUpperCase() || 'CHECKING'} ({health?.database_dialect || '—'})
                </div>
              </div>
              <div className="bg-white border border-slate-200 rounded-xl p-4">
                <div className="text-slate-500">ML Forecast Models Preloaded</div>
                <div className="text-base font-semibold text-[#111116] mt-1">
                  {health?.models_preloaded ? 'YES (7d / 1m / 6m)' : 'NO'}
                </div>
              </div>
              <div className="bg-white border border-slate-200 rounded-xl p-4">
                <div className="text-slate-500">Active Authenticated Role</div>
                <div className="text-base font-semibold text-[#111116] mt-1">
                  {user ? user.role.toUpperCase() : 'UNAUTHENTICATED'}
                </div>
              </div>
            </div>

            {(adminTab === 'all' || adminTab === 'users') && (
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
                <div className="lg:col-span-2 bg-white border border-slate-200 rounded-xl overflow-hidden">
                  <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-[#111116]">
                    Registered Authority &amp; Officer Accounts ({(usersList || []).length})
                  </div>
                  {!canListUsers ? (
                    <div className="p-6 text-xs text-slate-500">
                      Sign in as <strong>Policymaker</strong> or <strong>Water Manager</strong> to inspect and manage registered user accounts.
                    </div>
                  ) : (
                    <div className="overflow-x-auto max-h-96">
                      <table className="w-full text-xs text-left">
                        <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                          <tr>
                            <th className="px-4 py-2">User</th>
                            <th className="px-4 py-2">Role</th>
                            <th className="px-4 py-2">District</th>
                            <th className="px-4 py-2">Status</th>
                            {isAdmin && <th className="px-4 py-2">Control</th>}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {(usersList || []).map((u: any) => (
                            <tr key={u.id}>
                              <td className="px-4 py-2">
                                <div className="font-semibold text-[#111116]">{u.full_name}</div>
                                <div className="text-[11px] text-slate-500">@{u.username} · {u.email}</div>
                              </td>
                              <td className="px-4 py-2 uppercase font-medium text-slate-700">{u.role}</td>
                              <td className="px-4 py-2">{u.district || '—'}</td>
                              <td className="px-4 py-2">
                                <span
                                  className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                                    u.is_active
                                      ? 'bg-teal-50 text-teal-800 border border-teal-200'
                                      : 'bg-red-50 text-red-700 border border-red-200'
                                  }`}
                                >
                                  {u.is_active ? 'ACTIVE' : 'DEACTIVATED'}
                                </span>
                              </td>
                              {isAdmin && (
                                <td className="px-4 py-2">
                                  <button
                                    disabled={u.id === user?.id || statusToggleMut.isPending}
                                    onClick={() => statusToggleMut.mutate({ id: u.id, is_active: !u.is_active })}
                                    className="px-2.5 py-1 rounded border border-slate-300 text-[11px] font-medium hover:bg-slate-50 disabled:opacity-40"
                                  >
                                    {u.is_active ? 'Deactivate' : 'Activate'}
                                  </button>
                                </td>
                              )}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>

                <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-3 text-xs h-fit">
                  <div className="font-semibold text-sm text-[#111116] flex items-center gap-1.5">
                    <UserPlus className="h-4 w-4 text-teal-700" /> Provision User Account
                  </div>
                  {!isAdmin ? (
                    <div className="text-slate-500">
                      Policymaker role required to create or deactivate authority accounts.
                    </div>
                  ) : (
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        createUserMut.mutate();
                      }}
                      className="space-y-2.5"
                    >
                      <input required value={newFullName} onChange={(e) => setNewFullName(e.target.value)} placeholder="Full Name" className="w-full px-2.5 py-1.5 border border-slate-300 rounded" />
                      <input required value={newUsername} onChange={(e) => setNewUsername(e.target.value)} placeholder="Username" className="w-full px-2.5 py-1.5 border border-slate-300 rounded" />
                      <input required type="email" value={newEmail} onChange={(e) => setNewEmail(e.target.value)} placeholder="Official Email" className="w-full px-2.5 py-1.5 border border-slate-300 rounded" />
                      <div className="grid grid-cols-2 gap-2">
                        <select value={newRole} onChange={(e) => setNewRole(e.target.value)} className="px-2 py-1.5 border border-slate-300 rounded bg-white">
                          <option value="water_manager">Water Manager</option>
                          <option value="field_officer">Field Officer</option>
                          <option value="researcher">Researcher</option>
                          <option value="policymaker">Policymaker</option>
                          <option value="drought_detection">Drought Detection</option>
                        </select>
                        <input value={newDistrict} onChange={(e) => setNewDistrict(e.target.value)} placeholder="District" className="px-2.5 py-1.5 border border-slate-300 rounded" />
                      </div>
                      <input required type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} placeholder="Initial Password (8+ chars, A-z, 0-9)" className="w-full px-2.5 py-1.5 border border-slate-300 rounded" />
                      <button disabled={createUserMut.isPending} type="submit" className="w-full py-2 rounded bg-[#0E0E12] text-white font-medium hover:bg-[#27272F]">
                        Create Active Account
                      </button>
                    </form>
                  )}
                </div>
              </div>
            )}

            {(adminTab === 'all' || adminTab === 'audit') && (
              <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-[#111116]">
                  Immutable Governance Audit Logs
                </div>
                {!user || user.role === 'field_officer' ? (
                  <div className="p-6 text-xs text-slate-500">
                    Authenticate as Policymaker, Water Manager, or Researcher to inspect server-side RBAC audit logs.
                  </div>
                ) : (
                  <div className="overflow-x-auto max-h-96">
                    <table className="w-full text-xs text-left">
                      <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                        <tr>
                          <th className="px-4 py-2">Timestamp</th>
                          <th className="px-4 py-2">Actor Role</th>
                          <th className="px-4 py-2">Action</th>
                          <th className="px-4 py-2">Entity</th>
                          <th className="px-4 py-2">Details</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {(auditLogs || []).map((a: any) => (
                          <tr key={a.id}>
                            <td className="px-4 py-2 tabular-nums">{a.created_at.slice(0, 19).replace('T', ' ')}</td>
                            <td className="px-4 py-2 font-semibold">{a.actor_role}</td>
                            <td className="px-4 py-2">{a.action}</td>
                            <td className="px-4 py-2">
                              {a.entity_type} ({a.entity_id?.slice(0, 8)})
                            </td>
                            <td className="px-4 py-2 text-slate-600">{JSON.stringify(a.details)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
        </main>
      </div>

      <AuthModal />
    </div>
  );
};
