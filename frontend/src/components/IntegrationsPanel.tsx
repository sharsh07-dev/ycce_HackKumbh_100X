import React, { useEffect, useState } from 'react';
import {
  IntegrationsStatusResponse,
  IntegrationServiceStatus,
  getIntegrationsStatus,
  updateIntegrationsConfig,
} from '../api';

interface IntegrationsPanelProps {
  onStatusUpdated?: (status: IntegrationsStatusResponse) => void;
}

export const IntegrationsPanel: React.FC<IntegrationsPanelProps> = ({ onStatusUpdated }) => {
  const [data, setData] = useState<IntegrationsStatusResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  const [showAdvanced, setShowAdvanced] = useState<boolean>(false);

  // OpenAI form state
  const [aiEnabled, setAiEnabled] = useState<boolean>(true);
  const [openaiKey, setOpenaiKey] = useState<string>('');
  const [openaiModel, setOpenaiModel] = useState<string>('gpt-4o-mini');

  // Telegram form state
  const [tgEnabled, setTgEnabled] = useState<boolean>(true);
  const [tgToken, setTgToken] = useState<string>('');
  const [tgUsername, setTgUsername] = useState<string>('jalNetra_Helperbot');
  const [tgChatIds, setTgChatIds] = useState<string>('');

  // IoT form state
  const [iotEnabled, setIotEnabled] = useState<boolean>(true);
  const [iotPort, setIotPort] = useState<string>('COM6');
  const [iotTarget, setIotTarget] = useState<string>('Harsul Reservoir');

  // Optional future provider keys
  const [weatherProvider, setWeatherProvider] = useState<string>('open-meteo');
  const [weatherApiKey, setWeatherApiKey] = useState<string>('');
  const [sentinelClientId, setSentinelClientId] = useState<string>('');
  const [sentinelClientSecret, setSentinelClientSecret] = useState<string>('');
  const [geeProjectId, setGeeProjectId] = useState<string>('');

  const syncFromResponse = (resp: IntegrationsStatusResponse) => {
    setData(resp);
    onStatusUpdated?.(resp);

    const byId = new Map<string, IntegrationServiceStatus>(resp.services.map((s) => [s.id, s]));
    const openai = byId.get('openai');
    if (openai) {
      setAiEnabled(openai.enabled);
      setOpenaiModel(openai.meta?.model || 'gpt-4o-mini');
    }
    const tg = byId.get('telegram');
    if (tg) {
      setTgEnabled(tg.enabled);
      setTgUsername(tg.meta?.bot_username || 'jalNetra_Helperbot');
      setTgChatIds(tg.meta?.allowed_chat_ids || '');
    }
    const iot = byId.get('iot');
    if (iot) {
      setIotEnabled(iot.enabled);
      setIotPort(iot.meta?.serial_port || 'COM6');
      setIotTarget(iot.meta?.target_water_body_name || 'Harsul Reservoir');
    }
    const weather = byId.get('weather');
    if (weather) {
      setWeatherProvider(weather.meta?.optional_provider || 'open-meteo');
    }
    const optEo = byId.get('optional_eo');
    if (optEo) {
      setGeeProjectId(optEo.meta?.gee_project_id || '');
    }
  };

  const loadStatus = async () => {
    setLoading(true);
    try {
      const resp = await getIntegrationsStatus();
      syncFromResponse(resp);
    } catch (err: unknown) {
      setFeedback({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to load integrations status',
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadStatus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const saveSection = async (
    sectionId: string,
    payload: Parameters<typeof updateIntegrationsConfig>[0],
    clearInputs?: () => void,
    successText?: string,
  ) => {
    setSavingId(sectionId);
    setFeedback(null);
    try {
      const updated = await updateIntegrationsConfig(payload);
      syncFromResponse(updated);
      clearInputs?.();
      setFeedback({
        type: 'success',
        text: successText || 'Configuration saved to backend/.env and applied live.',
      });
    } catch (err: unknown) {
      setFeedback({
        type: 'error',
        text: err instanceof Error ? err.message : 'Failed to save configuration.',
      });
    } finally {
      setSavingId(null);
    }
  };

  const byId = new Map<string, IntegrationServiceStatus>(
    (data?.services || []).map((s) => [s.id, s]),
  );
  const openaiSvc = byId.get('openai');
  const tgSvc = byId.get('telegram');
  const iotSvc = byId.get('iot');
  const keylessSvcs = ['weather', 'satellite', 'discovery']
    .map((id) => byId.get(id))
    .filter((s): s is IntegrationServiceStatus => Boolean(s));

  return (
    <section className="jn-card" style={styles.sectionCard} id="integrations-panel">
      <div style={styles.sectionHeader}>
        <div>
          <div style={styles.kicker}>CREDENTIALS &amp; DATA PROVIDERS</div>
          <h2 style={styles.sectionTitle}>API Keys &amp; Service Integrations</h2>
        </div>
        <div style={styles.headerActions}>
          {data && (
            <span
              style={{
                ...styles.summaryPill,
                backgroundColor: data.missing_required_keys.length > 0 ? '#fffbeb' : '#ecfdf5',
                color: data.missing_required_keys.length > 0 ? '#92400e' : '#065f46',
                borderColor: data.missing_required_keys.length > 0 ? '#fde68a' : '#a7f3d0',
              }}
            >
              {data.missing_required_keys.length > 0
                ? `${data.missing_required_keys.length} Key(s) Missing (${data.missing_required_keys.join(', ')})`
                : 'All Integration Keys Configured'}
            </span>
          )}
          <button
            type="button"
            className="jn-btn"
            style={styles.refreshBtn}
            onClick={loadStatus}
            disabled={loading}
          >
            {loading ? 'Refreshing...' : 'Refresh Status'}
          </button>
        </div>
      </div>

      {feedback && (
        <div
          style={feedback.type === 'success' ? styles.successBanner : styles.errorBanner}
          role="status"
        >
          {feedback.type === 'success' ? '✓ ' : '⚠ '}
          {feedback.text}
        </div>
      )}

      {/* Keyless Built-in Providers */}
      {keylessSvcs.length > 0 && (
        <div style={styles.keylessGrid}>
          {keylessSvcs.map((svc) => (
            <div key={svc.id} style={styles.keylessCard}>
              <div style={styles.cardTopRow}>
                <span style={styles.cardCategory}>{svc.category}</span>
                <span style={styles.badgeActive}>Active · No Key Needed</span>
              </div>
              <div style={styles.cardTitle}>{svc.name}</div>
              <div style={styles.cardDesc}>{svc.details}</div>
            </div>
          ))}
        </div>
      )}

      {/* Required / Configurable Credential Cards */}
      <div style={styles.configGrid}>
        {/* OpenAI Card */}
        <div style={styles.configCard}>
          <div style={styles.cardTopRow}>
            <div>
              <div style={styles.cardCategory}>AI SYNTHESIS</div>
              <h3 style={styles.cardHeading}>OpenAI Environmental Assistant</h3>
            </div>
            <span style={openaiSvc?.configured ? styles.badgeActive : styles.badgeWarn}>
              {openaiSvc?.configured ? 'Configured' : 'Missing Key'}
            </span>
          </div>

          <p style={styles.cardDesc}>{openaiSvc?.details}</p>
          {openaiSvc?.masked_key && (
            <div style={styles.maskedRow}>
              Saved Key: <code style={styles.monoCode}>{openaiSvc.masked_key}</code>
            </div>
          )}

          <div style={styles.formFields}>
            <label style={styles.checkboxRow}>
              <input
                type="checkbox"
                checked={aiEnabled}
                onChange={(e) => setAiEnabled(e.target.checked)}
              />
              <span>Enable AI Assistant (`AI_ENABLED`)</span>
            </label>

            <div style={styles.fieldGroup}>
              <label style={styles.fieldLabel}>OPENAI_API_KEY</label>
              <input
                type="password"
                autoComplete="off"
                placeholder={openaiSvc?.masked_key ? 'Enter new key to replace existing...' : 'sk-proj-...'}
                value={openaiKey}
                onChange={(e) => setOpenaiKey(e.target.value)}
                style={styles.input}
              />
            </div>

            <div style={styles.fieldGroup}>
              <label style={styles.fieldLabel}>OPENAI_MODEL</label>
              <select
                value={openaiModel}
                onChange={(e) => setOpenaiModel(e.target.value)}
                style={styles.input}
              >
                <option value="gpt-4o-mini">gpt-4o-mini (Fast &amp; Cost-Effective)</option>
                <option value="gpt-4o">gpt-4o (High Reasoning)</option>
                <option value="gpt-4.1-mini">gpt-4.1-mini</option>
              </select>
            </div>

            <button
              type="button"
              className="jn-btn"
              style={styles.saveBtn}
              disabled={savingId === 'openai'}
              onClick={() =>
                saveSection(
                  'openai',
                  {
                    ai_enabled: aiEnabled,
                    openai_model: openaiModel,
                    ...(openaiKey.trim() ? { openai_api_key: openaiKey.trim() } : {}),
                  },
                  () => setOpenaiKey(''),
                  'OpenAI settings saved to backend/.env.',
                )
              }
            >
              {savingId === 'openai' ? 'Saving...' : 'Save OpenAI Configuration'}
            </button>
          </div>
        </div>

        {/* Telegram Card */}
        <div style={styles.configCard}>
          <div style={styles.cardTopRow}>
            <div>
              <div style={styles.cardCategory}>MESSAGING &amp; ALERTS</div>
              <h3 style={styles.cardHeading}>Telegram Smart Bot</h3>
            </div>
            <span
              style={
                tgSvc?.connected
                  ? styles.badgeActive
                  : tgSvc?.configured
                  ? styles.badgeInfo
                  : styles.badgeWarn
              }
            >
              {tgSvc?.connected
                ? 'Connected'
                : tgSvc?.configured
                ? 'Token Saved'
                : 'Missing Token'}
            </span>
          </div>

          <p style={styles.cardDesc}>{tgSvc?.details}</p>
          {tgSvc?.masked_key && (
            <div style={styles.maskedRow}>
              Saved Token: <code style={styles.monoCode}>{tgSvc.masked_key}</code>
            </div>
          )}

          <div style={styles.formFields}>
            <label style={styles.checkboxRow}>
              <input
                type="checkbox"
                checked={tgEnabled}
                onChange={(e) => setTgEnabled(e.target.checked)}
              />
              <span>Enable Telegram Polling (`TELEGRAM_ENABLED`)</span>
            </label>

            <div style={styles.fieldGroup}>
              <label style={styles.fieldLabel}>TELEGRAM_BOT_TOKEN (from @BotFather)</label>
              <input
                type="password"
                autoComplete="off"
                placeholder={tgSvc?.masked_key ? 'Enter new token to replace...' : '123456789:ABCdef...'}
                value={tgToken}
                onChange={(e) => setTgToken(e.target.value)}
                style={styles.input}
              />
            </div>

            <div style={styles.twoColRow}>
              <div style={styles.fieldGroup}>
                <label style={styles.fieldLabel}>BOT USERNAME</label>
                <input
                  type="text"
                  value={tgUsername}
                  onChange={(e) => setTgUsername(e.target.value)}
                  style={styles.input}
                />
              </div>
              <div style={styles.fieldGroup}>
                <label style={styles.fieldLabel}>ALLOWED CHAT IDS (optional)</label>
                <input
                  type="text"
                  placeholder="Comma-separated or blank"
                  value={tgChatIds}
                  onChange={(e) => setTgChatIds(e.target.value)}
                  style={styles.input}
                />
              </div>
            </div>

            <button
              type="button"
              className="jn-btn"
              style={styles.saveBtn}
              disabled={savingId === 'telegram'}
              onClick={() =>
                saveSection(
                  'telegram',
                  {
                    telegram_enabled: tgEnabled,
                    telegram_bot_username: tgUsername,
                    telegram_allowed_chat_ids: tgChatIds,
                    ...(tgToken.trim() ? { telegram_bot_token: tgToken.trim() } : {}),
                  },
                  () => setTgToken(''),
                  'Telegram bot configuration saved and service reloaded.',
                )
              }
            >
              {savingId === 'telegram' ? 'Connecting...' : 'Save & Reload Telegram Bot'}
            </button>
          </div>
        </div>
      </div>

      {/* IoT & Optional Cloud EO Keys */}
      <div style={styles.iotRow}>
        <div style={styles.configCard}>
          <div style={styles.cardTopRow}>
            <div>
              <div style={styles.cardCategory}>HARDWARE TELEMETRY</div>
              <h3 style={styles.cardHeading}>ESP32 IoT Serial Station</h3>
            </div>
            <span style={iotSvc?.connected ? styles.badgeActive : styles.badgeNeutral}>
              {iotSvc?.connected
                ? 'Hardware Connected'
                : iotSvc?.enabled
                ? 'Listening (Standby)'
                : 'Disabled'}
            </span>
          </div>

          <p style={styles.cardDesc}>{iotSvc?.details}</p>

          <div style={styles.iotFormGrid}>
            <label style={styles.checkboxRow}>
              <input
                type="checkbox"
                checked={iotEnabled}
                onChange={(e) => setIotEnabled(e.target.checked)}
              />
              <span>Enable Serial Listener (`IOT_ENABLED`)</span>
            </label>

            <div style={styles.fieldGroup}>
              <label style={styles.fieldLabel}>IOT_SERIAL_PORT</label>
              <input
                type="text"
                placeholder="/dev/cu.usbserial-0001 or COM6"
                value={iotPort}
                onChange={(e) => setIotPort(e.target.value)}
                style={styles.input}
              />
            </div>

            <div style={styles.fieldGroup}>
              <label style={styles.fieldLabel}>TARGET WATER BODY</label>
              <input
                type="text"
                value={iotTarget}
                onChange={(e) => setIotTarget(e.target.value)}
                style={styles.input}
              />
            </div>

            <div style={{ display: 'flex', alignItems: 'flex-end' }}>
              <button
                type="button"
                className="jn-btn"
                style={styles.saveBtnSecondary}
                disabled={savingId === 'iot'}
                onClick={() =>
                  saveSection(
                    'iot',
                    {
                      iot_enabled: iotEnabled,
                      iot_serial_port: iotPort,
                      iot_target_water_body_name: iotTarget,
                    },
                    undefined,
                    'IoT serial configuration updated.',
                  )
                }
              >
                {savingId === 'iot' ? 'Saving...' : 'Save IoT Config'}
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Collapsible Optional Cloud EO & Weather Keys */}
      <div style={styles.advancedToggleWrap}>
        <button
          type="button"
          style={styles.advancedToggleBtn}
          onClick={() => setShowAdvanced((v) => !v)}
        >
          <span>{showAdvanced ? '▾' : '▸'} Optional Future Provider Keys (Copernicus Sentinel Hub, Google Earth Engine, Weather API)</span>
        </button>

        {showAdvanced && (
          <div style={styles.advancedBox}>
            <div style={styles.twoColRow}>
              <div style={styles.fieldGroup}>
                <label style={styles.fieldLabel}>WEATHER_PROVIDER</label>
                <input
                  type="text"
                  value={weatherProvider}
                  onChange={(e) => setWeatherProvider(e.target.value)}
                  style={styles.input}
                />
              </div>
              <div style={styles.fieldGroup}>
                <label style={styles.fieldLabel}>WEATHER_API_KEY (optional)</label>
                <input
                  type="password"
                  autoComplete="off"
                  placeholder="Optional custom weather key"
                  value={weatherApiKey}
                  onChange={(e) => setWeatherApiKey(e.target.value)}
                  style={styles.input}
                />
              </div>
              <div style={styles.fieldGroup}>
                <label style={styles.fieldLabel}>SENTINEL_CLIENT_ID (optional)</label>
                <input
                  type="text"
                  placeholder="Copernicus OAuth Client ID"
                  value={sentinelClientId}
                  onChange={(e) => setSentinelClientId(e.target.value)}
                  style={styles.input}
                />
              </div>
              <div style={styles.fieldGroup}>
                <label style={styles.fieldLabel}>SENTINEL_CLIENT_SECRET (optional)</label>
                <input
                  type="password"
                  autoComplete="off"
                  placeholder="Copernicus OAuth Client Secret"
                  value={sentinelClientSecret}
                  onChange={(e) => setSentinelClientSecret(e.target.value)}
                  style={styles.input}
                />
              </div>
              <div style={styles.fieldGroup}>
                <label style={styles.fieldLabel}>GEE_PROJECT_ID (optional)</label>
                <input
                  type="text"
                  placeholder="Google Earth Engine Project ID"
                  value={geeProjectId}
                  onChange={(e) => setGeeProjectId(e.target.value)}
                  style={styles.input}
                />
              </div>
            </div>
            <div style={{ marginTop: '0.75rem' }}>
              <button
                type="button"
                className="jn-btn"
                style={styles.saveBtnSecondary}
                disabled={savingId === 'optional'}
                onClick={() =>
                  saveSection(
                    'optional',
                    {
                      weather_provider: weatherProvider,
                      ...(weatherApiKey.trim() ? { weather_api_key: weatherApiKey.trim() } : {}),
                      ...(sentinelClientId.trim() ? { sentinel_client_id: sentinelClientId.trim() } : {}),
                      ...(sentinelClientSecret.trim()
                        ? { sentinel_client_secret: sentinelClientSecret.trim() }
                        : {}),
                      gee_project_id: geeProjectId,
                    },
                    () => {
                      setWeatherApiKey('');
                      setSentinelClientSecret('');
                    },
                    'Optional provider keys saved to backend/.env.',
                  )
                }
              >
                {savingId === 'optional' ? 'Saving...' : 'Save Optional Keys'}
              </button>
            </div>
          </div>
        )}
      </div>
    </section>
  );
};

const styles: Record<string, React.CSSProperties> = {
  sectionCard: {
    padding: '1.35rem',
  },
  sectionHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: '0.75rem',
    marginBottom: '1rem',
    paddingBottom: '0.75rem',
    borderBottom: '1px solid var(--border-color)',
  },
  kicker: {
    fontSize: '0.68rem',
    fontWeight: 700,
    letterSpacing: '0.08em',
    color: 'var(--color-primary)',
    marginBottom: '0.15rem',
  },
  sectionTitle: {
    fontSize: '1.05rem',
    fontWeight: 800,
    color: 'var(--color-text-primary)',
    margin: 0,
  },
  headerActions: {
    display: 'flex',
    alignItems: 'center',
    gap: '0.5rem',
    flexWrap: 'wrap',
  },
  summaryPill: {
    fontSize: '0.74rem',
    fontWeight: 700,
    padding: '0.28rem 0.7rem',
    borderRadius: '9999px',
    border: '1px solid',
  },
  refreshBtn: {
    padding: '0.35rem 0.8rem',
    borderRadius: 'var(--radius-sm)',
    border: '1px solid var(--border-color-strong)',
    backgroundColor: '#ffffff',
    color: 'var(--color-text-primary)',
    fontSize: '0.76rem',
    fontWeight: 600,
    cursor: 'pointer',
  },
  successBanner: {
    backgroundColor: '#ecfdf5',
    border: '1px solid #6ee7b7',
    color: '#065f46',
    borderRadius: 'var(--radius-sm)',
    padding: '0.65rem 0.9rem',
    fontSize: '0.82rem',
    fontWeight: 600,
    marginBottom: '1rem',
  },
  errorBanner: {
    backgroundColor: '#fef2f2',
    border: '1px solid #fca5a5',
    color: '#991b1b',
    borderRadius: 'var(--radius-sm)',
    padding: '0.65rem 0.9rem',
    fontSize: '0.82rem',
    fontWeight: 600,
    marginBottom: '1rem',
  },
  keylessGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
    gap: '0.85rem',
    marginBottom: '1rem',
  },
  keylessCard: {
    backgroundColor: '#f8fafc',
    border: '1px solid var(--border-color)',
    borderRadius: 'var(--radius-md)',
    padding: '0.9rem',
  },
  configGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))',
    gap: '1rem',
    marginBottom: '1rem',
  },
  iotRow: {
    marginBottom: '0.85rem',
  },
  configCard: {
    backgroundColor: '#ffffff',
    border: '1px solid var(--border-color)',
    borderRadius: 'var(--radius-md)',
    padding: '1rem',
    boxShadow: 'var(--shadow-xs)',
  },
  cardTopRow: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    gap: '0.5rem',
    marginBottom: '0.4rem',
  },
  cardCategory: {
    fontSize: '0.65rem',
    fontWeight: 700,
    letterSpacing: '0.07em',
    color: 'var(--color-text-muted)',
  },
  cardTitle: {
    fontSize: '0.9rem',
    fontWeight: 700,
    color: 'var(--color-text-primary)',
    marginBottom: '0.25rem',
  },
  cardHeading: {
    fontSize: '0.95rem',
    fontWeight: 700,
    color: 'var(--color-text-primary)',
    margin: 0,
  },
  cardDesc: {
    fontSize: '0.78rem',
    color: 'var(--color-text-secondary)',
    lineHeight: 1.45,
    marginBottom: '0.65rem',
  },
  maskedRow: {
    fontSize: '0.75rem',
    color: 'var(--color-text-secondary)',
    marginBottom: '0.65rem',
  },
  monoCode: {
    fontFamily: 'var(--font-mono)',
    backgroundColor: '#f1f5f9',
    padding: '0.1rem 0.4rem',
    borderRadius: '4px',
    fontSize: '0.73rem',
  },
  badgeActive: {
    fontSize: '0.7rem',
    fontWeight: 700,
    padding: '0.2rem 0.6rem',
    borderRadius: '9999px',
    backgroundColor: '#ecfccb',
    color: '#3f6212',
    border: '1px solid #d9f99d',
    whiteSpace: 'nowrap',
  },
  badgeWarn: {
    fontSize: '0.7rem',
    fontWeight: 700,
    padding: '0.2rem 0.6rem',
    borderRadius: '9999px',
    backgroundColor: '#fee2e2',
    color: '#991b1b',
    border: '1px solid #fecaca',
    whiteSpace: 'nowrap',
  },
  badgeInfo: {
    fontSize: '0.68rem',
    fontWeight: 700,
    padding: '0.18rem 0.55rem',
    borderRadius: '9999px',
    backgroundColor: '#eff6ff',
    color: '#1e40af',
    border: '1px solid #bfdbfe',
    whiteSpace: 'nowrap',
  },
  badgeNeutral: {
    fontSize: '0.68rem',
    fontWeight: 700,
    padding: '0.18rem 0.55rem',
    borderRadius: '9999px',
    backgroundColor: '#f1f5f9',
    color: '#475569',
    border: '1px solid #cbd5e1',
    whiteSpace: 'nowrap',
  },
  formFields: {
    display: 'flex',
    flexDirection: 'column',
    gap: '0.65rem',
  },
  iotFormGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
    gap: '0.75rem',
    alignItems: 'center',
  },
  twoColRow: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))',
    gap: '0.65rem',
  },
  checkboxRow: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '0.45rem',
    fontSize: '0.78rem',
    fontWeight: 600,
    color: 'var(--color-text-primary)',
    cursor: 'pointer',
  },
  fieldGroup: {
    display: 'flex',
    flexDirection: 'column',
    gap: '0.25rem',
  },
  fieldLabel: {
    fontSize: '0.68rem',
    fontWeight: 700,
    letterSpacing: '0.04em',
    color: 'var(--color-text-muted)',
  },
  input: {
    padding: '0.48rem 0.65rem',
    borderRadius: 'var(--radius-sm)',
    border: '1px solid var(--border-color-strong)',
    fontSize: '0.82rem',
    backgroundColor: '#ffffff',
    color: 'var(--color-text-primary)',
    width: '100%',
  },
  saveBtn: {
    alignSelf: 'flex-start',
    padding: '0.52rem 1.05rem',
    borderRadius: '9999px',
    border: 'none',
    backgroundColor: '#14181f',
    color: '#ffffff',
    fontSize: '0.78rem',
    fontWeight: 700,
    cursor: 'pointer',
  },
  saveBtnSecondary: {
    padding: '0.52rem 1.05rem',
    borderRadius: '9999px',
    border: '1px solid #d1d5db',
    backgroundColor: '#ffffff',
    color: '#14181f',
    fontSize: '0.78rem',
    fontWeight: 700,
    cursor: 'pointer',
  },
  advancedToggleWrap: {
    borderTop: '1px solid var(--border-color)',
    paddingTop: '0.75rem',
  },
  advancedToggleBtn: {
    background: 'none',
    border: 'none',
    color: 'var(--color-text-secondary)',
    fontSize: '0.78rem',
    fontWeight: 600,
    cursor: 'pointer',
    padding: '0.25rem 0',
  },
  advancedBox: {
    marginTop: '0.75rem',
    padding: '0.9rem',
    backgroundColor: '#f8fafc',
    borderRadius: 'var(--radius-sm)',
    border: '1px solid var(--border-color)',
  },
};
