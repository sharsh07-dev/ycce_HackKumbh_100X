import React, { useEffect, useMemo, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import {
  AlertTriangle,
  ClipboardList,
  Droplets,
  Filter,
  MapPin,
  Navigation,
  ShieldAlert,
  Truck,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useAppStore } from '../../stores/useAppStore';
import type { NavPageId } from '../../types';
import { formatLocalizedNumber, formatWaterVolume } from '../../i18n/localeFormatters';
import {
  type JsAlert,
  type JsCitizenReport,
  type JsDashboardSummary,
  type JsFieldTask,
  type JsRestorationProject,
  type JsTanker,
  type JsTankerTrip,
  type JsVillage,
  type JsWaterSource,
  priorityBadgeCls,
  provenanceBadge,
} from './JalSankatTypes';
import { buildGeoJsonCircleCoordinates } from './geo';

interface OverviewProps {
  summary?: JsDashboardSummary;
  alerts: JsAlert[];
  villages: JsVillage[];
  onNavigate: (page: NavPageId) => void;
}

export const JalSankatOverviewView: React.FC<OverviewProps> = ({ summary, alerts, villages, onNavigate }) => {
  const { t } = useTranslation();
  const uiLang = useAppStore((s) => s.uiLang);

  const kpis = [
    {
      label: t('dashboard.kpiVillagesMonitored'),
      value: formatLocalizedNumber(summary?.total_villages_monitored ?? 0, uiLang, 0),
      sub: `${formatLocalizedNumber(summary?.critical_shortage_villages ?? 0, uiLang, 0)} ${t('dashboard.kpiCriticalSub')}`,
      icon: MapPin,
      accent: 'text-rose-600 bg-rose-50',
      goto: 'jalsankat-demand' as NavPageId,
    },
    {
      label: t('dashboard.kpiVerifiedSources'),
      value: formatLocalizedNumber(summary?.verified_water_sources ?? 0, uiLang, 0),
      sub: `${formatWaterVolume(summary?.available_water_volume_l ?? 0, uiLang, true)} ${t('dashboard.kpiAvailableVol')}`,
      icon: Droplets,
      accent: 'text-blue-600 bg-blue-50',
      goto: 'jalsankat-sources' as NavPageId,
    },
    {
      label: t('dashboard.kpiRemainingDeficit'),
      value: formatWaterVolume(summary?.remaining_water_deficit_l ?? 0, uiLang, true),
      sub: `${formatWaterVolume(summary?.total_estimated_demand_l ?? 0, uiLang, true)} ${t('dashboard.kpiOfEssential')}`,
      icon: AlertTriangle,
      accent: 'text-amber-600 bg-amber-50',
      goto: 'jalsankat-allocation' as NavPageId,
    },
    {
      label: t('dashboard.kpiDeliveredLitres'),
      value: formatWaterVolume(summary?.total_litres_delivered ?? 0, uiLang, false),
      sub: `${formatLocalizedNumber(summary?.households_served ?? 0, uiLang, 0)} ${t('dashboard.kpiHouseholdsServed')}`,
      icon: Truck,
      accent: 'text-emerald-600 bg-emerald-50',
      goto: 'jalsankat-tankers' as NavPageId,
    },
    {
      label: t('dashboard.kpiPendingComplaints'),
      value: formatLocalizedNumber(summary?.pending_complaints ?? 0, uiLang, 0),
      sub: `${formatLocalizedNumber(summary?.completed_field_tasks ?? 0, uiLang, 0)} ${t('dashboard.kpiTasksCompleted')}`,
      icon: ClipboardList,
      accent: 'text-purple-600 bg-purple-50',
      goto: 'jalsankat-reports' as NavPageId,
    },
    {
      label: t('dashboard.kpiActiveAlerts'),
      value: formatLocalizedNumber(summary?.unresolved_emergencies ?? 0, uiLang, 0),
      sub: `${formatLocalizedNumber(summary?.sources_restored ?? 0, uiLang, 0)} ${t('dashboard.kpiSourcesRestored')}`,
      icon: ShieldAlert,
      accent: 'text-rose-700 bg-rose-50',
      goto: 'jalsankat-alerts' as NavPageId,
    },
  ];

  return (
    <div className="space-y-6">
      <div className="rounded-3xl bg-[#0E0E12] text-white p-5 sm:p-6 shadow-lg border border-white/10">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <span className="text-[11px] font-bold uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-gradient-to-r from-[#8B5CF6] via-[#EC4899] to-[#F97316] text-white">
              {t('dashboard.commandLoopBadge')}
            </span>
            <h2 className="text-xl sm:text-2xl font-extrabold !text-white mt-2 tracking-tight">
              {t('dashboard.commandLoopTitle')}
            </h2>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => onNavigate('jalsankat-reports')}
              className="px-3.5 py-1.5 rounded-full bg-white/10 hover:bg-white/20 text-white text-xs font-semibold transition"
            >
              {t('dashboard.logShortageBtn')}
            </button>
            <button
              onClick={() => onNavigate('jalsankat-allocation')}
              className="px-4 py-1.5 rounded-full bg-gradient-to-r from-[#8B5CF6] via-[#EC4899] to-[#F97316] text-white text-xs font-semibold shadow"
            >
              {t('dashboard.runOptimizerBtn')}
            </button>
          </div>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-6 gap-2 text-[11px]">
          {[
            { label: t('dashboard.step1'), target: 'jalsankat-reports' as NavPageId },
            { label: t('dashboard.step2'), target: 'jalsankat-field' as NavPageId },
            { label: t('dashboard.step3'), target: 'jalsankat-demand' as NavPageId },
            { label: t('dashboard.step4'), target: 'jalsankat-allocation' as NavPageId },
            { label: t('dashboard.step5'), target: 'jalsankat-tankers' as NavPageId },
            { label: t('dashboard.step6'), target: 'jalsankat-impact' as NavPageId },
          ].map((step) => (
            <button
              key={step.label}
              type="button"
              onClick={() => onNavigate(step.target)}
              className="rounded-xl bg-white/[0.07] hover:bg-white/[0.14] border border-white/10 px-3 py-2.5 font-semibold text-white/90 hover:text-white text-center transition"
            >
              {step.label}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <button
              key={k.label}
              onClick={() => onNavigate(k.goto)}
              className="text-start rounded-2xl bg-white border border-[#ECE2E7] p-5 hover:border-[#EC4899]/50 hover:shadow-md transition-all"
            >
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-xs font-semibold text-[#6B6670]">{k.label}</div>
                  <div className="text-2xl font-bold text-[#111116] mt-1">{k.value}</div>
                  <div className="text-xs text-[#6B6670] mt-1">{k.sub}</div>
                </div>
                <div className={`h-10 w-10 rounded-xl flex items-center justify-center ${k.accent}`}>
                  <Icon className="h-5 w-5" />
                </div>
              </div>
            </button>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-7 rounded-2xl bg-white border border-[#ECE2E7] p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-bold text-[#111116]">{t('dashboard.villageBalanceTitle')}</h3>
            <button
              onClick={() => onNavigate('jalsankat-demand')}
              className="text-xs font-semibold text-[#EC4899] hover:underline"
            >
              {t('dashboard.manageNormsLink')} →
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[#F3EAEE] text-[#6B6670] text-start">
                  <th className="py-2 pe-2 text-start">{t('villages.colName')}</th>
                  <th className="py-2 pe-2 text-start">{t('villages.colDemand')}</th>
                  <th className="py-2 pe-2 text-start">{t('villages.colSupply')}</th>
                  <th className="py-2 pe-2 text-start">{t('villages.colDeficit')}</th>
                  <th className="py-2 pe-2 text-start">{t('villages.colCoverage')}</th>
                  <th className="py-2 text-start">{t('common.priority')}</th>
                </tr>
              </thead>
              <tbody>
                {villages.map((v) => (
                  <tr key={v.id} className="border-b border-[#F9F4F6] hover:bg-[#FDF7F9]">
                    <td className="py-2.5 pe-2 font-semibold text-[#111116]">
                      {v.name} <span className="font-normal text-[#6B6670]">({v.taluka_name})</span>
                    </td>
                    <td className="py-2.5 pe-2">{formatWaterVolume(v.demand.total_essential_demand_l_day, uiLang, true)}</td>
                    <td className="py-2.5 pe-2 text-emerald-700 font-medium">
                      {formatWaterVolume(v.demand.verified_available_supply_l, uiLang, true)}
                    </td>
                    <td className="py-2.5 pe-2 text-rose-700 font-semibold">
                      {formatWaterVolume(v.demand.water_deficit_l, uiLang, true)}
                    </td>
                    <td className="py-2.5 pe-2">{formatLocalizedNumber(v.demand.coverage_pct, uiLang, 1)}%</td>
                    <td className="py-2.5">
                      <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${priorityBadgeCls(v.demand.priority_level)}`}>
                        {v.demand.priority_level} ({formatLocalizedNumber(v.demand.vulnerability_score, uiLang, 1)})
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="lg:col-span-5 rounded-2xl bg-white border border-[#ECE2E7] p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-[#111116]">{t('dashboard.activeAlertsTitle')}</h3>
            <button
              onClick={() => onNavigate('jalsankat-alerts')}
              className="text-xs font-semibold text-[#EC4899] hover:underline"
            >
              {t('dashboard.viewAllAlerts')} ({alerts.length}) →
            </button>
          </div>
          {alerts.slice(0, 4).map((a) => (
            <div key={a.id} className="rounded-xl border border-[#ECE2E7] bg-[#FDF7F9] p-3 text-xs space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-bold text-[#111116]">{a.location_label}</span>
                <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${priorityBadgeCls(a.severity)}`}>
                  {a.severity}
                </span>
              </div>
              <p className="text-[#524E57]">{a.reason}</p>
              <div className="text-[11px] text-[#6B6670] font-medium">
                {t('notifications.recommendedAction')} {a.recommended_action}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

interface CrisisMapProps {
  villages: JsVillage[];
  sources: JsWaterSource[];
  reports: JsCitizenReport[];
  tankers: JsTanker[];
  trips: JsTankerTrip[];
  tasks: JsFieldTask[];
  restorations: JsRestorationProject[];
}

export const JalSankatCrisisMapView: React.FC<CrisisMapProps> = ({
  villages,
  sources,
  reports,
  tankers,
  trips,
  tasks,
  restorations,
}) => {
  const { t } = useTranslation();
  const uiLang = useAppStore((s) => s.uiLang);
  const mapEl = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  const [showVillages, setShowVillages] = useState(true);
  const [showSources, setShowSources] = useState(true);
  const [showReports, setShowReports] = useState(true);
  const [showTankers, setShowTankers] = useState(true);
  const [showRoutes, setShowRoutes] = useState(true);
  const [severityFilter, setSeverityFilter] = useState<string>('ALL');
  const [selectedFeature, setSelectedFeature] = useState<{ title: string; subtitle: string; provenance: string; details: Record<string, string> } | null>(null);

  useEffect(() => {
    if (!mapEl.current || mapRef.current) return;
    const map = L.map(mapEl.current, { center: [20.12, 78.55], zoom: 9, preferCanvas: true });
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 18,
    }).addTo(map);
    layerGroupRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  const filteredVillages = useMemo(
    () => (severityFilter === 'ALL' ? villages : villages.filter((v) => v.demand.priority_level === severityFilter)),
    [villages, severityFilter]
  );

  useEffect(() => {
    const group = layerGroupRef.current;
    if (!group) return;
    group.clearLayers();

    if (showVillages) {
      filteredVillages.forEach((v) => {
        const col =
          v.demand.priority_level === 'CRITICAL'
            ? '#E11D48'
            : v.demand.priority_level === 'HIGH'
              ? '#EA580C'
              : '#D97706';

        const ring = buildGeoJsonCircleCoordinates(v.latitude, v.longitude, 2.5);
        L.polygon(ring, { color: col, weight: 1.5, dashArray: '4 4', fillColor: col, fillOpacity: 0.12 }).addTo(group);

        L.circleMarker([v.latitude, v.longitude], {
          radius: 9,
          color: '#111116',
          weight: 2,
          fillColor: col,
          fillOpacity: 0.9,
        })
          .bindTooltip(`${v.name} · ${t('villages.colDeficit')} ${formatWaterVolume(v.demand.water_deficit_l, uiLang, true)} [${v.demand.priority_level}]`)
          .on('click', () =>
            setSelectedFeature({
              title: `${v.name} (${v.taluka_name}) [${v.village_code}]`,
              subtitle: `${t('villages.colName')} · ${v.demand.priority_level}`,
              provenance: v.data_provenance,
              details: {
                [t('villages.population')]: `${formatLocalizedNumber(v.population, uiLang, 0)} (${formatLocalizedNumber(v.households, uiLang, 0)})`,
                [t('demand.essentialDemand')]: formatWaterVolume(v.demand.total_essential_demand_l_day, uiLang),
                [t('villages.colSupply')]: formatWaterVolume(v.demand.verified_available_supply_l, uiLang),
                [t('villages.colDeficit')]: `${formatWaterVolume(v.demand.water_deficit_l, uiLang)} (${v.demand.coverage_pct}%)`,
              },
            })
          )
          .addTo(group);
      });
    }

    if (showSources) {
      sources.forEach((s) => {
        const col =
          s.verification_status !== 'VERIFIED'
            ? '#9CA3AF'
            : s.operational_status === 'AVAILABLE'
              ? '#2563EB'
              : s.operational_status === 'LIMITED'
                ? '#0284C7'
                : '#78716C';

        L.circleMarker([s.latitude, s.longitude], {
          radius: 8,
          color: '#FFFFFF',
          weight: 2,
          fillColor: col,
          fillOpacity: 0.95,
        })
          .bindTooltip(`${s.name} · ${s.operational_status} (${s.verification_status})`)
          .on('click', () =>
            setSelectedFeature({
              title: `${s.name} [${s.source_code}]`,
              subtitle: `${t('waterSources.sourceType')}: ${t(`waterSources.types.${s.source_type}`, s.source_type)} (${s.operational_status})`,
              provenance: s.data_provenance,
              details: {
                [t('common.status')]: `${s.verification_status} · ${s.water_quality_status}`,
                [t('waterSources.availableVol')]: s.available_volume_l !== null && s.available_volume_l !== undefined ? formatWaterVolume(s.available_volume_l, uiLang) : '—',
                [t('waterSources.eligible')]: s.eligible_for_drinking_allocation ? t('waterSources.eligible') : t('waterSources.blocked'),
              },
            })
          )
          .addTo(group);
      });
    }

    if (showReports) {
      reports.forEach((r) => {
        L.circleMarker([r.latitude, r.longitude], {
          radius: 6,
          color: '#7C3AED',
          weight: 2,
          fillColor: '#F472B6',
          fillOpacity: 0.9,
        })
          .bindTooltip(`${r.complaint_code} · ${r.status}`)
          .on('click', () =>
            setSelectedFeature({
              title: `${r.complaint_code} · ${r.village_name}`,
              subtitle: `${t(`complaints.categories.${r.category}`, r.category)} (${r.status})`,
              provenance: r.data_provenance,
              details: {
                [t('complaints.affectedHouseholds')]: String(r.affected_households),
                [t('complaints.estRequirementL')]: formatWaterVolume(r.estimated_requirement_l, uiLang),
                [t('complaints.description')]: r.translated_description || r.description,
              },
            })
          )
          .addTo(group);
      });
    }

    if (showTankers) {
      tankers.forEach((tk) => {
        L.circleMarker([tk.current_lat, tk.current_lon], {
          radius: 7,
          color: '#0E0E12',
          weight: 2,
          fillColor: '#10B981',
          fillOpacity: 0.95,
        })
          .bindTooltip(`${tk.registration_no} (${tk.gps_mode})`)
          .on('click', () =>
            setSelectedFeature({
              title: tk.registration_no,
              subtitle: `${tk.operator_name} · ${formatWaterVolume(tk.capacity_l, uiLang)}`,
              provenance: tk.gps_mode,
              details: {
                [t('common.status')]: tk.is_available ? t('tankers.available') : t('tankers.onTrip'),
                [t('tankers.gpsModeLabel')]: tk.gps_mode,
              },
            })
          )
          .addTo(group);
      });
    }

    if (showRoutes) {
      trips.forEach((tr) => {
        if (tr.source_lat && tr.source_lon && tr.village_lat && tr.village_lon) {
          L.polyline(
            [
              [tr.source_lat, tr.source_lon],
              [tr.village_lat, tr.village_lon],
            ],
            {
              color: tr.status === 'VERIFIED' ? '#059669' : '#EC4899',
              weight: 3,
              dashArray: tr.status === 'VERIFIED' ? undefined : '6 6',
            }
          )
            .bindTooltip(`${tr.trip_code}: ${tr.source_name} → ${tr.village_name} (${tr.distance_km} km, ${tr.status})`)
            .addTo(group);
        }
      });
    }
  }, [filteredVillages, sources, reports, tankers, trips, showVillages, showSources, showReports, showTankers, showRoutes, uiLang, t]);

  return (
    <div className="space-y-4">
      <div className="rounded-2xl bg-white border border-[#ECE2E7] p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-bold text-[#111116] flex items-center gap-1">
            <Filter className="h-3.5 w-3.5 text-[#EC4899]" /> {t('dashboard.mapLayers')}
          </span>
          {[
            [t('dashboard.layerVillages'), showVillages, setShowVillages],
            [t('dashboard.layerSources'), showSources, setShowSources],
            [t('dashboard.layerReports'), showReports, setShowReports],
            [t('dashboard.layerTankers'), showTankers, setShowTankers],
            [t('dashboard.layerRoutes'), showRoutes, setShowRoutes],
          ].map(([label, val, setter]: any) => (
            <button
              key={label}
              onClick={() => setter(!val)}
              className={`px-3 py-1 rounded-full border font-semibold transition ${
                val ? 'bg-[#0E0E12] text-white border-[#0E0E12]' : 'bg-[#FDF7F9] text-[#6B6670] border-[#ECE2E7]'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <select
          value={severityFilter}
          onChange={(e) => setSeverityFilter(e.target.value)}
          className="px-3 py-1.5 rounded-full border border-[#ECE2E7] bg-[#FDF7F9] text-xs font-semibold text-[#111116]"
        >
          <option value="ALL">{t('dashboard.allSeverityTiers')}</option>
          <option value="CRITICAL">{t('dashboard.criticalOnly')}</option>
          <option value="HIGH">{t('dashboard.highOnly')}</option>
          <option value="MODERATE">{t('dashboard.moderateOnly')}</option>
        </select>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8 rounded-2xl overflow-hidden border border-[#ECE2E7] bg-white shadow-sm relative">
          <div ref={mapEl} className="h-[460px] w-full z-10" />
          <div className="px-4 py-2.5 bg-[#FDF7F9] border-t border-[#ECE2E7] flex flex-wrap gap-4 text-[11px] text-[#524E57]">
            <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-rose-600" /> {t('dashboard.legendCritical')}</span>
            <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-blue-600" /> {t('dashboard.legendVerifiedSource')}</span>
            <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-gray-400" /> {t('dashboard.legendUnverifiedSource')}</span>
            <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-pink-400" /> {t('dashboard.legendReport')}</span>
            <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> {t('dashboard.legendTanker')}</span>
          </div>
        </div>

        <div className="lg:col-span-4 rounded-2xl bg-white border border-[#ECE2E7] p-5 space-y-4">
          {selectedFeature ? (
            <>
              <div className="space-y-1">
                <span className={`inline-block px-2 py-0.5 rounded-full border text-[10px] font-bold ${provenanceBadge(selectedFeature.provenance).cls}`}>
                  {provenanceBadge(selectedFeature.provenance).label}
                </span>
                <h3 className="text-base font-bold text-[#111116]">{selectedFeature.title}</h3>
                <p className="text-xs text-[#6B6670]">{selectedFeature.subtitle}</p>
              </div>
              <div className="space-y-2 border-t border-[#F3EAEE] pt-3 text-xs">
                {Object.entries(selectedFeature.details).map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-2">
                    <span className="text-[#6B6670]">{k}</span>
                    <span className="font-semibold text-[#111116] text-end">{v}</span>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="h-full flex flex-col justify-center items-center text-center text-xs text-[#6B6670] py-12 space-y-2">
              <Navigation className="h-8 w-8 text-[#EC4899]/60" />
              <div className="font-semibold text-[#111116]">{t('dashboard.clickMarkerTitle')}</div>
              <p>{t('dashboard.clickMarkerDesc')}</p>
              <div className="pt-2 text-[11px] text-[#6B6670]">
                {t('navigation.field')}: {tasks.length} · {t('navigation.restoration')}: {restorations.length}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
