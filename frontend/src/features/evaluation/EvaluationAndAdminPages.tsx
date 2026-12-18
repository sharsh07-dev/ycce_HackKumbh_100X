import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Play, ShieldCheck, UserPlus } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import { tr } from '../../utils/i18n';

export const EvaluationLabPage: React.FC = () => {
  const qc = useQueryClient();
  const uiLang = useAppStore((s) => s.uiLang);
  const [scenarioId, setScenarioId] = useState('combined_fault_and_depletion');

  const { data: scenariosData } = useQuery({
    queryKey: ['replay-scenarios'],
    queryFn: () => apiFetch('/analytics/replay/scenarios'),
  });
  const { data: evalReports } = useQuery({
    queryKey: ['evaluation-reports'],
    queryFn: () => apiFetch('/analytics/evaluation/reports'),
  });

  const runMut = useMutation({
    mutationFn: () =>
      apiFetch('/analytics/replay/run', {
        method: 'POST',
        body: JSON.stringify({ scenario_id: scenarioId }),
      }),
    onSuccess: () => qc.invalidateQueries(),
  });

  const ablation = evalReports?.qc_ablation_report || [];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-[#111116]">{tr('evalTitle', uiLang)}</h1>
        <p className="text-xs text-slate-600">
          {tr('evalSub', uiLang)}
        </p>
      </div>

      <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <select
            value={scenarioId}
            onChange={(e) => setScenarioId(e.target.value)}
            className="flex-1 min-w-[280px] px-3 py-2 border border-slate-300 rounded text-xs bg-white font-medium"
          >
            {(scenariosData?.scenarios || []).map((sc: any) => (
              <option key={sc.id} value={sc.id}>
                {sc.label} — {sc.description}
              </option>
            ))}
          </select>
          <button
            onClick={() => runMut.mutate()}
            disabled={runMut.isPending}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded bg-[#0E0E12] text-white text-xs font-medium"
          >
            <Play className="h-3.5 w-3.5" />
            {runMut.isPending ? 'Executing Live Pipeline...' : 'Execute Live Scenario'}
          </button>
        </div>

        {runMut.data && (
          <div className="space-y-3 pt-2 border-t border-slate-100">
            <div className="grid grid-cols-2 lg:grid-cols-6 gap-3 text-xs">
              <div className="p-3 bg-slate-50 border border-slate-200 rounded">
                <div className="text-slate-500">Total Latency</div>
                <div className="text-lg font-semibold text-teal-700 tabular-nums">{runMut.data.total_latency_ms} ms</div>
                <div className="text-[10px] text-slate-500">SLA &lt;60s: {runMut.data.within_60s_sla ? 'PASS' : 'FAIL'}</div>
              </div>
              <div className="p-3 bg-slate-50 border border-slate-200 rounded">
                <div className="text-slate-500">Faults Filtered</div>
                <div className="text-lg font-semibold text-amber-700 tabular-nums">{runMut.data.faults_filtered}</div>
              </div>
              <div className="p-3 bg-slate-50 border border-slate-200 rounded">
                <div className="text-slate-500">Depletion Breaches</div>
                <div className="text-lg font-semibold text-red-700 tabular-nums">{runMut.data.depletion_breaches_detected}</div>
              </div>
              <div className="p-3 bg-slate-50 border border-slate-200 rounded">
                <div className="text-slate-500">Fault F1</div>
                <div className="text-lg font-semibold text-[#111116] tabular-nums">
                  {runMut.data.detection_metrics?.fault_detection?.f1 ?? '—'}
                </div>
              </div>
              <div className="p-3 bg-slate-50 border border-slate-200 rounded">
                <div className="text-slate-500">False Crisis Rate</div>
                <div className="text-lg font-semibold text-teal-700 tabular-nums">
                  {runMut.data.detection_metrics?.fault_detection?.false_crisis_rate ?? 0}
                </div>
              </div>
              <div className="p-3 bg-slate-50 border border-slate-200 rounded">
                <div className="text-slate-500">Tickets Logged</div>
                <div className="text-lg font-semibold text-[#111116] tabular-nums">{runMut.data.tickets_created}</div>
              </div>
            </div>
          </div>
        )}
      </div>

      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-[#111116]">
          QC Ablation Benchmark: Raw-Uncleaned vs QC-Validated Pipeline
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-4 py-2">Scenario</th>
                <th className="px-4 py-2">Raw False Crises</th>
                <th className="px-4 py-2">QC Faults Filtered</th>
                <th className="px-4 py-2">QC False Crisis Rate</th>
                <th className="px-4 py-2">Fault P / R / F1</th>
                <th className="px-4 py-2">Depletion Recall / F1</th>
                <th className="px-4 py-2">Latency (ms)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {ablation.map((row: any) => (
                <tr key={row.scenario_id}>
                  <td className="px-4 py-2 font-semibold text-[#111116]">{row.scenario_id}</td>
                  <td className="px-4 py-2 tabular-nums text-red-700 font-semibold">{row.raw_uncleaned_false_crises}</td>
                  <td className="px-4 py-2 tabular-nums">{row.qc_filtered_faults}</td>
                  <td className="px-4 py-2 tabular-nums text-teal-700 font-semibold">{row.qc_false_crisis_rate}</td>
                  <td className="px-4 py-2 tabular-nums">
                    {row.fault_precision} / {row.fault_recall} / {row.fault_f1}
                  </td>
                  <td className="px-4 py-2 tabular-nums">
                    {row.depletion_recall} / {row.depletion_f1}
                  </td>
                  <td className="px-4 py-2 tabular-nums">{row.latency_ms}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export const AdministrationPage: React.FC = () => {
  const qc = useQueryClient();
  const { user } = useAppStore();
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

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-[#111116]">System Administration, User Provisioning & RBAC Audit</h1>
        <p className="text-xs text-slate-600">Real-time user status enforcement, server-side role provisioning, and immutable security audit log.</p>
      </div>

      {adminMsg && <div className="p-3 rounded bg-teal-50 border border-teal-200 text-xs text-teal-900">{adminMsg}</div>}
      {adminErr && <div className="p-3 rounded bg-red-50 border border-red-200 text-xs text-red-700">{adminErr}</div>}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <div className="text-slate-500">Backend Engine</div>
          <div className="text-base font-semibold text-teal-700 mt-1 flex items-center gap-1.5">
            <ShieldCheck className="h-4 w-4" /> {health?.status?.toUpperCase() || 'CHECKING'} ({health?.database_dialect || '—'})
          </div>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <div className="text-slate-500">ML Forecast Models Preloaded</div>
          <div className="text-base font-semibold text-[#111116] mt-1">{health?.models_preloaded ? 'YES (7d / 1m / 6m)' : 'NO'}</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <div className="text-slate-500">Active Authenticated Role</div>
          <div className="text-base font-semibold text-[#111116] mt-1">{user ? user.role.toUpperCase() : 'UNAUTHENTICATED (Read-Only)'}</div>
        </div>
      </div>

      {canListUsers && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-[#111116]">
              Registered Authority & Officer Accounts ({(usersList || []).length})
            </div>
            <div className="overflow-x-auto max-h-80">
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
                            u.is_active ? 'bg-teal-50 text-teal-800 border border-teal-200' : 'bg-red-50 text-red-700 border border-red-200'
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
          </div>

          <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-3 text-xs h-fit">
            <div className="font-semibold text-sm text-[#111116] flex items-center gap-1.5">
              <UserPlus className="h-4 w-4 text-teal-700" /> Provision User Account
            </div>
            {!isAdmin ? (
              <div className="text-slate-500">Policymaker role required to create or deactivate authority accounts.</div>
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

      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-[#111116]">Immutable Governance Audit Logs</div>
        {!user || user.role === 'field_officer' ? (
          <div className="p-6 text-xs text-slate-500">
            Authenticate as Policymaker, Water Manager, or Researcher to inspect server-side RBAC audit logs.
          </div>
        ) : (
          <div className="overflow-x-auto max-h-80">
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
    </div>
  );
};
