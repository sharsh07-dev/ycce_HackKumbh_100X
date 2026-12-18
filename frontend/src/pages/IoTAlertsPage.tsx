import React, { useEffect, useState } from 'react';
import {
  getIoTStatus,
  getTelegramAlertsStatus,
  sendTestTelegramAlert,
  IoTStatusResponse,
  TelegramAlertsStatusResponse,
} from '../api';
import { LiveIoTMonitorSection } from '../components/LiveIoTMonitorSection';

interface IoTAlertsPageProps {
  onOpenSettings?: () => void;
}

export const IoTAlertsPage: React.FC<IoTAlertsPageProps> = ({ onOpenSettings }) => {
  const [iotStatus, setIotStatus] = useState<IoTStatusResponse | null>(null);
  const [tgStatus, setTgStatus] = useState<TelegramAlertsStatusResponse | null>(null);
  const [testMsg, setTestMsg] = useState<string | null>(null);
  const [testing, setTesting] = useState<boolean>(false);

  const loadStatuses = async () => {
    const [iotRes, tgRes] = await Promise.all([
      getIoTStatus().catch(() => null),
      getTelegramAlertsStatus().catch(() => null),
    ]);
    if (iotRes) setIotStatus(iotRes);
    if (tgRes) setTgStatus(tgRes);
  };

  useEffect(() => {
    loadStatuses();
    const id = setInterval(loadStatuses, 5000);
    return () => clearInterval(id);
  }, []);

  const handleSendTestAlert = async () => {
    setTesting(true);
    setTestMsg(null);
    try {
      const res = await sendTestTelegramAlert();
      setTestMsg(res?.message || `Broadcast attempted (${res?.sent_count ?? 0} delivered).`);
      await loadStatuses();
    } catch (err: unknown) {
      setTestMsg(err instanceof Error ? err.message : 'Failed to send test alert.');
    } finally {
      setTesting(false);
    }
  };

  const targetName = iotStatus?.target_water_body_name || 'Harsul Reservoir';

  return (
    <div style={styles.container}>
      <section className="jn-card" style={styles.headerCard}>
        <div style={styles.headerTop}>
          <div>
            <div style={styles.kicker}>REAL-TIME TELEMETRY &amp; NOTIFICATION CENTER</div>
            <h2 style={styles.title}>IoT Sensor Station &amp; Telegram Alert Broadcaster</h2>
            <p style={styles.desc}>
              Monitor live ESP32 water-quality readings (temperature, turbidity, TDS, relative water level),
              inspect real-time anomaly triggers, and verify Telegram subscriber alert delivery.
            </p>
          </div>
          {onOpenSettings && (
            <button
              type="button"
              className="jn-btn"
              style={styles.configBtn}
              onClick={onOpenSettings}
            >
              Configure Serial Port &amp; Bot Token →
            </button>
          )}
        </div>

        <div style={styles.summaryGrid}>
          <div style={styles.statCard}>
            <div style={styles.statLabel}>HARDWARE SERIAL LINK</div>
            <div style={styles.statValue}>
              {iotStatus?.connected ? 'Connected' : iotStatus?.enabled ? 'Waiting for Device' : 'Disabled'}
            </div>
            <div style={styles.statSub}>
              Port: <code>{iotStatus?.port || 'COM6'}</code> · {iotStatus?.baud_rate || 115200} baud
            </div>
          </div>

          <div style={styles.statCard}>
            <div style={styles.statLabel}>MONITORED STATION</div>
            <div style={styles.statValue}>{targetName}</div>
            <div style={styles.statSub}>Device ID: {iotStatus?.device || 'jalnetra_iot'}</div>
          </div>

          <div style={styles.statCard}>
            <div style={styles.statLabel}>TELEGRAM ALERT BROADCASTER</div>
            <div style={styles.statValue}>
              {tgStatus?.configured ? `${tgStatus.active_subscribers} Active Subscriber(s)` : 'Bot Token Missing'}
            </div>
            <div style={styles.statSub}>
              {tgStatus?.configured ? (
                <button
                  type="button"
                  className="jn-btn"
                  style={styles.testBtn}
                  onClick={handleSendTestAlert}
                  disabled={testing}
                >
                  {testing ? 'Sending...' : 'Send Test Telegram Alert'}
                </button>
              ) : (
                'Configure TELEGRAM_BOT_TOKEN in System & API Keys to broadcast alerts.'
              )}
            </div>
          </div>
        </div>

        {testMsg && <div style={styles.notice}>{testMsg}</div>}
      </section>

      <LiveIoTMonitorSection waterBodyName={targetName} />
    </div>
  );
};

const styles: Record<string, React.CSSProperties> = {
  container: {
    display: 'flex',
    flexDirection: 'column',
    gap: '1.25rem',
  },
  headerCard: {
    padding: '1.35rem',
  },
  headerTop: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    flexWrap: 'wrap',
    gap: '1rem',
    marginBottom: '1rem',
  },
  kicker: {
    fontSize: '0.68rem',
    fontWeight: 700,
    letterSpacing: '0.08em',
    color: 'var(--color-ocean)',
    marginBottom: '0.2rem',
  },
  title: {
    fontSize: '1.15rem',
    fontWeight: 800,
    color: 'var(--color-text-primary)',
    margin: '0 0 0.35rem',
  },
  desc: {
    fontSize: '0.84rem',
    color: 'var(--color-text-secondary)',
    maxWidth: '720px',
  },
  configBtn: {
    padding: '0.5rem 1rem',
    borderRadius: '8px',
    border: 'none',
    backgroundColor: '#0066ff',
    color: '#ffffff',
    fontSize: '0.78rem',
    fontWeight: 700,
    cursor: 'pointer',
  },
  summaryGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))',
    gap: '0.85rem',
  },
  statCard: {
    backgroundColor: '#f8fafc',
    border: '1px solid var(--border-color)',
    borderRadius: 'var(--radius-md)',
    padding: '0.9rem',
  },
  statLabel: {
    fontSize: '0.68rem',
    fontWeight: 700,
    letterSpacing: '0.05em',
    color: 'var(--color-text-muted)',
    marginBottom: '0.25rem',
  },
  statValue: {
    fontSize: '1rem',
    fontWeight: 700,
    color: 'var(--color-text-primary)',
    marginBottom: '0.25rem',
  },
  statSub: {
    fontSize: '0.76rem',
    color: 'var(--color-text-secondary)',
  },
  testBtn: {
    marginTop: '0.25rem',
    padding: '0.38rem 0.9rem',
    borderRadius: '8px',
    border: 'none',
    backgroundColor: '#0066ff',
    color: '#ffffff',
    fontSize: '0.74rem',
    fontWeight: 700,
    cursor: 'pointer',
  },
  notice: {
    marginTop: '0.85rem',
    padding: '0.6rem 0.85rem',
    borderRadius: 'var(--radius-sm)',
    backgroundColor: '#f0f9ff',
    border: '1px solid #bae6fd',
    color: '#0369a1',
    fontSize: '0.8rem',
    fontWeight: 600,
  },
};
