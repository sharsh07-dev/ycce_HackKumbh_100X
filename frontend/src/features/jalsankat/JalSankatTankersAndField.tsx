import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, CheckCircle2, ClipboardCheck, Download, Truck } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { jalsankatDownload, jalsankatFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import { formatDistanceKm, formatLocalizedDateTime, formatWaterVolume } from '../../i18n/localeFormatters';
import {
  type JsAllocationPlan,
  type JsFieldTask,
  type JsTanker,
  type JsTankerTrip,
  type JsVillage,
  type JsWaterSource,
  isAdminRole,
  isFieldRole,
  isTankerRole,
  isWaterRole,
  priorityBadgeCls,
} from './JalSankatTypes';

interface TankersProps {
  tankers: JsTanker[];
  trips: JsTankerTrip[];
  sources: JsWaterSource[];
  villages: JsVillage[];
  allocations: JsAllocationPlan[];
}

export const JalSankatTankersView: React.FC<TankersProps> = ({
  tankers,
  trips,
  sources,
  villages,
  allocations,
}) => {
  const { t } = useTranslation();
  const user = useAppStore((s) => s.user);
  const uiLang = useAppStore((s) => s.uiLang);
  const qc = useQueryClient();
  const canDispatch = isWaterRole(user?.role);
  const canOperate = isTankerRole(user?.role);
  const canVerify = isFieldRole(user?.role);

  const approvedPlans = allocations.filter((p) => p.status === 'APPROVED' || p.status === 'OVERRIDDEN');
  const eligibleSources = sources.filter((s) => s.eligible_for_drinking_allocation);

  const [tankerId, setTankerId] = useState(tankers[0]?.id || '');
  const [sourceId, setSourceId] = useState(eligibleSources[0]?.id || '');
  const [villageId, setVillageId] = useState(villages[0]?.id || '');
  const [allocId, setAllocId] = useState(approvedPlans[0]?.id || '');
  const [qtyL, setQtyL] = useState(10000);
  const [verifyQtyMap, setVerifyQtyMap] = useState<Record<string, number>>({});
  const [msg, setMsg] = useState<string | null>(null);

  const dispatchMut = useMutation({
    mutationFn: (payload: any) =>
      jalsankatFetch('/tanker-trips', { method: 'POST', body: JSON.stringify(payload) }),
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
      setMsg(`${d.trip_code}: ${formatWaterVolume(d.planned_quantity_l, uiLang)}`);
    },
    onError: (e: any) => setMsg(`${t('errors.backendSync')}: ${e.message}`),
  });

  const statusMut = useMutation({
    mutationFn: ({ id, body }: { id: string; body: any }) =>
      jalsankatFetch(`/tanker-trips/${id}/status`, { method: 'PATCH', body: JSON.stringify(body) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['jalsankat'] }),
    onError: (e: any) => setMsg(`${t('errors.backendSync')}: ${e.message}`),
  });

  const verifyMut = useMutation({
    mutationFn: ({ id, qty, lat, lon }: any) =>
      jalsankatFetch(`/tanker-trips/${id}/verify`, {
        method: 'POST',
        body: JSON.stringify({
          verified_quantity_l: qty,
          gps_lat: lat || 20.0642,
          gps_lon: lon || 78.9514,
          remarks: 'Verified on site by field officer',
        }),
      }),
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
      setMsg(`${d.trip_code} VERIFIED (${formatWaterVolume(d.delivered_quantity_l, uiLang)})`);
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

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {tankers.map((tk) => (
          <div key={tk.id} className="rounded-2xl bg-white border border-[#ECE2E7] p-4 flex items-center justify-between text-xs">
            <div className="flex items-center gap-3">
              <div className="h-10 w-10 rounded-xl bg-emerald-50 text-emerald-700 flex items-center justify-center">
                <Truck className="h-5 w-5" />
              </div>
              <div>
                <div className="font-bold text-sm text-[#111116]">{tk.registration_no}</div>
                <div className="text-[#6B6670]">{tk.operator_name} · {formatWaterVolume(tk.capacity_l, uiLang)}</div>
                <div className="text-[10px] text-purple-700 font-semibold mt-0.5">
                  {t('tankers.gpsModeLabel')}: {tk.gps_mode} ({tk.current_lat.toFixed(3)}, {tk.current_lon.toFixed(3)})
                </div>
              </div>
            </div>
            <span className={`px-2.5 py-1 rounded-full font-bold text-[10px] border ${tk.is_available ? 'bg-emerald-50 text-emerald-800 border-emerald-200' : 'bg-amber-50 text-amber-800 border-amber-200'}`}>
              {tk.is_available ? t('tankers.available') : t('tankers.onTrip')}
            </span>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {canDispatch && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              dispatchMut.mutate({
                allocation_id: allocId || null,
                tanker_id: tankerId,
                source_id: sourceId,
                village_id: villageId,
                planned_quantity_l: Number(qtyL),
              });
            }}
            className="lg:col-span-4 rounded-2xl bg-white border border-[#ECE2E7] p-5 space-y-3 text-xs"
          >
            <h3 className="text-sm font-bold text-[#111116]">{t('tankers.dispatchTitle')}</h3>
            <div>
              <label className="block font-semibold text-[#524E57] mb-1">{t('tankers.approvedPlan')}</label>
              <select value={allocId} onChange={(e) => setAllocId(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]">
                <option value="">{t('tankers.directEmergency')}</option>
                {approvedPlans.map((p) => (
                  <option key={p.id} value={p.id}>{p.allocation_code} ({formatWaterVolume(p.total_allocated_l, uiLang)})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-semibold text-[#524E57] mb-1">{t('tankers.vehicle')}</label>
              <select value={tankerId} onChange={(e) => setTankerId(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]">
                {tankers.map((tk) => (
                  <option key={tk.id} value={tk.id}>{tk.registration_no} ({formatWaterVolume(tk.capacity_l, uiLang)})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-semibold text-[#524E57] mb-1">{t('tankers.verifiedSource')}</label>
              <select value={sourceId} onChange={(e) => setSourceId(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]">
                {eligibleSources.map((s) => (
                  <option key={s.id} value={s.id}>{s.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-semibold text-[#524E57] mb-1">{t('tankers.targetVillage')}</label>
              <select value={villageId} onChange={(e) => setVillageId(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]">
                {villages.map((v) => (
                  <option key={v.id} value={v.id}>{v.name} ({formatWaterVolume(v.demand.water_deficit_l, uiLang, true)})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-semibold text-[#524E57] mb-1">{t('tankers.plannedLoad')}</label>
              <input type="number" min={1000} step={500} value={qtyL} onChange={(e) => setQtyL(Number(e.target.value))} className="w-full px-3 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]" />
            </div>
            <button type="submit" disabled={dispatchMut.isPending} className="livo-gradient-btn w-full py-2 rounded-full font-semibold">
              {t('tankers.dispatchBtn')}
            </button>
          </form>
        )}

        <div className={`${canDispatch ? 'lg:col-span-8' : 'lg:col-span-12'} rounded-2xl bg-white border border-[#ECE2E7] p-5 space-y-3`}>
          <h3 className="text-sm font-bold text-[#111116]">{t('tankers.liveTripsTitle')} ({trips.length})</h3>
          {trips.length === 0 ? (
            <div className="py-10 text-center text-xs text-[#6B6670]">{t('tankers.emptyTrips')}</div>
          ) : (
            <div className="space-y-3 max-h-[500px] overflow-y-auto pe-1">
              {trips.map((tr) => {
                const vQty = verifyQtyMap[tr.id] ?? tr.delivered_quantity_l ?? tr.planned_quantity_l;
                return (
                  <div key={tr.id} className="rounded-xl border border-[#ECE2E7] bg-[#FDF7F9] p-4 text-xs space-y-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-bold text-sm text-[#111116]">{tr.trip_code}</span>
                        <span className="text-[#6B6670]"> · {tr.tanker_reg} ({formatDistanceKm(tr.distance_km, uiLang)})</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => jalsankatDownload(`/exports/receipt.pdf?kind=trip&id=${tr.id}&lang=${uiLang}`, `trip_${tr.trip_code}_${uiLang}.pdf`)}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-white border border-[#ECE2E7] text-[10px] font-semibold"
                        >
                          <Download className="h-3 w-3" /> {t('tankers.deliveryReceipt')}
                        </button>
                        {tr.quantity_mismatch_flag && (
                          <span className="px-2 py-0.5 rounded-full bg-rose-100 text-rose-800 border border-rose-300 text-[10px] font-bold flex items-center gap-1">
                            <AlertTriangle className="h-3 w-3" /> {t('tankers.mismatchFlag')}
                          </span>
                        )}
                        <span className={`px-2.5 py-0.5 rounded-full border text-[10px] font-bold ${priorityBadgeCls(tr.status === 'VERIFIED' ? 'LOW' : 'MODERATE')}`}>
                          {tr.status}
                        </span>
                      </div>
                    </div>

                    <div className="text-[#3A373E]">
                      <strong>{tr.source_name}</strong> → <strong>{tr.village_name}</strong> · {formatWaterVolume(tr.planned_quantity_l, uiLang)}
                      {tr.loaded_quantity_l ? ` / ${formatWaterVolume(tr.loaded_quantity_l, uiLang)}` : ''}
                      {tr.delivered_quantity_l ? ` → ${formatWaterVolume(tr.delivered_quantity_l, uiLang)}` : ''}
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                      <div className="flex flex-wrap gap-1.5">
                        {canOperate && tr.status !== 'VERIFIED' && (
                          <>
                            {tr.status === 'ASSIGNED' && (
                              <button
                                onClick={() => statusMut.mutate({ id: tr.id, body: { status: 'EN_ROUTE_TO_SOURCE', gps_lat: tr.source_lat, gps_lon: tr.source_lon } })}
                                className="px-2.5 py-1 rounded-full bg-[#0E0E12] text-white font-semibold"
                              >
                                {t('tankers.startEnRoute')}
                              </button>
                            )}
                            {tr.status === 'EN_ROUTE_TO_SOURCE' && (
                              <button
                                onClick={() => statusMut.mutate({ id: tr.id, body: { status: 'LOADING', loaded_quantity_l: tr.planned_quantity_l } })}
                                className="px-2.5 py-1 rounded-full bg-blue-600 text-white font-semibold"
                              >
                                {t('tankers.recordLoading')} ({formatWaterVolume(tr.planned_quantity_l, uiLang)})
                              </button>
                            )}
                            {tr.status === 'LOADING' && (
                              <button
                                onClick={() => statusMut.mutate({ id: tr.id, body: { status: 'EN_ROUTE_TO_VILLAGE' } })}
                                className="px-2.5 py-1 rounded-full bg-indigo-600 text-white font-semibold"
                              >
                                {t('tankers.departToVillage')}
                              </button>
                            )}
                            {tr.status === 'EN_ROUTE_TO_VILLAGE' && (
                              <button
                                onClick={() => statusMut.mutate({ id: tr.id, body: { status: 'DELIVERED', delivered_quantity_l: tr.loaded_quantity_l || tr.planned_quantity_l, gps_lat: tr.village_lat, gps_lon: tr.village_lon } })}
                                className="px-2.5 py-1 rounded-full bg-emerald-600 text-white font-semibold"
                              >
                                {t('tankers.markDelivered')}
                              </button>
                            )}
                          </>
                        )}
                      </div>

                      {canVerify && tr.status === 'DELIVERED' && (
                        <div className="flex items-center gap-2">
                          <input
                            type="number"
                            value={vQty}
                            onChange={(e) => setVerifyQtyMap({ ...verifyQtyMap, [tr.id]: Number(e.target.value) })}
                            className="w-24 px-2 py-1 rounded-lg border border-[#ECE2E7] bg-white"
                          />
                          <button
                            onClick={() => verifyMut.mutate({ id: tr.id, qty: vQty, lat: tr.village_lat, lon: tr.village_lon })}
                            className="px-3 py-1 rounded-full bg-emerald-700 text-white font-semibold flex items-center gap-1"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" /> {t('tankers.verifyDelivery')}
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export const JalSankatFieldOfficersView: React.FC<{ tasks: JsFieldTask[] }> = ({ tasks }) => {
  const { t } = useTranslation();
  const uiLang = useAppStore((s) => s.uiLang);
  const qc = useQueryClient();
  const [obsMap, setObsMap] = useState<Record<string, string>>({});
  const [emergMap, setEmergMap] = useState<Record<string, boolean>>({});
  const [msg, setMsg] = useState<string | null>(null);

  const patchMut = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      jalsankatFetch(`/field-tasks/${id}/status`, { method: 'PATCH', body: JSON.stringify({ status }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['jalsankat'] }),
  });

  const repMut = useMutation({
    mutationFn: ({ id, observations, lat, lon, isEmergency }: any) =>
      jalsankatFetch(`/field-tasks/${id}/reports`, {
        method: 'POST',
        body: JSON.stringify({ observations, gps_lat: lat, gps_lon: lon, is_emergency: isEmergency }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
      setMsg('COMPLETED');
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
        <h3 className="text-sm font-bold text-[#111116] flex items-center gap-2">
          <ClipboardCheck className="h-4 w-4 text-[#EC4899]" /> {t('fieldOfficers.tasksTitle')} ({tasks.length})
        </h3>
        <div className="space-y-3">
          {tasks.map((tk) => (
            <div key={tk.id} className="rounded-xl border border-[#ECE2E7] bg-[#FDF7F9] p-4 text-xs space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="font-bold text-sm text-[#111116]">{tk.task_code}</span>
                  <span className="px-2 py-0.5 rounded-full bg-white border border-[#ECE2E7] font-semibold">
                    {tk.task_category.replace('_', ' ')}
                  </span>
                  <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${priorityBadgeCls(tk.priority)}`}>{tk.priority}</span>
                </div>
                <span className="font-bold text-[#111116]">{tk.status}</span>
              </div>
              <p className="text-[#3A373E]">{tk.description}</p>
              <div className="text-[11px] text-[#6B6670]">
                GPS: {tk.latitude.toFixed(4)}, {tk.longitude.toFixed(4)} · {tk.district_name}
              </div>

              {tk.status !== 'COMPLETED' && (
                <div className="space-y-2 pt-2 border-t border-[#ECE2E7]">
                  <div className="flex gap-2">
                    {tk.status === 'ASSIGNED' && (
                      <button onClick={() => patchMut.mutate({ id: tk.id, status: 'ACCEPTED' })} className="px-3 py-1 rounded-full bg-[#0E0E12] text-white font-semibold">
                        {t('fieldOfficers.acceptBtn')}
                      </button>
                    )}
                    {(tk.status === 'ACCEPTED' || tk.status === 'ASSIGNED') && (
                      <button onClick={() => patchMut.mutate({ id: tk.id, status: 'IN_PROGRESS' })} className="px-3 py-1 rounded-full bg-blue-600 text-white font-semibold">
                        {t('fieldOfficers.startInspectionBtn')}
                      </button>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-2 items-center">
                    <input
                      value={obsMap[tk.id] || ''}
                      onChange={(e) => setObsMap({ ...obsMap, [tk.id]: e.target.value })}
                      placeholder={t('fieldOfficers.obsPlaceholder')}
                      className="flex-1 min-w-[240px] px-3 py-1.5 rounded-xl border border-[#ECE2E7] bg-white"
                    />
                    <label className="flex items-center gap-1 text-[11px] font-semibold text-rose-700">
                      <input
                        type="checkbox"
                        checked={Boolean(emergMap[tk.id])}
                        onChange={(e) => setEmergMap({ ...emergMap, [tk.id]: e.target.checked })}
                      />
                      {t('fieldOfficers.flagEmergency')}
                    </label>
                    <button
                      onClick={() =>
                        repMut.mutate({
                          id: tk.id,
                          observations: obsMap[tk.id] || 'Verified condition on site.',
                          lat: tk.latitude,
                          lon: tk.longitude,
                          isEmergency: Boolean(emergMap[tk.id]),
                        })
                      }
                      className="livo-gradient-btn px-4 py-1.5 rounded-full font-semibold"
                    >
                      {t('fieldOfficers.completeBtn')}
                    </button>
                  </div>
                </div>
              )}

              {tk.reports.length > 0 && (
                <div className="rounded-lg bg-white border border-emerald-200 p-2.5 text-[11px] text-emerald-900">
                  <strong>{t('fieldOfficers.latestReport')}</strong> {tk.reports[0].observations} ({formatLocalizedDateTime(tk.reports[0].submitted_at, uiLang)})
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
