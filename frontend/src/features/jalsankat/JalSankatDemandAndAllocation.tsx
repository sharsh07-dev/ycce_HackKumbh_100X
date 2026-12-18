import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, CheckCircle2, Cpu, SlidersHorizontal, Sparkles } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { jalsankatFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import { formatDistanceKm, formatLocalizedNumber, formatWaterVolume } from '../../i18n/localeFormatters';
import {
  type JsAllocationPlan,
  type JsVillage,
  isAdminRole,
  isFieldRole,
  isWaterRole,
  priorityBadgeCls,
} from './JalSankatTypes';

export const JalSankatVillageDemandView: React.FC<{ villages: JsVillage[] }> = ({ villages }) => {
  const { t } = useTranslation();
  const user = useAppStore((s) => s.user);
  const uiLang = useAppStore((s) => s.uiLang);
  const qc = useQueryClient();
  const canEdit = isFieldRole(user?.role);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [lpcd, setLpcd] = useState<number>(55);
  const [verifiedSupply, setVerifiedSupply] = useState<number>(20000);
  const [showOrigAi, setShowOrigAi] = useState<Record<string, boolean>>({});
  const [msg, setMsg] = useState<string | null>(null);

  const updateMut = useMutation({
    mutationFn: ({ id, body }: { id: string; body: any }) =>
      jalsankatFetch(`/villages/${id}/demand`, { method: 'POST', body: JSON.stringify(body) }),
    onSuccess: (res) => {
      setEditingId(null);
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
      setMsg(`${res.village_name}: ${formatWaterVolume(res.water_deficit_l, uiLang)} (${res.coverage_pct}%, ${res.priority_level})`);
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
          <h3 className="text-sm font-bold text-[#111116]">{t('demand.engineTitle')}</h3>
          <p className="text-xs text-[#6B6670]">{t('demand.formulaDesc')}</p>
        </div>

        <div className="space-y-3">
          {villages.map((v) => (
            <div key={v.id} className="rounded-2xl border border-[#ECE2E7] bg-[#FDF7F9] p-4 space-y-3 text-xs">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-bold text-[#111116]">{v.name}</span>
                    <span className="text-[#6B6670]">({v.taluka_name} · {v.village_code})</span>
                    <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${priorityBadgeCls(v.demand.priority_level)}`}>
                      {v.demand.priority_level} · {formatLocalizedNumber(v.demand.vulnerability_score, uiLang, 1)}/100
                    </span>
                  </div>
                  <div className="text-[11px] text-[#524E57] mt-1">
                    {t('villages.population')}: {formatLocalizedNumber(v.population, uiLang, 0)} · {t('villages.livestock')}: {formatLocalizedNumber(v.livestock_count, uiLang, 0)} · {t('demand.drinkingNorm')}: {v.demand.lpcd_norm} · {t('demand.separateAgri')}: {formatWaterVolume(v.demand.agricultural_demand_l_day, uiLang)}
                  </div>
                </div>

                {canEdit && (
                  <button
                    onClick={() => {
                      setEditingId(editingId === v.id ? null : v.id);
                      setLpcd(v.demand.lpcd_norm);
                      setVerifiedSupply(v.demand.verified_available_supply_l);
                    }}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full bg-[#0E0E12] text-white font-semibold"
                  >
                    <SlidersHorizontal className="h-3 w-3" /> {t('demand.adjustBtn')}
                  </button>
                )}
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-white rounded-xl p-3 border border-[#F3EAEE]">
                <div><div className="text-[#6B6670]">{t('demand.essentialDemand')}</div><div className="font-bold text-[#111116]">{formatWaterVolume(v.demand.total_essential_demand_l_day, uiLang)}</div></div>
                <div><div className="text-[#6B6670]">{t('villages.colSupply')}</div><div className="font-bold text-emerald-700">{formatWaterVolume(v.demand.verified_available_supply_l, uiLang)}</div></div>
                <div><div className="text-[#6B6670]">{t('demand.netDeficit')}</div><div className="font-bold text-rose-700">{formatWaterVolume(v.demand.water_deficit_l, uiLang)}</div></div>
                <div><div className="text-[#6B6670]">{t('villages.colCoverage')}</div><div className="font-bold text-[#111116]">{formatLocalizedNumber(v.demand.coverage_pct, uiLang, 1)}%</div></div>
              </div>

              {v.ai_recommendation && (
                <div className="rounded-xl bg-white border border-[#DDD6FE] p-3 space-y-1 text-[11px]">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-[#5B21B6] flex items-center gap-1">
                      <Sparkles className="h-3 w-3" /> {t('aiRecommendations.sectionTitle')}
                    </span>
                    {v.ai_recommendation_original_en && uiLang !== 'en' && (
                      <button
                        type="button"
                        onClick={() => setShowOrigAi({ ...showOrigAi, [v.id]: !showOrigAi[v.id] })}
                        className="text-[#8B5CF6] font-semibold hover:underline"
                      >
                        {showOrigAi[v.id] ? t('common.showTranslated') : t('aiRecommendations.verifyOriginalToggle')}
                      </button>
                    )}
                  </div>
                  <p className="text-[#111116]">
                    {showOrigAi[v.id] ? v.ai_recommendation_original_en : v.ai_recommendation}
                  </p>
                </div>
              )}

              <div className="text-[11px] text-[#524E57]">
                <span className="font-semibold text-[#111116]">{t('demand.priorityJustification')} </span>
                {v.demand.priority_reasons.join(' · ')}
              </div>

              {editingId === v.id && (
                <div className="rounded-xl bg-white border border-[#DDD6FE] p-3 flex flex-wrap items-end gap-3">
                  <div>
                    <label className="block font-semibold text-[#524E57] mb-1">{t('demand.drinkingNorm')}</label>
                    <input type="number" min={20} max={150} value={lpcd} onChange={(e) => setLpcd(Number(e.target.value))} className="px-3 py-1.5 rounded-lg border border-[#ECE2E7]" />
                  </div>
                  <div>
                    <label className="block font-semibold text-[#524E57] mb-1">{t('demand.verifiedSupply')}</label>
                    <input type="number" min={0} step={1000} value={verifiedSupply} onChange={(e) => setVerifiedSupply(Number(e.target.value))} className="px-3 py-1.5 rounded-lg border border-[#ECE2E7]" />
                  </div>
                  <button
                    onClick={() => updateMut.mutate({ id: v.id, body: { lpcd_norm: lpcd, verified_available_supply_l: verifiedSupply, reason: 'Administrative parameter revision' } })}
                    className="livo-gradient-btn px-4 py-1.5 rounded-full font-semibold"
                  >
                    {t('demand.recalcBtn')}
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

export const JalSankatAllocationView: React.FC<{ allocations: JsAllocationPlan[]; district: string }> = ({
  allocations,
  district,
}) => {
  const { t } = useTranslation();
  const user = useAppStore((s) => s.user);
  const uiLang = useAppStore((s) => s.uiLang);
  const qc = useQueryClient();
  const canOptimize = isWaterRole(user?.role);
  const canApprove = isAdminRole(user?.role);

  const [overrideId, setOverrideId] = useState<string | null>(null);
  const [overrideReason, setOverrideReason] = useState('');
  const [msg, setMsg] = useState<string | null>(null);

  const optMut = useMutation({
    mutationFn: () =>
      jalsankatFetch('/allocations/optimize', {
        method: 'POST',
        body: JSON.stringify({ district_name: district || 'Yavatmal' }),
      }),
    onSuccess: (p) => {
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
      setMsg(`${p.allocation_code}: ${formatWaterVolume(p.total_allocated_l, uiLang)}`);
    },
    onError: (e: any) => setMsg(`${t('errors.backendSync')}: ${e.message}`),
  });

  const approveMut = useMutation({
    mutationFn: (id: string) => jalsankatFetch(`/allocations/${id}/approve`, { method: 'POST' }),
    onSuccess: (p) => {
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
      setMsg(`${p.allocation_code}: ${p.status}`);
    },
  });

  const overrideMut = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      jalsankatFetch(`/allocations/${id}/override`, {
        method: 'POST',
        body: JSON.stringify({ override_reason: reason, status: 'OVERRIDDEN' }),
      }),
    onSuccess: (p) => {
      setOverrideId(null);
      setOverrideReason('');
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
      setMsg(`${p.allocation_code}: OVERRIDDEN`);
    },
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
            <Cpu className="h-4 w-4 text-[#EC4899]" /> {t('allocation.engineTitle')}
          </h3>
          <p className="text-xs text-[#6B6670] mt-1">{t('allocation.engineDesc')}</p>
        </div>
        {canOptimize && (
          <button
            onClick={() => optMut.mutate()}
            disabled={optMut.isPending}
            className="livo-gradient-btn px-5 py-2.5 rounded-full text-xs font-semibold shadow-sm"
          >
            {optMut.isPending ? t('allocation.solvingBtn') : t('allocation.generateBtn')}
          </button>
        )}
      </div>

      {allocations.length === 0 ? (
        <div className="rounded-2xl bg-white border border-[#ECE2E7] p-8 text-center text-xs text-[#6B6670]">
          {t('allocation.emptyState')}
        </div>
      ) : (
        <div className="space-y-4">
          {allocations.map((plan) => (
            <div key={plan.id} className="rounded-2xl bg-white border border-[#ECE2E7] p-5 space-y-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-bold text-[#111116]">{plan.allocation_code}</span>
                    <span className="px-2 py-0.5 rounded-full bg-purple-100 text-purple-800 text-[10px] font-bold">
                      {plan.solver_engine}
                    </span>
                    <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${priorityBadgeCls(plan.status === 'APPROVED' ? 'LOW' : 'HIGH')}`}>
                      {plan.status}
                    </span>
                  </div>
                  <p className="text-[#524E57] mt-1">{plan.notes}</p>
                </div>

                {canApprove && plan.status === 'DRAFT' && (
                  <div className="flex gap-2">
                    <button
                      onClick={() => approveMut.mutate(plan.id)}
                      className="px-4 py-1.5 rounded-full bg-emerald-600 text-white font-semibold hover:bg-emerald-700 flex items-center gap-1"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> {t('allocation.approveBtn')}
                    </button>
                    <button
                      onClick={() => setOverrideId(plan.id)}
                      className="px-3.5 py-1.5 rounded-full border border-amber-300 bg-amber-50 text-amber-900 font-semibold"
                    >
                      {t('allocation.overrideBtn')}
                    </button>
                  </div>
                )}
              </div>

              {plan.unresolved_shortage_l > 0 && (
                <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-amber-900 flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  <span>
                    <strong>{t('allocation.unresolvedWarning')}: {formatWaterVolume(plan.unresolved_shortage_l, uiLang)}</strong> — {t('allocation.unresolvedDesc')}
                  </span>
                </div>
              )}

              {overrideId === plan.id && (
                <div className="flex gap-2">
                  <input
                    value={overrideReason}
                    onChange={(e) => setOverrideReason(e.target.value)}
                    placeholder={t('allocation.overridePlaceholder')}
                    className="flex-1 px-3 py-1.5 rounded-xl border border-amber-300"
                  />
                  <button
                    onClick={() => overrideMut.mutate({ id: plan.id, reason: overrideReason })}
                    className="px-4 py-1.5 rounded-xl bg-amber-700 text-white font-semibold"
                  >
                    {t('allocation.submitOverrideBtn')}
                  </button>
                </div>
              )}

              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-[#ECE2E7] text-[#6B6670] text-start">
                      <th className="py-2 text-start">{t('allocation.colRank')}</th>
                      <th className="py-2 text-start">{t('common.village')}</th>
                      <th className="py-2 text-start">{t('allocation.colSource')}</th>
                      <th className="py-2 text-start">{t('allocation.colAllocated')}</th>
                      <th className="py-2 text-start">{t('allocation.colTrips')}</th>
                      <th className="py-2 text-start">{t('allocation.colDist')}</th>
                      <th className="py-2 text-start">{t('allocation.colExplanation')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {plan.items.map((it) => (
                      <tr key={it.id} className="border-b border-[#F9F4F6]">
                        <td className="py-2 font-bold">#{it.priority_rank}</td>
                        <td className="py-2 font-semibold">{it.village_name}</td>
                        <td className="py-2 text-blue-700 font-medium">{it.source_name}</td>
                        <td className="py-2 font-bold text-emerald-700">{formatWaterVolume(it.allocated_l, uiLang)}</td>
                        <td className="py-2">{formatLocalizedNumber(it.tankers_required, uiLang, 0)}</td>
                        <td className="py-2">{formatDistanceKm(it.distance_km, uiLang)}</td>
                        <td className="py-2 text-[#524E57] max-w-xs">{it.explanation}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
