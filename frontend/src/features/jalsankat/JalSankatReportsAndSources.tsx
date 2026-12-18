import React, { useEffect, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { CloudOff, Download, PlusCircle, UploadCloud, Wifi } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { jalsankatDownload, jalsankatFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import { formatWaterVolume } from '../../i18n/localeFormatters';
import {
  type JsCitizenReport,
  type JsVillage,
  type JsWaterSource,
  isFieldRole,
  isWaterRole,
  priorityBadgeCls,
  provenanceBadge,
} from './JalSankatTypes';
import { DynamicTranslatedBlock } from './DynamicTranslatedBlock';
import { VoiceComplaintWidget, speakMultilingualText } from './VoiceComplaintWidget';
import { LanguageTranslatorMenu } from '../../components/LanguageTranslatorMenu';

const OFFLINE_KEY = 'jalsankat_offline_drafts_v1';

interface ReportsProps {
  reports: JsCitizenReport[];
  villages: JsVillage[];
  officers: Array<{ id: string; username: string; full_name: string; role: string }>;
}

export const JalSankatCitizenReportsView: React.FC<ReportsProps> = ({ reports, villages, officers }) => {
  const { t } = useTranslation();
  const user = useAppStore((s) => s.user);
  const uiLang = useAppStore((s) => s.uiLang);
  const qc = useQueryClient();
  const canReview = isFieldRole(user?.role);

  const [villageId, setVillageId] = useState(villages[0]?.id || '');
  const [category, setCategory] = useState('drinking_shortage');
  const [households, setHouseholds] = useState(40);
  const [reqLitres, setReqLitres] = useState(12000);
  const [desc, setDesc] = useState('');
  const [photoUrl, setPhotoUrl] = useState('');
  const [offlineMode, setOfflineMode] = useState(!navigator.onLine);
  const [offlineQueue, setOfflineQueue] = useState<any[]>(() => {
    try {
      return JSON.parse(localStorage.getItem(OFFLINE_KEY) || '[]');
    } catch {
      return [];
    }
  });
  const [msg, setMsg] = useState<string | null>(null);
  const [rejectId, setRejectId] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState('');
  const [selectedOfficer, setSelectedOfficer] = useState(officers.find((o) => o.role === 'field_officer')?.id || '');

  useEffect(() => {
    const onOnline = () => setOfflineMode(false);
    const onOffline = () => setOfflineMode(true);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, []);

  const submitMut = useMutation({
    mutationFn: (payload: any) =>
      jalsankatFetch('/reports', { method: 'POST', body: JSON.stringify(payload) }),
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
      setDesc('');
      setPhotoUrl('');
      const notice = d.duplicate_of_id
        ? `${d.complaint_code} (${t('complaints.possibleDuplicate')})`
        : `${d.complaint_code} — ${t('complaints.submit')}`;
      setMsg(notice);
      void speakMultilingualText(notice, uiLang);
    },
    onError: (e: any) => setMsg(`${t('errors.backendSync')}: ${e.message}`),
  });

  const syncMut = useMutation({
    mutationFn: (drafts: any[]) =>
      jalsankatFetch('/reports/sync-offline', { method: 'POST', body: JSON.stringify(drafts) }),
    onSuccess: (d) => {
      localStorage.removeItem(OFFLINE_KEY);
      setOfflineQueue([]);
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
      setMsg(`${d.synced_count} ${t('complaints.offlineSynced')}`);
    },
  });

  const statusMut = useMutation({
    mutationFn: ({ id, status, reason, officerId }: any) =>
      jalsankatFetch(`/reports/${id}/status`, {
        method: 'PATCH',
        body: JSON.stringify({
          status,
          rejection_reason: reason || '',
          assigned_officer_id: officerId || undefined,
        }),
      }),
    onSuccess: () => {
      setRejectId(null);
      setRejectReason('');
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
    },
    onError: (e: any) => setMsg(`${t('errors.backendSync')}: ${e.message}`),
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const vil = villages.find((v) => v.id === villageId) || villages[0];
    const payload = {
      reporter_name: user?.full_name || 'Citizen Reporter',
      reporter_phone: '9822001122',
      village_id: vil?.id,
      village_name: vil?.name || 'Wani Pimpri',
      district_name: vil?.district_name || 'Yavatmal',
      latitude: vil?.latitude || 20.0642,
      longitude: vil?.longitude || 78.9514,
      category,
      affected_households: Number(households),
      estimated_requirement_l: Number(reqLitres),
      description: desc,
      original_language: uiLang,
      photo_url: photoUrl,
      is_offline_sync: false,
    };
    if (offlineMode) {
      const next = [...offlineQueue, payload];
      localStorage.setItem(OFFLINE_KEY, JSON.stringify(next));
      setOfflineQueue(next);
      setDesc('');
      setMsg(`${t('complaints.saveOffline')} (${next.length})`);
      return;
    }
    submitMut.mutate(payload);
  }

  return (
    <div className="space-y-6">
      {msg && (
        <div className="rounded-2xl border border-[#DDD6FE] bg-[#F5F3FF] px-4 py-3 text-xs font-semibold text-[#5B21B6] flex items-center justify-between">
          <span>{msg}</span>
          <button onClick={() => setMsg(null)} className="underline">{t('common.dismiss')}</button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <form onSubmit={handleSubmit} className="lg:col-span-5 rounded-2xl bg-white border border-[#ECE2E7] p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-[#111116]">{t('complaints.formTitle')}</h3>
            <div className="flex items-center gap-1.5">
              <LanguageTranslatorMenu />
              <button
                type="button"
                onClick={() => setOfflineMode((v) => !v)}
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-bold border ${
                  offlineMode ? 'bg-amber-50 text-amber-800 border-amber-300' : 'bg-emerald-50 text-emerald-800 border-emerald-200'
                }`}
              >
                {offlineMode ? <CloudOff className="h-3 w-3" /> : <Wifi className="h-3 w-3" />}
                {offlineMode ? t('common.offlineStatus') : t('common.onlineStatus')}
              </button>
            </div>
          </div>

          <p className="text-[11px] text-[#6B6670]">{t('citizens.voiceBanner')} {t('citizens.privacyNote')}</p>

          <VoiceComplaintWidget
            langCode={uiLang}
            currentText={desc}
            onTextChange={setDesc}
            onCategorySuggested={(cat) => setCategory(cat)}
          />

          <div className="grid grid-cols-2 gap-3 text-xs">
            <div>
              <label className="block font-semibold text-[#524E57] mb-1">{t('complaints.affectedVillage')}</label>
              <select
                value={villageId}
                onChange={(e) => setVillageId(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]"
              >
                {villages.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name} ({v.taluka_name})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-semibold text-[#524E57] mb-1">{t('complaints.shortageCategory')}</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]"
              >
                <option value="drinking_shortage">{t('complaints.categories.drinking_shortage')}</option>
                <option value="dry_well">{t('complaints.categories.dry_well')}</option>
                <option value="failed_borewell">{t('complaints.categories.failed_borewell')}</option>
                <option value="damaged_pipeline">{t('complaints.categories.damaged_pipeline')}</option>
                <option value="tanker_request">{t('complaints.categories.tanker_request')}</option>
                <option value="agri_emergency">{t('complaints.categories.agri_emergency')}</option>
                <option value="livestock_shortage">{t('complaints.categories.livestock_shortage')}</option>
              </select>
            </div>
            <div>
              <label className="block font-semibold text-[#524E57] mb-1">{t('complaints.affectedHouseholds')}</label>
              <input
                type="number"
                min={1}
                value={households}
                onChange={(e) => setHouseholds(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]"
              />
            </div>
            <div>
              <label className="block font-semibold text-[#524E57] mb-1">{t('complaints.estRequirementL')}</label>
              <input
                type="number"
                min={500}
                step={500}
                value={reqLitres}
                onChange={(e) => setReqLitres(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]"
              />
            </div>
          </div>

          <div className="text-xs">
            <label className="block font-semibold text-[#524E57] mb-1">{t('voice.reviewTranscript')} — {t('complaints.description')}</label>
            <textarea
              required
              rows={3}
              value={desc}
              onChange={(e) => setDesc(e.target.value)}
              placeholder={t('complaints.descriptionPlaceholder')}
              className="w-full px-3 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]"
            />
          </div>

          <div className="text-xs">
            <label className="block font-semibold text-[#524E57] mb-1">{t('complaints.photoUrl')}</label>
            <input
              type="text"
              value={photoUrl}
              onChange={(e) => setPhotoUrl(e.target.value)}
              placeholder="https://..."
              className="w-full px-3 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]"
            />
          </div>

          <div className="flex flex-wrap gap-2 pt-1">
            <button
              type="submit"
              disabled={submitMut.isPending}
              className="livo-gradient-btn px-4 py-2 rounded-full text-xs font-semibold flex items-center gap-1.5"
            >
              <PlusCircle className="h-3.5 w-3.5" />
              {offlineMode ? t('complaints.saveOffline') : submitMut.isPending ? t('complaints.submitting') : t('complaints.submit')}
            </button>
            {offlineQueue.length > 0 && (
              <button
                type="button"
                onClick={() => syncMut.mutate(offlineQueue)}
                className="px-4 py-2 rounded-full bg-[#0E0E12] text-white text-xs font-semibold"
              >
                {t('complaints.syncOffline')} ({offlineQueue.length})
              </button>
            )}
          </div>
        </form>

        <div className="lg:col-span-7 rounded-2xl bg-white border border-[#ECE2E7] p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-[#111116]">{t('complaints.queueTitle')} ({reports.length})</h3>
            {canReview && (
              <select
                value={selectedOfficer}
                onChange={(e) => setSelectedOfficer(e.target.value)}
                className="px-2.5 py-1 rounded-full border border-[#ECE2E7] bg-[#FDF7F9] text-[11px] font-semibold"
              >
                <option value="">{t('complaints.assignOfficer')}</option>
                {officers.filter((o) => o.role === 'field_officer').map((o) => (
                  <option key={o.id} value={o.id}>{o.full_name}</option>
                ))}
              </select>
            )}
          </div>

          <div className="space-y-2.5 max-h-[560px] overflow-y-auto pe-1">
            {reports.map((r) => (
              <div key={r.id} className="rounded-xl border border-[#ECE2E7] bg-[#FDF7F9] p-3.5 text-xs space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-[#111116]">{r.complaint_code}</span>
                    <span className="text-[#6B6670]">· {r.village_name}</span>
                    {r.duplicate_of_id && (
                      <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 border border-amber-200 text-[10px] font-bold">
                        {t('complaints.possibleDuplicate')}
                      </span>
                    )}
                    {r.is_offline_sync && (
                      <span className="px-2 py-0.5 rounded-full bg-blue-100 text-blue-800 text-[10px] font-bold">
                        {t('complaints.offlineSynced')}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => jalsankatDownload(`/exports/receipt.pdf?kind=complaint&id=${r.id}&lang=${uiLang}`, `receipt_${r.complaint_code}_${uiLang}.pdf`)}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-white border border-[#ECE2E7] text-[10px] font-semibold hover:border-[#EC4899]"
                    >
                      <Download className="h-3 w-3" /> {t('complaints.downloadReceipt')}
                    </button>
                    <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${priorityBadgeCls(r.status === 'RESOLVED' ? 'LOW' : 'HIGH')}`}>
                      {r.status}
                    </span>
                  </div>
                </div>

                <DynamicTranslatedBlock
                  entityType="citizen_report"
                  entityId={r.id}
                  originalText={r.description}
                  originalLanguage={r.original_language || 'en'}
                  translatedText={r.translated_description}
                  translationProvider={r.translation_provider}
                  translationStatus={r.translation_status}
                />

                <div className="flex flex-wrap items-center justify-between text-[11px] text-[#6B6670]">
                  <span>
                    {t(`complaints.categories.${r.category}`, r.category)} · {r.affected_households} ({formatWaterVolume(r.estimated_requirement_l, uiLang)}) · {r.reporter_name_masked}
                  </span>
                  {canReview && r.status !== 'RESOLVED' && r.status !== 'REJECTED' && (
                    <div className="flex flex-wrap gap-1.5 mt-1 sm:mt-0">
                      <button
                        onClick={() => statusMut.mutate({ id: r.id, status: 'VERIFIED', officerId: selectedOfficer })}
                        className="px-2.5 py-1 rounded-full bg-emerald-600 text-white font-semibold hover:bg-emerald-700"
                      >
                        {t('complaints.verify')}
                      </button>
                      <button
                        onClick={() => statusMut.mutate({ id: r.id, status: 'ASSIGNED', officerId: selectedOfficer })}
                        className="px-2.5 py-1 rounded-full bg-[#0E0E12] text-white font-semibold"
                      >
                        {t('complaints.assignFieldCheck')}
                      </button>
                      <button
                        onClick={() => setRejectId(r.id)}
                        className="px-2.5 py-1 rounded-full bg-rose-100 text-rose-800 font-semibold"
                      >
                        {t('complaints.reject')}
                      </button>
                    </div>
                  )}
                </div>
                {r.rejection_reason && (
                  <div className="text-[11px] text-rose-700 font-medium">{r.rejection_reason}</div>
                )}
                {rejectId === r.id && (
                  <div className="flex gap-2 pt-1">
                    <input
                      value={rejectReason}
                      onChange={(e) => setRejectReason(e.target.value)}
                      placeholder={t('complaints.rejectPlaceholder')}
                      className="flex-1 px-2.5 py-1 rounded-lg border border-rose-300 bg-white text-xs"
                    />
                    <button
                      onClick={() => statusMut.mutate({ id: r.id, status: 'REJECTED', reason: rejectReason })}
                      className="px-3 py-1 rounded-lg bg-rose-600 text-white font-semibold"
                    >
                      {t('complaints.confirmReject')}
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};

interface SourcesProps {
  sources: JsWaterSource[];
  villages: JsVillage[];
}

export const JalSankatWaterSourcesView: React.FC<SourcesProps> = ({ sources, villages }) => {
  const { t } = useTranslation();
  const user = useAppStore((s) => s.user);
  const uiLang = useAppStore((s) => s.uiLang);
  const qc = useQueryClient();
  const canEdit = isWaterRole(user?.role) || user?.role === 'field_officer';

  const [statusFilter, setStatusFilter] = useState('ALL');
  const [name, setName] = useState('');
  const [type, setType] = useState('gov_well');
  const [villageId, setVillageId] = useState(villages[0]?.id || '');
  const [capL, setCapL] = useState(80000);
  const [availL, setAvailL] = useState(45000);
  const [sustL, setSustL] = useState(25000);
  const [quality, setQuality] = useState('POTABLE');
  const [notice, setNotice] = useState<string | null>(null);

  const createMut = useMutation({
    mutationFn: (payload: any) =>
      jalsankatFetch('/water-sources', { method: 'POST', body: JSON.stringify(payload) }),
    onSuccess: (s) => {
      setName('');
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
      setNotice(`${s.source_code} (${s.verification_status})`);
    },
    onError: (e: any) => setNotice(`${t('errors.backendSync')}: ${e.message}`),
  });

  const patchMut = useMutation({
    mutationFn: ({ id, body }: { id: string; body: any }) =>
      jalsankatFetch(`/water-sources/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    onSuccess: (s) => {
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
      setNotice(`${s.name}: ${s.operational_status} (${s.verification_status})`);
    },
    onError: (e: any) => setNotice(`${t('errors.backendSync')}: ${e.message}`),
  });

  async function handleCsvUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    if (!f) return;
    const fd = new FormData();
    fd.append('file', f);
    try {
      const res = await jalsankatFetch('/water-sources/import-csv', { method: 'POST', body: fd });
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
      setNotice(`${res.imported} (${res.note})`);
    } catch (err: any) {
      setNotice(`${err.message}`);
    }
  }

  const filtered = statusFilter === 'ALL' ? sources : sources.filter((s) => s.operational_status === statusFilter);

  return (
    <div className="space-y-5">
      {notice && (
        <div className="rounded-2xl border border-[#DDD6FE] bg-[#F5F3FF] px-4 py-3 text-xs font-semibold text-[#5B21B6] flex justify-between">
          <span>{notice}</span>
          <button onClick={() => setNotice(null)} className="underline">{t('common.dismiss')}</button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {canEdit && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const vil = villages.find((v) => v.id === villageId) || villages[0];
              createMut.mutate({
                name,
                source_type: type,
                village_id: vil?.id,
                district_name: vil?.district_name || 'Yavatmal',
                taluka_name: vil?.taluka_name || 'Wani',
                latitude: (vil?.latitude || 20.064) + 0.008,
                longitude: (vil?.longitude || 78.951) - 0.006,
                total_capacity_l: Number(capL),
                available_volume_l: Number(availL),
                sustainable_limit_l_day: Number(sustL),
                water_quality_status: quality,
                operational_status: availL > 0 ? 'AVAILABLE' : 'DRY',
                verification_status: 'VERIFIED',
                data_provenance: 'FIELD_VERIFIED',
              });
            }}
            className="lg:col-span-4 rounded-2xl bg-white border border-[#ECE2E7] p-5 space-y-3 text-xs"
          >
            <h3 className="text-sm font-bold text-[#111116]">{t('waterSources.registerTitle')}</h3>
            <div>
              <label className="block font-semibold text-[#524E57] mb-1">{t('waterSources.sourceName')}</label>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block font-semibold text-[#524E57] mb-1">{t('waterSources.sourceType')}</label>
                <select value={type} onChange={(e) => setType(e.target.value)} className="w-full px-2.5 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]">
                  <option value="gov_well">{t('waterSources.types.gov_well')}</option>
                  <option value="public_borewell">{t('waterSources.types.public_borewell')}</option>
                  <option value="authorized_private_well">{t('waterSources.types.authorized_private_well')}</option>
                  <option value="filling_station">{t('waterSources.types.filling_station')}</option>
                  <option value="storage_tank">{t('waterSources.types.storage_tank')}</option>
                  <option value="reservoir">{t('waterSources.types.reservoir')}</option>
                  <option value="village_pond">{t('waterSources.types.village_pond')}</option>
                </select>
              </div>
              <div>
                <label className="block font-semibold text-[#524E57] mb-1">{t('waterSources.waterQuality')}</label>
                <select value={quality} onChange={(e) => setQuality(e.target.value)} className="w-full px-2.5 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]">
                  <option value="POTABLE">POTABLE</option>
                  <option value="NON_POTABLE_AGRI">NON-POTABLE</option>
                  <option value="UNTESTED">UNTESTED</option>
                </select>
              </div>
              <div>
                <label className="block font-semibold text-[#524E57] mb-1">{t('waterSources.availableVol')}</label>
                <input type="number" min={0} value={availL} onChange={(e) => setAvailL(Number(e.target.value))} className="w-full px-2.5 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]" />
              </div>
              <div>
                <label className="block font-semibold text-[#524E57] mb-1">{t('waterSources.sustainableLimit')}</label>
                <input type="number" min={0} value={sustL} onChange={(e) => setSustL(Number(e.target.value))} className="w-full px-2.5 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]" />
              </div>
            </div>
            <div>
              <label className="block font-semibold text-[#524E57] mb-1">{t('waterSources.nearestVillage')}</label>
              <select value={villageId} onChange={(e) => setVillageId(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-[#ECE2E7] bg-[#FDF7F9]">
                {villages.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
              </select>
            </div>
            <button type="submit" disabled={createMut.isPending} className="livo-gradient-btn w-full py-2 rounded-full font-semibold">
              {t('waterSources.saveBtn')}
            </button>

            <label className="mt-2 flex items-center justify-center gap-2 px-3 py-2 rounded-xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] cursor-pointer text-[11px] font-semibold text-[#475569] hover:border-[#EC4899]">
              <UploadCloud className="h-4 w-4" />
              {t('waterSources.csvUploadBtn')}
              <input type="file" accept=".csv" onChange={handleCsvUpload} className="hidden" />
            </label>
          </form>
        )}

        <div className={`${canEdit ? 'lg:col-span-8' : 'lg:col-span-12'} rounded-2xl bg-white border border-[#ECE2E7] p-5 space-y-3`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-[#111116]">{t('waterSources.registryTitle')} ({filtered.length})</h3>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-3 py-1 rounded-full border border-[#ECE2E7] bg-[#FDF7F9] text-xs font-semibold"
            >
              <option value="ALL">{t('waterSources.allStatuses')}</option>
              <option value="AVAILABLE">AVAILABLE</option>
              <option value="LIMITED">LIMITED</option>
              <option value="DAMAGED">DAMAGED</option>
              <option value="DRY">DRY</option>
              <option value="UNVERIFIED">UNVERIFIED</option>
            </select>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-h-[470px] overflow-y-auto pe-1">
            {filtered.map((s) => {
              const prov = provenanceBadge(s.data_provenance);
              return (
                <div key={s.id} className="rounded-xl border border-[#ECE2E7] bg-[#FDF7F9] p-3.5 text-xs space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="font-bold text-[#111116]">{s.name}</div>
                      <div className="text-[11px] text-[#6B6670]">{s.source_code} · {t(`waterSources.types.${s.source_type}`, s.source_type)}</div>
                    </div>
                    <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${prov.cls}`}>{prov.label}</span>
                  </div>
                  <div className="grid grid-cols-2 gap-1 text-[11px]">
                    <span>{t('waterSources.availableVol')}: <strong>{s.available_volume_l !== null && s.available_volume_l !== undefined ? formatWaterVolume(s.available_volume_l, uiLang) : '—'}</strong></span>
                    <span>{t('waterSources.sustainableLimit')}: <strong>{s.sustainable_limit_l_day ? formatWaterVolume(s.sustainable_limit_l_day, uiLang) : '—'}</strong></span>
                    <span>{t('waterSources.waterQuality')}: <strong>{s.water_quality_status}</strong></span>
                    <span>{t('waterSources.eligible')}: <strong className={s.eligible_for_drinking_allocation ? 'text-emerald-700' : 'text-rose-700'}>{s.eligible_for_drinking_allocation ? t('waterSources.eligible') : t('waterSources.blocked')}</strong></span>
                  </div>
                  {canEdit && (
                    <div className="flex flex-wrap gap-1.5 pt-1 border-t border-[#ECE2E7]">
                      {s.verification_status !== 'VERIFIED' && (
                        <button
                          onClick={() => patchMut.mutate({ id: s.id, body: { verification_status: 'VERIFIED', available_volume_l: s.available_volume_l || 30000, operational_status: 'LIMITED' } })}
                          className="px-2.5 py-1 rounded-full bg-emerald-600 text-white text-[10px] font-semibold"
                        >
                          {t('waterSources.verifyBtn')}
                        </button>
                      )}
                      {s.operational_status !== 'DAMAGED' && (
                        <button
                          onClick={() => patchMut.mutate({ id: s.id, body: { operational_status: 'DAMAGED', notes: 'Marked damaged during field review' } })}
                          className="px-2.5 py-1 rounded-full bg-rose-100 text-rose-800 text-[10px] font-semibold"
                        >
                          {t('waterSources.markDamagedBtn')}
                        </button>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
};
