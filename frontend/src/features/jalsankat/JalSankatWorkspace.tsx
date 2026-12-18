import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlertCircle, Moon, ShieldAlert, Sun } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { jalsankatFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import type { NavPageId } from '../../types';
import { JalSankatAllocationView, JalSankatVillageDemandView } from './JalSankatDemandAndAllocation';
import { JalSankatCrisisMapView, JalSankatOverviewView } from './JalSankatOverviewAndMap';
import { JalSankatCitizenReportsView, JalSankatWaterSourcesView } from './JalSankatReportsAndSources';
import {
  JalSankatAdminView,
  JalSankatAlertsView,
  JalSankatImpactView,
  JalSankatRestorationView,
} from './JalSankatRestorationsAlertsImpact';
import { JalSankatFieldOfficersView, JalSankatTankersView } from './JalSankatTankersAndField';
import type {
  JsAlert,
  JsAllocationPlan,
  JsCitizenReport,
  JsDashboardSummary,
  JsFieldTask,
  JsRestorationProject,
  JsTanker,
  JsTankerTrip,
  JsVillage,
  JsWaterSource,
} from './JalSankatTypes';
import { VIDARBHA_DISTRICTS_ALL } from './geo';

interface WorkspaceProps {
  activePage: NavPageId;
  onNavigate: (page: NavPageId) => void;
}

export const JalSankatWorkspace: React.FC<WorkspaceProps> = ({ activePage, onNavigate }) => {
  const { t } = useTranslation();
  const user = useAppStore((s) => s.user);
  const uiLang = useAppStore((s) => s.uiLang);
  const setUiLang = useAppStore((s) => s.setUiLang);
  const [district, setDistrict] = useState<string>('Yavatmal');
  const [commandDark, setCommandDark] = useState(false);

  const qDist = district === 'ALL' ? '' : `?district=${encodeURIComponent(district)}`;
  const qDistLang = district === 'ALL' ? `?lang=${encodeURIComponent(uiLang)}` : `?district=${encodeURIComponent(district)}&lang=${encodeURIComponent(uiLang)}`;

  const { data: langMeta } = useQuery<{ bhashini_status?: { configured?: boolean } }>({
    queryKey: ['jalsankat', 'languages'],
    queryFn: () => jalsankatFetch('/languages'),
    enabled: Boolean(user),
  });

  const { data: summary, isLoading: loadingSummary, error: summaryErr } = useQuery<JsDashboardSummary>({
    queryKey: ['jalsankat', 'summary', district],
    queryFn: () => jalsankatFetch(`/dashboard/summary${qDist}`),
    enabled: Boolean(user),
  });

  const { data: villagesRes } = useQuery<{ items: JsVillage[] }>({
    queryKey: ['jalsankat', 'villages', district, uiLang],
    queryFn: () => jalsankatFetch(`/villages${qDistLang}`),
    enabled: Boolean(user),
  });

  const { data: sourcesRes } = useQuery<{ items: JsWaterSource[] }>({
    queryKey: ['jalsankat', 'sources', district],
    queryFn: () => jalsankatFetch(`/water-sources${qDist}`),
    enabled: Boolean(user),
  });

  const { data: reportsRes } = useQuery<{ items: JsCitizenReport[] }>({
    queryKey: ['jalsankat', 'reports', district, uiLang],
    queryFn: () => jalsankatFetch(`/reports${qDistLang}`),
    enabled: Boolean(user),
  });

  const { data: allocRes } = useQuery<{ items: JsAllocationPlan[] }>({
    queryKey: ['jalsankat', 'allocations', district],
    queryFn: () => jalsankatFetch(`/allocations${qDist}`),
    enabled: Boolean(user),
  });

  const { data: tankersRes } = useQuery<{ items: JsTanker[] }>({
    queryKey: ['jalsankat', 'tankers', district],
    queryFn: () => jalsankatFetch(`/tankers${qDist}`),
    enabled: Boolean(user),
  });

  const { data: tripsRes } = useQuery<{ items: JsTankerTrip[] }>({
    queryKey: ['jalsankat', 'trips', district],
    queryFn: () => jalsankatFetch(`/tanker-trips${qDist}`),
    enabled: Boolean(user),
  });

  const { data: tasksRes } = useQuery<{ items: JsFieldTask[] }>({
    queryKey: ['jalsankat', 'tasks', district],
    queryFn: () => jalsankatFetch(`/field-tasks${qDist}`),
    enabled: Boolean(user),
    retry: false,
  });

  const { data: restRes } = useQuery<{ items: JsRestorationProject[] }>({
    queryKey: ['jalsankat', 'restorations', district],
    queryFn: () => jalsankatFetch(`/restoration-projects${qDist}`),
    enabled: Boolean(user),
  });

  const { data: alertsRes } = useQuery<{ items: JsAlert[] }>({
    queryKey: ['jalsankat', 'alerts', district, uiLang],
    queryFn: () => jalsankatFetch(`/alerts${qDistLang}`),
    enabled: Boolean(user),
  });

  const { data: impactRes } = useQuery<{ audit_logs: any[]; officers: any[] }>({
    queryKey: ['jalsankat', 'impact', district],
    queryFn: () => jalsankatFetch(`/dashboard/impact${qDist}`),
    enabled: Boolean(user),
  });

  const villages = villagesRes?.items || [];
  const sources = sourcesRes?.items || [];
  const reports = reportsRes?.items || [];
  const allocations = allocRes?.items || [];
  const tankers = tankersRes?.items || [];
  const trips = tripsRes?.items || [];
  const tasks = tasksRes?.items || [];
  const restorations = restRes?.items || [];
  const alerts = alertsRes?.items || [];
  const auditLogs = impactRes?.audit_logs || [];
  const officers = impactRes?.officers || [];
  const bhashiniActive = Boolean(langMeta?.bhashini_status?.configured);

  return (
    <div className={`space-y-5 transition-colors ${commandDark ? 'bg-[#0E0E12] text-white p-5 rounded-3xl' : ''}`}>
      {/* Explicit DEMO DATA + Provenance + BHASHINI Health Strip */}
      <div className="rounded-2xl bg-gradient-to-r from-[#FFF1F2] via-[#FDF2F8] to-[#FFF7ED] border border-[#FECDD3] px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          <span className="px-2.5 py-0.5 rounded-full bg-rose-600 text-white font-bold uppercase tracking-wider text-[10px]">
            {t('common.demoBanner')}
          </span>
          <span className="font-semibold text-[#111116]">
            {t('common.appName')} · {t('common.regionTag')}
          </span>
          <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
            bhashiniActive ? 'bg-emerald-100 text-emerald-800 border-emerald-200' : 'bg-amber-100 text-amber-800 border-amber-200'
          }`}>
            {bhashiniActive ? 'Google Translate Active' : t('common.bhashiniUnconfigured')}
          </span>
        </div>

        <div className="flex items-center gap-2 text-xs">
          <select
            value={district}
            onChange={(e) => setDistrict(e.target.value)}
            className="px-3 py-1 rounded-full border border-[#ECE2E7] bg-white font-semibold text-[#111116]"
          >
            <option value="Yavatmal">{t('common.yavatmalActive')}</option>
            {VIDARBHA_DISTRICTS_ALL.filter((d) => d !== 'Yavatmal').map((d) => (
              <option key={d} value={d}>{d}</option>
            ))}
            <option value="ALL">{t('common.allVidarbha')}</option>
          </select>

          <button
            type="button"
            onClick={() => setCommandDark((v) => !v)}
            className="p-1.5 rounded-full border border-[#ECE2E7] bg-white text-[#111116]"
            title={t('common.toggleTheme')}
          >
            {commandDark ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </button>
        </div>
      </div>

      {summaryErr && (
        <div className="rounded-2xl border border-rose-300 bg-rose-50 p-4 text-xs text-rose-800 flex items-center gap-2">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{t('errors.backendSync')}: {(summaryErr as Error).message}</span>
        </div>
      )}

      {loadingSummary && !summary ? (
        <div className="rounded-2xl bg-white border border-[#ECE2E7] p-8 text-center text-xs text-[#6B6670]">
          {t('common.loading')}
        </div>
      ) : (
        <>
          {activePage === 'jalsankat-overview' && (
            <JalSankatOverviewView summary={summary} alerts={alerts} villages={villages} onNavigate={onNavigate} />
          )}
          {activePage === 'jalsankat-map' && (
            <JalSankatCrisisMapView
              villages={villages}
              sources={sources}
              reports={reports}
              tankers={tankers}
              trips={trips}
              tasks={tasks}
              restorations={restorations}
            />
          )}
          {activePage === 'jalsankat-reports' && (
            <JalSankatCitizenReportsView reports={reports} villages={villages} officers={officers} />
          )}
          {activePage === 'jalsankat-sources' && (
            <JalSankatWaterSourcesView sources={sources} villages={villages} />
          )}
          {activePage === 'jalsankat-demand' && (
            <JalSankatVillageDemandView villages={villages} />
          )}
          {activePage === 'jalsankat-allocation' && (
            <JalSankatAllocationView allocations={allocations} district={district === 'ALL' ? 'Yavatmal' : district} />
          )}
          {activePage === 'jalsankat-tankers' && (
            <JalSankatTankersView
              tankers={tankers}
              trips={trips}
              sources={sources}
              villages={villages}
              allocations={allocations}
            />
          )}
          {activePage === 'jalsankat-field' && (
            <JalSankatFieldOfficersView tasks={tasks} />
          )}
          {activePage === 'jalsankat-restoration' && (
            <JalSankatRestorationView restorations={restorations} />
          )}
          {activePage === 'jalsankat-alerts' && (
            <JalSankatAlertsView alerts={alerts} lang={uiLang} onLangChange={setUiLang} />
          )}
          {activePage === 'jalsankat-impact' && (
            <JalSankatImpactView summary={summary} />
          )}
          {activePage === 'jalsankat-admin' && (
            <JalSankatAdminView auditLogs={auditLogs} officers={officers} />
          )}
        </>
      )}
    </div>
  );
};
