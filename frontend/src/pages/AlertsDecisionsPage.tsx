import React, { useEffect, useState } from 'react';
import {
  GWAlertItem,
  GWUser,
  getAuditLogs,
  listGWAlerts,
  updateGWAlertStatus,
} from '../api';
import { IoTAlertsPage } from './IoTAlertsPage';

interface AlertsDecisionsPageProps {
  currentUser: GWUser | null;
  onRequireAuth: () => void;
  onOpenSettings: () => void;
}

export const AlertsDecisionsPage: React.FC<AlertsDecisionsPageProps> = ({
  currentUser,
  onRequireAuth,
  onOpenSettings,
}) => {
  const [subView, setSubView] = useState<'gw_alerts' | 'iot_stream'>('gw_alerts');
  const [typeFilter, setTypeFilter] = useState<string>('');
  const [includeSynthetic, setIncludeSynthetic] = useState<boolean>(false);
  const [alerts, setAlerts] = useState<GWAlertItem[]>([]);
  const [selectedAlert, setSelectedAlert] = useState<GWAlertItem | null>(null);
  const [advisoryLang, setAdvisoryLang] = useState<'en' | 'mr' | 'hi'>('en');
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);

  const loadAlerts = async () => {
    const res = await listGWAlerts({
      alert_type: typeFilter || undefined,
      include_synthetic: includeSynthetic,
    }).catch(() => null);
    if (res) {
      setAlerts(res.items);
      if (selectedAlert) {
        const updated = res.items.find((a) => a.id === selectedAlert.id);
        if (updated) setSelectedAlert(updated);
      } else if (res.items.length > 0) {
        setSelectedAlert(res.items[0]);
      }
    }
    if (currentUser) {
      getAuditLogs(20).then((a) => setAuditLogs(a.items || [])).catch(() => {});
    }
  };

  useEffect(() => {
    loadAlerts();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [typeFilter, includeSynthetic, currentUser]);

  const handleTransition = async (alertId: string, newStatus: string) => {
    if (!currentUser) {
      onRequireAuth();
      return;
    }
    setActionMsg(null);
    try {
      await updateGWAlertStatus(
        alertId,
        newStatus,
        `Status updated to '${newStatus}' by ${currentUser.full_name} (${currentUser.role})`,
      );
      setActionMsg(`Alert updated to '${newStatus}' and recorded in audit log.`);
      await loadAlerts();
    } catch (err: unknown) {
      setActionMsg(err instanceof Error ? err.message : 'Status update failed.');
    }
  };

  return (
    <div style={styles.container}>
      {/* Mode Switcher: Groundwater Alert & Decision OS vs Live ESP32 IoT */}
      <div style={styles.topSwitcher}>
        <button
          type="button"
          style={subView === 'gw_alerts' ? styles.tabBtnActive : styles.tabBtn}
          onClick={() => setSubView('gw_alerts')}
        >
          Groundwater Alert Center &amp; Decision Workspace
        </button>
        <button
          type="button"
          style={subView === 'iot_stream' ? styles.tabBtnActive : styles.tabBtn}
          onClick={() => setSubView('iot_stream')}
        >
          Live ESP32 Serial &amp; Telegram Broadcaster
        </button>
      </div>

      {subView === 'iot_stream' ? (
        <IoTAlertsPage onOpenSettings={onOpenSettings} />
      ) : (
        <>
          <section className="jn-card" style={styles.card}>
            <div style={styles.headerRow}>
              <div>
                <div style={styles.kicker}>PHASES 5 &amp; 7 · ALERT LIFECYCLE &amp; DECISION SUPPORT</div>
                <h2 style={styles.title}>Groundwater &amp; Sensor Alert Workspace</h2>
                <p style={styles.desc}>
                  Separates sensor-quality anomalies from genuine groundwater depletion candidates, provides deterministic action recommendations, and audits every officer status change.
                </p>
              </div>
              <div style={styles.controls}>
                <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} style={styles.select}>
                  <option value="">All Alert Types</option>
                  <option value="depletion">Depletion Alerts Only</option>
                  <option value="sensor_fault">Sensor Fault Alerts Only</option>
                </select>
                <label style={styles.toggleLabel}>
                  <input
                    type="checkbox"
                    checked={includeSynthetic}
                    onChange={(e) => setIncludeSynthetic(e.target.checked)}
                  />
                  <span>Show Synthetic Demo Alerts</span>
                </label>
              </div>
            </div>

            {actionMsg && <div style={styles.notice}>{actionMsg}</div>}

            <div style={styles.splitGrid}>
              {/* Alert Queue */}
              <div style={styles.alertList}>
                {alerts.length === 0 ? (
                  <div style={styles.emptyBox}>No alerts match the active filter.</div>
                ) : (
                  alerts.map((al) => {
                    const active = selectedAlert?.id === al.id;
                    return (
                      <div
                        key={al.id}
                        role="button"
                        tabIndex={0}
                        onClick={() => setSelectedAlert(al)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') setSelectedAlert(al);
                        }}
                        style={{
                          ...styles.alertCard,
                          borderColor: active ? '#0066ff' : '#e2ebf8',
                          backgroundColor: active ? '#f7faff' : '#ffffff',
                        }}
                      >
                        <div style={styles.alertTop}>
                          <span style={al.alert_type === 'sensor_fault' ? styles.pillWarn : styles.pillCrit}>
                            {al.alert_type === 'sensor_fault' ? 'SENSOR QUALITY ALERT' : 'GROUNDWATER DEPLETION'}
                          </span>
                          <div style={{ display: 'flex', gap: '0.35rem', alignItems: 'center' }}>
                            {al.is_synthetic && <span style={styles.synBadge}>SYNTHETIC</span>}
                            <span style={styles.statusPill}>{al.status.replace('_', ' ')}</span>
                          </div>
                        </div>
                        <div style={styles.alertTitle}>{al.station_name} ({al.taluka || 'Nagpur'})</div>
                        <div style={styles.alertReason}>{al.trigger_reason}</div>
                      </div>
                    );
                  })
                )}
              </div>

              {/* Detail & Decision Recommendations */}
              <div style={styles.detailPane}>
                {selectedAlert ? (
                  <>
                    <div style={styles.detailTop}>
                      <div>
                        <div style={styles.kicker}>{selectedAlert.station_code} · SEVERITY: {selectedAlert.severity.toUpperCase()}</div>
                        <h3 style={styles.detailTitle}>{selectedAlert.station_name}</h3>
                      </div>
                      <span style={styles.statusPill}>{selectedAlert.status.replace('_', ' ')}</span>
                    </div>

                    <p style={styles.reasonBox}>{selectedAlert.trigger_reason}</p>

                    <div>
                      <div style={styles.subLabel}>OFFICER WORKFLOW ACTIONS (AUDITED)</div>
                      <div style={styles.workflowRow}>
                        {['under_review', 'confirmed', 'action_recommended', 'false_alarm', 'resolved'].map((st) => (
                          <button
                            key={st}
                            type="button"
                            className="jn-btn"
                            disabled={selectedAlert.status === st}
                            onClick={() => handleTransition(selectedAlert.id, st)}
                            style={selectedAlert.status === st ? styles.wfBtnActive : styles.wfBtn}
                          >
                            {st.replace('_', ' ')}
                          </button>
                        ))}
                      </div>
                    </div>

                    <div>
                      <div style={styles.subLabel}>RECOMMENDED INVESTIGATIONS ({selectedAlert.recommendations.length})</div>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.55rem' }}>
                        {selectedAlert.recommendations.map((rec) => (
                          <div key={rec.id} style={styles.recBox}>
                            <div style={styles.recHeader}>
                              <strong>{rec.action_text}</strong>
                              <span style={styles.prioBadge}>{rec.priority}</span>
                            </div>
                            <div style={styles.recRationale}>{rec.rationale}</div>
                          </div>
                        ))}
                      </div>
                    </div>

                    {(selectedAlert as any).multilingual_advisory && (
                      <div style={{ backgroundColor: '#ffffff', border: '1px solid #e5e7eb', borderRadius: '10px', padding: '0.75rem' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.45rem', flexWrap: 'wrap', gap: '0.4rem' }}>
                          <span style={styles.subLabel}>
                            BHASHINI ADVISORY ({(selectedAlert as any).multilingual_advisory.provider})
                          </span>
                          <div style={{ display: 'inline-flex', gap: '0.25rem' }}>
                            {(['en', 'mr', 'hi'] as const).map((lng) => (
                              <button
                                key={lng}
                                type="button"
                                onClick={() => setAdvisoryLang(lng)}
                                style={advisoryLang === lng ? styles.wfBtnActive : styles.wfBtn}
                              >
                                {lng === 'en' ? 'English' : lng === 'mr' ? 'मराठी' : 'हिन्दी'}
                              </button>
                            ))}
                          </div>
                        </div>
                        <div style={{ fontSize: '0.78rem', color: '#111827', lineHeight: 1.45 }}>
                          {(selectedAlert as any).multilingual_advisory.translations?.[advisoryLang] ||
                            (selectedAlert as any).multilingual_advisory.translations?.en}
                        </div>
                      </div>
                    )}

                    {selectedAlert.assessment_2024 && (
                      <div style={styles.assessBox}>
                        <strong>Official 2024 Assessment Context:</strong> {selectedAlert.assessment_2024.assessment_unit} —{' '}
                        <em>{selectedAlert.assessment_2024.category}</em> ({selectedAlert.assessment_2024.stage_of_extraction_pct}% extraction stage). {selectedAlert.assessment_2024.note}
                      </div>
                    )}
                  </>
                ) : (
                  <div style={styles.emptyBox}>Select an alert to inspect evidence and recommended actions.</div>
                )}
              </div>
            </div>
          </section>

          {auditLogs.length > 0 && (
            <section className="jn-card" style={styles.card}>
              <h3 style={styles.detailTitle}>Recent Audit Trail ({auditLogs.length})</h3>
              <div style={{ overflowX: 'auto', marginTop: '0.65rem' }}>
                <table style={styles.table}>
                  <thead>
                    <tr>
                      <th style={styles.th}>Time</th>
                      <th style={styles.th}>Entity</th>
                      <th style={styles.th}>Action</th>
                      <th style={styles.th}>Before → After</th>
                      <th style={styles.th}>Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {auditLogs.slice(0, 10).map((log) => (
                      <tr key={log.id}>
                        <td style={styles.tdMono}>{log.created_at.slice(0, 19).replace('T', ' ')}</td>
                        <td style={styles.tdMono}>{log.entity_type}</td>
                        <td style={styles.td}>{log.action}</td>
                        <td style={styles.tdMono}>{log.before_value || '—'} → {log.after_value || '—'}</td>
                        <td style={styles.td}>{log.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
};

const styles: Record<string, React.CSSProperties> = {
  container: { display: 'flex', flexDirection: 'column', gap: '1.1rem' },
  topSwitcher: { display: 'flex', gap: '0.5rem', flexWrap: 'wrap' },
  tabBtnActive: { padding: '0.48rem 1.05rem', borderRadius: '8px', border: 'none', backgroundColor: '#0066ff', color: '#ffffff', fontSize: '0.78rem', fontWeight: 700, cursor: 'pointer', boxShadow: '0 4px 12px rgba(0,102,255,0.25)' },
  tabBtn: { padding: '0.48rem 1.05rem', borderRadius: '8px', border: '1px solid #c7d9f3', backgroundColor: '#ffffff', color: '#0b1636', fontSize: '0.78rem', fontWeight: 600, cursor: 'pointer' },
  card: { padding: '1.25rem' },
  headerRow: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem', marginBottom: '1rem' },
  kicker: { fontSize: '0.68rem', fontWeight: 800, letterSpacing: '0.06em', color: '#0066ff', marginBottom: '0.2rem' },
  title: { fontSize: '1.15rem', fontWeight: 800, color: '#0b1636', margin: '0 0 0.25rem' },
  desc: { fontSize: '0.82rem', color: '#4e5d78', maxWidth: '720px' },
  controls: { display: 'flex', gap: '0.65rem', flexWrap: 'wrap', alignItems: 'center' },
  select: { padding: '0.45rem 0.85rem', borderRadius: '8px', border: '1px solid #c7d9f3', fontSize: '0.8rem', backgroundColor: '#ffffff', color: '#0b1636' },
  toggleLabel: { display: 'inline-flex', alignItems: 'center', gap: '0.35rem', fontSize: '0.78rem', fontWeight: 600, color: '#334155', cursor: 'pointer' },
  notice: { padding: '0.6rem 0.9rem', borderRadius: '10px', backgroundColor: '#eff6ff', border: '1px solid #bfdbfe', color: '#0052cc', fontSize: '0.8rem', fontWeight: 600, marginBottom: '0.9rem' },
  splitGrid: { display: 'grid', gridTemplateColumns: 'minmax(280px, 1fr) minmax(340px, 1.35fr)', gap: '1rem' },
  alertList: { display: 'flex', flexDirection: 'column', gap: '0.6rem', maxHeight: '540px', overflowY: 'auto' },
  alertCard: { border: '1.5px solid #e5e7eb', borderRadius: '14px', padding: '0.85rem', cursor: 'pointer' },
  alertTop: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.4rem' },
  alertTitle: { fontSize: '0.86rem', fontWeight: 700, color: '#111827', marginBottom: '0.2rem' },
  alertReason: { fontSize: '0.76rem', color: '#4b5563', lineHeight: 1.4 },
  pillWarn: { padding: '0.16rem 0.55rem', borderRadius: '9999px', backgroundColor: '#fef3c7', color: '#92400e', fontSize: '0.68rem', fontWeight: 800 },
  pillCrit: { padding: '0.16rem 0.55rem', borderRadius: '9999px', backgroundColor: '#fee2e2', color: '#991b1b', fontSize: '0.68rem', fontWeight: 800 },
  synBadge: { padding: '0.14rem 0.45rem', borderRadius: '9999px', backgroundColor: '#e0e7ff', color: '#3730a3', fontSize: '0.64rem', fontWeight: 800 },
  statusPill: { padding: '0.16rem 0.55rem', borderRadius: '9999px', backgroundColor: '#f3f4f6', color: '#111827', fontSize: '0.7rem', fontWeight: 700, textTransform: 'capitalize' },
  detailPane: { border: '1px solid #e5e7eb', borderRadius: '14px', padding: '1rem', backgroundColor: '#fafafa', display: 'flex', flexDirection: 'column', gap: '0.9rem' },
  detailTop: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.5rem' },
  detailTitle: { fontSize: '1rem', fontWeight: 800, color: '#111827', margin: 0 },
  reasonBox: { fontSize: '0.82rem', color: '#1f2937', backgroundColor: '#ffffff', border: '1px solid #e5e7eb', borderRadius: '10px', padding: '0.75rem', margin: 0 },
  subLabel: { fontSize: '0.68rem', fontWeight: 800, color: '#6b7280', letterSpacing: '0.05em', marginBottom: '0.4rem' },
  workflowRow: { display: 'flex', flexWrap: 'wrap', gap: '0.4rem' },
  wfBtn: { padding: '0.32rem 0.72rem', borderRadius: '8px', border: '1px solid #c7d9f3', backgroundColor: '#ffffff', color: '#0b1636', fontSize: '0.72rem', fontWeight: 700, cursor: 'pointer', textTransform: 'capitalize' },
  wfBtnActive: { padding: '0.32rem 0.72rem', borderRadius: '8px', border: 'none', backgroundColor: '#0066ff', color: '#ffffff', fontSize: '0.72rem', fontWeight: 700, textTransform: 'capitalize' },
  recBox: { backgroundColor: '#ffffff', border: '1px solid #e2ebf8', borderRadius: '10px', padding: '0.75rem' },
  recHeader: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.5rem', fontSize: '0.82rem', color: '#0b1636', marginBottom: '0.25rem' },
  prioBadge: { padding: '0.14rem 0.48rem', borderRadius: '9999px', backgroundColor: '#0066ff', color: '#ffffff', fontSize: '0.66rem', fontWeight: 800, textTransform: 'uppercase' },
  recRationale: { fontSize: '0.76rem', color: '#4e5d78', lineHeight: 1.45 },
  assessBox: { backgroundColor: '#eff6ff', border: '1px solid #bfdbfe', borderRadius: '10px', padding: '0.75rem', fontSize: '0.76rem', color: '#0b1636' },
  emptyBox: { padding: '1.5rem', textAlign: 'center', color: '#6b7280', fontSize: '0.82rem' },
  table: { width: '100%', borderCollapse: 'collapse', fontSize: '0.78rem' },
  th: { textAlign: 'left', padding: '0.5rem 0.65rem', backgroundColor: '#f9fafb', borderBottom: '1px solid #e5e7eb', color: '#4b5563', fontWeight: 700 },
  td: { padding: '0.5rem 0.65rem', borderBottom: '1px solid #f3f4f6' },
  tdMono: { padding: '0.5rem 0.65rem', borderBottom: '1px solid #f3f4f6', fontFamily: 'var(--font-mono)', fontSize: '0.73rem' },
};
