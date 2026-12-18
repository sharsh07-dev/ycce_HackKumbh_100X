import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bot, Check, Download, Globe2, MessageSquare, PhoneCall, QrCode, RefreshCw, Send, Trash2, UserPlus } from 'lucide-react';
import { apiFetch, downloadExportFile } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import { tr } from '../../utils/i18n';
import { FieldOperationsWorkbench } from './FieldOperationsWorkbench';

const WA_BOT_BASE = 'http://127.0.0.1:3001';

async function waFetch<T = any>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${WA_BOT_BASE}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || `WhatsApp bridge HTTP ${res.status}`);
  return data as T;
}

export const FieldOperationsPage: React.FC = () => <FieldOperationsWorkbench />;

const BaileysWhatsAppPanel: React.FC = () => {
  const qc = useQueryClient();
  const [subPhone, setSubPhone] = useState('');
  const [subLang, setSubLang] = useState<'en' | 'mr' | 'hi'>('en');
  const [pairPhone, setPairPhone] = useState('');
  const [testPrompt, setTestPrompt] = useState('status NGP-HNG-01');
  const [testReply, setTestReply] = useState<any>(null);
  const [waErr, setWaErr] = useState<string | null>(null);
  const [waMsg, setWaMsg] = useState<string | null>(null);

  const statusQuery = useQuery({
    queryKey: ['wa-bot-status'],
    queryFn: () => waFetch('/status'),
    refetchInterval: 2500,
    retry: false,
  });

  const addSubMut = useMutation({
    mutationFn: () => waFetch('/subscribers', { method: 'POST', body: JSON.stringify({ phone: subPhone, lang: subLang }) }),
    onSuccess: (r) => {
      setWaErr(null);
      setWaMsg(`Subscribed +${r.subscriber.phone} (${r.subscriber.lang.toUpperCase()}) for real-time WhatsApp alerts.`);
      setSubPhone('');
      qc.invalidateQueries({ queryKey: ['wa-bot-status'] });
    },
    onError: (e: any) => setWaErr(e.message),
  });

  const delSubMut = useMutation({
    mutationFn: (phone: string) => waFetch(`/subscribers?phone=${encodeURIComponent(phone)}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['wa-bot-status'] }),
  });

  const pairMut = useMutation({
    mutationFn: () => waFetch('/pair', { method: 'POST', body: JSON.stringify({ phoneNumber: pairPhone }) }),
    onSuccess: (r) => {
      setWaErr(null);
      setWaMsg(`Pairing code generated: ${r.pairing_code} — Enter in WhatsApp > Linked Devices > Link with phone number.`);
      qc.invalidateQueries({ queryKey: ['wa-bot-status'] });
    },
    onError: (e: any) => setWaErr(e.message),
  });

  const askMut = useMutation({
    mutationFn: () => waFetch('/ask', { method: 'POST', body: JSON.stringify({ message: testPrompt }) }),
    onSuccess: (r) => {
      setWaErr(null);
      setTestReply(r);
    },
    onError: (e: any) => setWaErr(e.message),
  });

  const retrainMut = useMutation({
    mutationFn: () => waFetch('/retrain', { method: 'POST' }),
    onSuccess: (r) => {
      setWaErr(null);
      setWaMsg(
        `Retrained ${r.model_version}: ${r.training_utterances} utterances, ${r.policy_chunks_indexed} CGWB chunks, accuracy ${(
          r.validation_accuracy * 100
        ).toFixed(0)}%.`
      );
      qc.invalidateQueries({ queryKey: ['wa-bot-status'] });
    },
    onError: (e: any) => setWaErr(e.message),
  });

  const logoutMut = useMutation({
    mutationFn: () => waFetch('/logout', { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['wa-bot-status'] }),
  });

  const st = statusQuery.data;
  const offline = statusQuery.isError;
  const model = st?.trained_model;

  return (
    <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <MessageSquare className="h-4 w-4 text-teal-700" />
            <h2 className="text-sm font-bold text-[#111116]">
              WhatsApp Crisis Bot
            </h2>
          </div>
          <p className="text-xs text-slate-600 mt-0.5">
            Sends live crisis alerts to linked officers and answers station questions in EN, HI, and MR.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <span
            className={`px-2.5 py-1 rounded-full text-[11px] font-semibold border ${
              offline
                ? 'bg-red-50 border-red-200 text-red-700'
                : st?.connection === 'connected'
                  ? 'bg-teal-50 border-teal-200 text-teal-800'
                  : 'bg-amber-50 border-amber-200 text-amber-800'
            }`}
          >
            {offline
              ? 'Bot Service Offline (port 3001)'
              : st?.connection === 'connected'
                ? `Connected: +${st.connected_phone}`
                : `State: ${(st?.connection || 'initializing').toUpperCase()}`}
          </span>

          {!offline && (
            <button
              onClick={() => retrainMut.mutate()}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 text-[11px] font-semibold text-[#111116] hover:bg-slate-50"
            >
              <RefreshCw className="h-3 w-3" /> Retrain NLU
            </button>
          )}
          {st?.connection === 'connected' && (
            <button
              onClick={() => logoutMut.mutate()}
              className="px-2.5 py-1 rounded-lg border border-red-200 text-[11px] font-semibold text-red-700 hover:bg-red-50"
            >
              Unlink Device
            </button>
          )}
        </div>
      </div>

      {waMsg && <div className="p-2.5 rounded-lg bg-teal-50 border border-teal-200 text-xs text-teal-900">{waMsg}</div>}
      {waErr && <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{waErr}</div>}

      {!offline && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* Column 1: Live QR / Pairing Link + Model Metrics */}
          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200/80 space-y-3">
            <div className="text-xs font-bold text-[#111116] flex items-center gap-1.5">
              <QrCode className="h-3.5 w-3.5 text-teal-700" /> Link WhatsApp Device (Real-Time)
            </div>

            {st?.connection === 'connected' ? (
              <div className="p-3 rounded-lg bg-white border border-teal-200 text-xs space-y-1">
                <div className="font-semibold text-teal-800">Active Linked Device</div>
                <div className="font-mono text-slate-700">+{st.connected_phone} ({st.connected_name})</div>
                <div className="text-[11px] text-slate-500">Firebase RTDB SSE: {st.firebase_stream_status}</div>
              </div>
            ) : st?.qr_data_url ? (
              <div className="flex flex-col items-center bg-white p-3 rounded-lg border border-slate-200">
                <img src={st.qr_data_url} alt="Scan WhatsApp QR Code" className="w-44 h-44" />
                <div className="text-[11px] text-slate-600 text-center mt-1.5">
                  Open WhatsApp &rarr; Linked Devices &rarr; Scan QR
                </div>
              </div>
            ) : (
              <div className="text-xs text-slate-500 bg-white p-3 rounded-lg border border-slate-200">
                Initializing Baileys Multi-Device socket... QR will appear automatically in a few seconds.
              </div>
            )}

            {st?.connection !== 'connected' && (
              <div className="flex gap-1.5">
                <input
                  value={pairPhone}
                  onChange={(e) => setPairPhone(e.target.value)}
                  placeholder="Or pair: 9198XXXXXXXX"
                  className="flex-1 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
                />
                <button
                  onClick={() => pairMut.mutate()}
                  disabled={!pairPhone.trim() || pairMut.isPending}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#0E0E12] text-white text-xs font-medium disabled:opacity-50"
                >
                  <PhoneCall className="h-3 w-3" /> Pair
                </button>
              </div>
            )}

            {st?.pairing_code && (
              <div className="p-2 rounded bg-amber-50 border border-amber-200 text-xs font-mono font-bold text-amber-900 text-center">
                Pairing Code: {st.pairing_code}
              </div>
            )}

            {model && (
              <div className="text-[11px] text-slate-600 border-t border-slate-200 pt-2.5 space-y-0.5">
                <div className="font-semibold text-[#111116]">Trained NLU ({model.model_version})</div>
                <div>
                  Intents: {model.intents?.length || 0} · Utterances: {model.training_utterances} · CGWB Chunks:{' '}
                  {model.policy_chunks_indexed}
                </div>
                <div>Holdout Accuracy: {((model.validation_accuracy || 0) * 100).toFixed(0)}% (Vocab {model.vocab_size})</div>
              </div>
            )}
          </div>

          {/* Column 2: Officer Alert Subscribers */}
          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200/80 space-y-3">
            <div className="text-xs font-bold text-[#111116] flex items-center gap-1.5">
              <UserPlus className="h-3.5 w-3.5 text-teal-700" /> Alert Push Subscribers ({st?.subscribers?.length || 0})
            </div>

            <div className="flex gap-1.5">
              <input
                value={subPhone}
                onChange={(e) => setSubPhone(e.target.value)}
                placeholder="WhatsApp 9198XXXXXXXX"
                className="flex-1 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
              />
              <select
                value={subLang}
                onChange={(e) => setSubLang(e.target.value as 'en' | 'mr' | 'hi')}
                className="px-2 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-medium"
              >
                <option value="en">EN</option>
                <option value="mr">MR</option>
                <option value="hi">HI</option>
              </select>
              <button
                onClick={() => addSubMut.mutate()}
                disabled={!subPhone.trim()}
                className="px-2.5 py-1.5 rounded-lg bg-teal-700 text-white text-xs font-semibold disabled:opacity-50"
              >
                Add
              </button>
            </div>

            <div className="space-y-1.5 max-h-52 overflow-y-auto">
              {(st?.subscribers || []).map((s: any) => (
                <div key={s.jid} className="flex items-center justify-between bg-white px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs">
                  <div>
                    <div className="font-semibold text-[#111116] font-mono">+{s.phone}</div>
                    <div className="text-[10px] text-slate-500">
                      {s.name} · Lang: {String(s.lang || 'en').toUpperCase()}
                    </div>
                  </div>
                  <button
                    onClick={() => delSubMut.mutate(s.phone)}
                    className="p-1 text-slate-400 hover:text-red-600"
                    title="Remove subscriber"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
              {(!st?.subscribers || st.subscribers.length === 0) && (
                <div className="text-xs text-slate-500 py-4 text-center">
                  Scan QR or add officer WhatsApp number — or text <strong>subscribe</strong> from WhatsApp.
                </div>
              )}
            </div>
          </div>

          {/* Column 3: Trained Bot Playground + Live Stream Log */}
          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200/80 space-y-3">
            <div className="text-xs font-bold text-[#111116] flex items-center gap-1.5">
              <Bot className="h-3.5 w-3.5 text-teal-700" /> Test Trained Bot (Live DB + Policy RAG)
            </div>

            <div className="flex gap-1.5">
              <input
                value={testPrompt}
                onChange={(e) => setTestPrompt(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && testPrompt.trim()) askMut.mutate();
                }}
                placeholder="Ask: forecast NGP-HNG-01 / policy basalt..."
                className="flex-1 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
              />
              <button
                onClick={() => askMut.mutate()}
                disabled={!testPrompt.trim() || askMut.isPending}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#0E0E12] text-white text-xs font-semibold disabled:opacity-50"
              >
                <Send className="h-3 w-3" /> Ask
              </button>
            </div>

            <div className="flex flex-wrap gap-1">
              {[
                'menu',
                '1',
                '6',
                'status NGP-HNG-01',
                'forecast NGP-HNG-01',
                'cgwb recharge shaft policy',
              ].map((q) => (
                <button
                  key={q}
                  onClick={() => setTestPrompt(q)}
                  className="px-2 py-0.5 rounded bg-white border border-slate-200 text-[10px] text-slate-700 hover:bg-slate-100"
                >
                  {q}
                </button>
              ))}
            </div>

            {testReply && (
              <div className="p-2.5 rounded-lg bg-white border border-teal-200 text-xs space-y-1 max-h-44 overflow-y-auto">
                <div className="text-[10px] font-mono text-teal-700 font-semibold">
                  Intent: {testReply.intent} ({Math.round((testReply.confidence || 0) * 100)}%) ·{' '}
                  {testReply.station_code || 'PROMPT'} · Lang: {testReply.lang}
                </div>
                <pre className="whitespace-pre-wrap font-sans text-xs text-slate-800 leading-relaxed">{testReply.reply}</pre>
              </div>
            )}

            {st?.enquiries?.length > 0 && (
              <div className="border-t border-slate-200 pt-2.5 space-y-1">
                <div className="text-[11px] font-bold text-[#111116]">
                  Logged WhatsApp Enquiries ({st.enquiries.length})
                </div>
                <div className="space-y-1 max-h-28 overflow-y-auto">
                  {st.enquiries.slice(0, 5).map((enq: any) => (
                    <div key={enq.id} className="bg-white border border-slate-200 rounded px-2 py-1 text-[11px]">
                      <span className="font-mono font-semibold text-teal-700">{enq.id}</span> ·{' '}
                      <span className="font-semibold text-[#111116]">{enq.station_code}</span>: {enq.message}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};

export const MultilingualAlertsPage: React.FC = () => {
  const qc = useQueryClient();
  const { user, uiLang } = useAppStore();
  const { data: langData } = useQuery({ queryKey: ['languages'], queryFn: () => apiFetch('/governance/languages') });
  const { data: notifs } = useQuery({ queryKey: ['notifications'], queryFn: () => apiFetch('/governance/notifications') });

  const ackMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/governance/notifications/${id}/acknowledge`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['notifications'] }),
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-[#111116]">{tr('multilingualTitle', uiLang)}</h1>
        <p className="text-xs text-slate-600">
          {tr('multilingualSub', uiLang)}
        </p>
      </div>

      <div className="bg-white border border-slate-200 rounded-lg p-4">
        <div className="text-xs font-semibold text-[#111116] mb-2 flex items-center gap-1.5">
          <Globe2 className="h-4 w-4 text-teal-700" /> Supported Languages ({langData?.count ?? 0})
        </div>
        <div className="flex flex-wrap gap-1.5">
          {(langData?.languages || []).map((l: any) => (
            <span
              key={l.code}
              className={`px-2 py-0.5 rounded text-[11px] border ${
                l.offline_template === 'full' ? 'bg-teal-50 border-teal-200 text-teal-800 font-medium' : 'bg-slate-50 border-slate-200 text-slate-600'
              }`}
            >
              {l.name} ({l.native})
            </span>
          ))}
        </div>
      </div>

      {(!user || user.role === 'water_manager' || user.role === 'policymaker') && <BaileysWhatsAppPanel />}

      <div className="space-y-3">
        {(notifs || []).map((n: any) => (
          <div key={n.id} className="bg-white border border-slate-200 rounded-lg p-4 space-y-2">
            <div className="flex items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2">
                <span className="px-2 py-0.5 rounded bg-[#0E0E12] text-white font-semibold">{n.language_name} ({n.language_code})</span>
                <span className="text-slate-500">{n.translation_provider}</span>
                <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">{n.delivery_status}</span>
              </div>
              {n.delivery_status !== 'ACKNOWLEDGED' && user && (
                <button
                  onClick={() => ackMut.mutate(n.id)}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-teal-600 text-teal-700 hover:bg-teal-50 text-[11px] font-medium"
                >
                  <Check className="h-3 w-3" /> Acknowledge Alert
                </button>
              )}
            </div>
            <p className="text-xs text-slate-800 leading-relaxed">{n.message_text}</p>
          </div>
        ))}
      </div>
    </div>
  );
};

export const ReportsPage: React.FC = () => {
  const { user, selectedStationCode, uiLang } = useAppStore();

  const reportCards = [
    {
      title: 'District Administrative Brief (PDF)',
      desc: 'Executive ReportLab brief: district/block availability, critical areas, priority-ranked villages, forecasts, and policy citations.',
      roles: ['policymaker', 'water_manager'],
      action: () => downloadExportFile('/analytics/exports/district-brief.pdf', 'aquasentinel_district_brief.pdf'),
    },
    {
      title: 'Priority Villages & Block Allocation (CSV)',
      desc: 'Priority-ranked villages with 7d/1m/6m forecasts, stage %, WTF recharge, indicative budget, and CGWB citations.',
      roles: ['policymaker'],
      action: () => downloadExportFile('/analytics/exports/district-priority.csv', 'aquasentinel_district_priority_villages.csv'),
    },
    {
      title: 'Nagpur District Situation Brief (PDF)',
      desc: 'District-filtered administrative brief focused specifically on Nagpur talukas and catchments.',
      roles: ['policymaker', 'water_manager'],
      action: () => downloadExportFile('/analytics/exports/district-brief.pdf?district=Nagpur', 'nagpur_district_brief.pdf'),
    },
    {
      title: `Station Hydrological Dossier (${selectedStationCode} PDF)`,
      desc: 'Single-station 7d/1m/6m forecast comparison, WTF recharge, and QC audit trail.',
      roles: ['water_manager', 'researcher'],
      action: () => downloadExportFile(`/analytics/exports/station/${selectedStationCode}.pdf`, `${selectedStationCode}_dossier.pdf`),
    },
    {
      title: 'DWLR Network Summary (CSV)',
      desc: 'Station inventory with latest valid depth, extraction stage %, and risk classifications.',
      roles: ['water_manager', 'researcher'],
      action: () => downloadExportFile('/analytics/exports/stations.csv', 'aquasentinel_stations.csv'),
    },
    {
      title: 'Sensor QC Audit Trail (CSV)',
      desc: 'Per-reading raw vs validated depth, QC status, fault type, and causal detection methods.',
      roles: ['water_manager', 'researcher'],
      action: () => downloadExportFile('/analytics/exports/qc-audit.csv', 'aquasentinel_qc_audit.csv'),
    },
    {
      title: 'Field Officer Tickets & SLAs (CSV)',
      desc: 'Complete governance ticket log with GPS coordinates, SLA deadlines, and statuses.',
      roles: ['water_manager'],
      action: () => downloadExportFile('/analytics/exports/tickets.csv', 'aquasentinel_officer_tickets.csv'),
    },
    {
      title: `Research Validated + Climate Dataset (${selectedStationCode} CSV)`,
      desc: 'Scientific export combining raw/validated GWL, QC flags, rainfall, temperature, evapotranspiration & soil metadata.',
      roles: ['researcher'],
      action: () =>
        downloadExportFile(
          `/analytics/exports/research-dataset.csv?station_code=${encodeURIComponent(selectedStationCode)}&dataset=validated_hydromet`,
          `${selectedStationCode}_validated_hydromet.csv`
        ),
    },
    {
      title: `Holdout Actual vs Predicted (${selectedStationCode} 7d CSV)`,
      desc: 'Out-of-sample actual vs Random Forest / XGBoost / PyTorch LSTM predictions & residuals.',
      roles: ['researcher'],
      action: () =>
        downloadExportFile(
          `/analytics/exports/research-dataset.csv?station_code=${encodeURIComponent(selectedStationCode)}&dataset=actual_vs_predicted&horizon=7d`,
          `${selectedStationCode}_7d_actual_vs_predicted.csv`
        ),
    },
  ].filter((c) => !user || c.roles.includes(user.role));

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-[#111116]">{tr('reportsTitle', uiLang)}</h1>
        <p className="text-xs text-slate-600">
          {tr('reportsSub', uiLang)}
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {reportCards.map((item) => (
          <div key={item.title} className="bg-white border border-slate-200 rounded-lg p-5 flex flex-col justify-between space-y-4">
            <div>
              <h2 className="text-sm font-semibold text-[#111116]">{item.title}</h2>
              <p className="text-xs text-slate-600 mt-1">{item.desc}</p>
            </div>
            <button
              onClick={item.action}
              className="inline-flex items-center justify-center gap-1.5 py-2 px-3 rounded bg-[#0E0E12] text-white text-xs font-medium hover:bg-[#27272F]"
            >
              <Download className="h-3.5 w-3.5" /> Download Export
            </button>
          </div>
        ))}
      </div>
    </div>
  );
};
