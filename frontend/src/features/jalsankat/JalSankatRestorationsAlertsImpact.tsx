import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Bell, Download, RotateCcw, ShieldCheck, Volume2, Wrench } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { jalsankatDownload, jalsankatFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import { formatInrCurrency, formatLocalizedDateTime, formatWaterVolume } from '../../i18n/localeFormatters';
import { getLanguageMeta } from '../../i18n/languageConfig';
import {
  type JsAlert,
  type JsDashboardSummary,
  type JsRestorationProject,
  isAdminRole,
  isFieldRole,
  isWaterRole,
  priorityBadgeCls,
} from './JalSankatTypes';
import { speakMultilingualText } from './VoiceComplaintWidget';

export const JalSankatRestorationView: React.FC<{ restorations: JsRestorationProject[] }> = ({
  restorations,
}) => {
  const { t } = useTranslation();
  const user = useAppStore((s) => s.user);
  const uiLang = useAppStore((s) => s.uiLang);
  const qc = useQueryClient();
  const canEdit = isWaterRole(user?.role) || user?.role === 'field_officer';

  const [verifiedCapMap, setVerifiedCapMap] = useState<Record<string, number>>({});
  const [msg, setMsg] = useState<string | null>(null);

  const patchMut = useMutation({
    mutationFn: ({ id, body }: { id: string; body: any }) =>
      jalsankatFetch(`/restoration-projects/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
      setMsg(`${d.project_code} (${d.status}, ${d.progress_pct}%)`);
    },
    onError: (e: any) => setMsg(`${t('errors.backendSync')}: ${e.message}`),
  });

  return (
    <div className="space-y-4">
      {msg && (
        <div className="rounded-2xl border border-[#DDD6FE] bg-[#F5F3FF] px-4 py-3 text-xs font-semibold text-[#5B21B6] flex justify-between">
          <span>{msg}</span>
          <button onClick={() => setMsg(null)} className="underline">{t('common.dismiss')}</button>
        </div>
      )}

      <div className="rounded-2xl bg-white border border-[#ECE2E7] p-5 space-y-4">
        <div>
          <h3 className="text-sm font-bold text-[#111116] flex items-center gap-2">
            <Wrench className="h-4 w-4 text-[#EC4899]" /> {t('restoration.trackerTitle')} ({restorations.length})
          </h3>
          <p className="text-xs text-[#6B6670] mt-1">{t('restoration.constraintNote')}</p>
        </div>

        <div className="space-y-3">
          {restorations.map((rp) => (
            <div key={rp.id} className="rounded-xl border border-[#ECE2E7] bg-[#FDF7F9] p-4 text-xs space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-bold text-sm text-[#111116]">{rp.project_code} · {rp.location_name}</span>
                  <span className="ms-2 px-2 py-0.5 rounded-full bg-white border border-[#ECE2E7] text-[10px] font-bold">
                    {rp.issue_type.replace('_', ' ')} · {t('common.priority')} {rp.priority_score}
                  </span>
                </div>
                <span className={`px-2.5 py-0.5 rounded-full border text-[10px] font-bold ${priorityBadgeCls(rp.status === 'VERIFIED' ? 'LOW' : 'HIGH')}`}>
                  {rp.status} ({rp.progress_pct}%)
                </span>
              </div>
              <p className="text-[#3A373E]"><strong>{t('restoration.condition')}</strong> {rp.condition_assessment}</p>
              <p className="text-[#3A373E]"><strong>{t('restoration.intervention')}</strong> {rp.proposed_intervention} ({rp.department})</p>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 bg-white rounded-xl p-2.5 border border-[#F3EAEE]">
                <div><span className="text-[#6B6670]">{t('restoration.estCost')}</span><div className="font-bold">{formatInrCurrency(rp.estimated_cost_inr, uiLang)}</div></div>
                <div><span className="text-[#6B6670]">{t('restoration.estGain')}</span><div className="font-bold">{formatWaterVolume(rp.estimated_capacity_gain_l, uiLang)}</div></div>
                <div>
                  <span className="text-[#6B6670]">{t('restoration.verifiedRecovered')}</span>
                  <div className="font-bold text-emerald-700">
                    {rp.verified_recovered_capacity_l !== null && rp.verified_recovered_capacity_l !== undefined
                      ? formatWaterVolume(rp.verified_recovered_capacity_l, uiLang)
                      : t('restoration.pendingVerification')}
                  </div>
                </div>
                <div><span className="text-[#6B6670]">{t('restoration.team')}</span><div className="font-bold">{rp.contractor_team}</div></div>
              </div>

              {canEdit && rp.status !== 'VERIFIED' && (
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    onClick={() => patchMut.mutate({ id: rp.id, body: { status: 'IN_PROGRESS', progress_pct: Math.min(90, rp.progress_pct + 30) } })}
                    className="px-3 py-1 rounded-full bg-[#0E0E12] text-white font-semibold"
                  >
                    {t('restoration.advanceBtn')}
                  </button>
                  <input
                    type="number"
                    value={verifiedCapMap[rp.id] ?? rp.estimated_capacity_gain_l}
                    onChange={(e) => setVerifiedCapMap({ ...verifiedCapMap, [rp.id]: Number(e.target.value) })}
                    className="w-32 px-2.5 py-1 rounded-lg border border-[#ECE2E7] bg-white"
                  />
                  <button
                    onClick={() =>
                      patchMut.mutate({
                        id: rp.id,
                        body: {
                          status: 'VERIFIED',
                          progress_pct: 100,
                          verified_recovered_capacity_l: verifiedCapMap[rp.id] ?? rp.estimated_capacity_gain_l,
                        },
                      })
                    }
                    className="px-3 py-1 rounded-full bg-emerald-600 text-white font-semibold"
                  >
                    {t('restoration.verifyBtn')}
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export const JalSankatAlertsView: React.FC<{
  alerts: JsAlert[];
  lang: string;
  onLangChange: (l: string) => void;
}> = ({ alerts, lang, onLangChange }) => {
  const { t } = useTranslation();
  const user = useAppStore((s) => s.user);
  const qc = useQueryClient();
  const canAck = isFieldRole(user?.role);

  const ackMut = useMutation({
    mutationFn: ({ id, resolve }: { id: string; resolve: boolean }) =>
      jalsankatFetch(`/alerts/${id}/acknowledge?resolve=${resolve}`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['jalsankat'] }),
  });

  return (
    <div className="rounded-2xl bg-white border border-[#ECE2E7] p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="text-sm font-bold text-[#111116] flex items-center gap-2">
          <Bell className="h-4 w-4 text-[#EC4899]" /> {t('notifications.alertsTitle')} ({alerts.length}) · {getLanguageMeta(lang).native}
        </h3>
        <div className="flex items-center gap-1 rounded-full bg-[#FDF7F9] border border-[#ECE2E7] p-1 text-xs">
          {(['en', 'mr', 'hi', 'ur'] as const).map((code) => (
            <button
              key={code}
              onClick={() => onLangChange(code)}
              className={`px-3 py-1 rounded-full font-semibold ${
                lang === code ? 'bg-[#0E0E12] text-white' : 'text-[#6B6670]'
              }`}
            >
              {getLanguageMeta(code).native}
            </button>
          ))}
        </div>
      </div>

      <div className="space-y-3">
        {alerts.map((a) => (
          <div key={a.id} className="rounded-xl border border-[#ECE2E7] bg-[#FDF7F9] p-4 text-xs space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="font-bold text-[#111116]">{a.alert_code} · {a.location_label}</span>
                <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${priorityBadgeCls(a.severity)}`}>
                  {a.severity}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => speakMultilingualText(a.reason, lang)}
                  className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-white border border-[#ECE2E7] text-[#EC4899] font-semibold"
                >
                  <Volume2 className="h-3 w-3" /> {t('notifications.listenAlert')}
                </button>
                <span className="font-bold text-[#524E57]">{a.status}</span>
              </div>
            </div>
            <p className="text-sm text-[#111116] font-medium">{a.reason}</p>
            <div className="text-[11px] text-[#6B6670]">
              {a.trigger_rule} · {a.triggering_measurement} · {a.assigned_authority}
            </div>
            <div className="text-[11px] text-[#524E57] font-semibold">{t('notifications.recommendedAction')} {a.recommended_action}</div>
            {canAck && a.status !== 'RESOLVED' && (
              <div className="flex gap-2 pt-1">
                {a.status === 'ACTIVE' && (
                  <button onClick={() => ackMut.mutate({ id: a.id, resolve: false })} className="px-3 py-1 rounded-full bg-[#0E0E12] text-white font-semibold">
                    {t('notifications.ackBtn')}
                  </button>
                )}
                <button onClick={() => ackMut.mutate({ id: a.id, resolve: true })} className="px-3 py-1 rounded-full bg-emerald-600 text-white font-semibold">
                  {t('notifications.resolveBtn')}
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};

export const JalSankatImpactView: React.FC<{ summary?: JsDashboardSummary }> = ({ summary }) => {
  const { t } = useTranslation();
  const user = useAppStore((s) => s.user);
  const uiLang = useAppStore((s) => s.uiLang);
  const canExport = isFieldRole(user?.role);

  return (
    <div className="space-y-5">
      <div className="rounded-2xl bg-white border border-[#ECE2E7] p-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-bold text-[#111116]">{t('reports.impactTitle')}</h3>
          <p className="text-xs text-[#6B6670]">{t('reports.impactDesc')}</p>
        </div>
        {canExport && (
          <div className="flex gap-2">
            <button
              onClick={() => jalsankatDownload(`/exports/report.csv?lang=${uiLang}`, `jalsankat_report_${uiLang}.csv`)}
              className="px-4 py-2 rounded-full bg-[#0E0E12] text-white text-xs font-semibold flex items-center gap-1.5"
            >
              <Download className="h-3.5 w-3.5" /> {t('reports.exportCsv')} ({getLanguageMeta(uiLang).badge})
            </button>
            <button
              onClick={() => jalsankatDownload(`/exports/report.pdf?lang=${uiLang}`, `jalsankat_report_${uiLang}.pdf`)}
              className="livo-gradient-btn px-4 py-2 rounded-full text-xs font-semibold flex items-center gap-1.5"
            >
              <Download className="h-3.5 w-3.5" /> {t('reports.exportPdf')} ({getLanguageMeta(uiLang).badge})
            </button>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="rounded-2xl bg-white border border-[#ECE2E7] p-5">
          <h4 className="text-xs font-bold uppercase tracking-wider text-[#6B6670] mb-3">
            {t('reports.chartDemandSupply')}
          </h4>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={summary?.village_balance || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#F3EAEE" />
                <XAxis dataKey="village_name" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="verified_supply_l" name={t('villages.colSupply')} fill="#10B981" radius={[6, 6, 0, 0]} />
                <Bar dataKey="deficit_l" name={t('villages.colDeficit')} fill="#EC4899" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl bg-white border border-[#ECE2E7] p-5">
          <h4 className="text-xs font-bold uppercase tracking-wider text-[#6B6670] mb-3">
            {t('reports.chartSources')}
          </h4>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={summary?.source_availability || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#F3EAEE" />
                <XAxis dataKey="source_code" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="available_volume_l" name={t('waterSources.availableVol')} fill="#3B82F6" radius={[6, 6, 0, 0]} />
                <Bar dataKey="total_capacity_l" name="Capacity (L)" fill="#CBD5E1" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
};

export const JalSankatAdminView: React.FC<{
  auditLogs: any[];
  officers: Array<{ id: string; username: string; full_name: string; role: string; district: string }>;
}> = ({ auditLogs, officers }) => {
  const { t } = useTranslation();
  const user = useAppStore((s) => s.user);
  const uiLang = useAppStore((s) => s.uiLang);
  const qc = useQueryClient();
  const canReset = isAdminRole(user?.role);
  const [msg, setMsg] = useState<string | null>(null);

  const resetMut = useMutation({
    mutationFn: () => jalsankatFetch('/demo/reset', { method: 'POST' }),
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
      setMsg(`${t('common.demoBanner')}: ${d.seeded?.villages || 5}`);
    },
    onError: (e: any) => setMsg(`${t('errors.backendSync')}: ${e.message}`),
  });

  return (
    <div className="space-y-5">
      {msg && (
        <div className="rounded-2xl border border-[#DDD6FE] bg-[#F5F3FF] px-4 py-3 text-xs font-semibold text-[#5B21B6] flex justify-between">
          <span>{msg}</span>
          <button onClick={() => setMsg(null)} className="underline">{t('common.dismiss')}</button>
        </div>
      )}

      <div className="rounded-2xl bg-white border border-[#ECE2E7] p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-bold text-[#111116] flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-[#EC4899]" /> {t('reports.adminTitle')}
          </h3>
          <p className="text-xs text-[#6B6670] mt-1">{t('reports.adminDesc')}</p>
        </div>
        {canReset && (
          <button
            onClick={() => resetMut.mutate()}
            disabled={resetMut.isPending}
            className="px-4 py-2 rounded-full bg-rose-600 text-white text-xs font-semibold flex items-center gap-1.5 hover:bg-rose-700"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            {t('reports.resetDemoBtn')}
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-5 rounded-2xl bg-white border border-[#ECE2E7] p-5 space-y-3 text-xs">
          <h4 className="font-bold text-[#111116]">{t('reports.authorizedRoles')} ({officers.length})</h4>
          <div className="space-y-2 max-h-80 overflow-y-auto">
            {officers.map((o) => (
              <div key={o.id} className="rounded-xl border border-[#ECE2E7] bg-[#FDF7F9] px-3 py-2 flex items-center justify-between">
                <div>
                  <div className="font-bold text-[#111116]">{o.full_name}</div>
                  <div className="text-[11px] text-[#6B6670]">@{o.username} · {o.district}</div>
                </div>
                <span className="px-2 py-0.5 rounded-full bg-white border border-[#ECE2E7] text-[10px] font-bold uppercase">
                  {o.role.replace(/_/g, ' ')}
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="lg:col-span-7 rounded-2xl bg-white border border-[#ECE2E7] p-5 space-y-3 text-xs">
          <h4 className="font-bold text-[#111116]">{t('reports.auditLogTitle')} ({auditLogs.length})</h4>
          <div className="space-y-2 max-h-80 overflow-y-auto">
            {auditLogs.map((a) => (
              <div key={a.id} className="rounded-xl border border-[#ECE2E7] bg-[#FDF7F9] px-3 py-2 flex items-center justify-between gap-2">
                <div>
                  <div className="font-bold text-[#111116]">{a.action}</div>
                  <div className="text-[11px] text-[#6B6670]">
                    {a.actor_role} · {a.entity_type} · {JSON.stringify(a.details || {})}
                  </div>
                </div>
                <span className="text-[10px] text-[#6B6670] whitespace-nowrap">
                  {formatLocalizedDateTime(a.created_at, uiLang)}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
