import { resolveApiUrl } from './client';

export interface IntegrationServiceStatus {
  id: string;
  name: string;
  category: string;
  enabled: boolean;
  configured: boolean;
  connected?: boolean | null;
  requires_key: boolean;
  key_env_var?: string | null;
  masked_key?: string | null;
  provider: string;
  details: string;
  meta: Record<string, string>;
}

export interface IntegrationsStatusResponse {
  services: IntegrationServiceStatus[];
  missing_required_keys: string[];
  env_file: string;
}

export interface IntegrationsConfigUpdateRequest {
  ai_enabled?: boolean;
  openai_api_key?: string;
  openai_model?: string;
  telegram_enabled?: boolean;
  telegram_bot_token?: string;
  telegram_bot_username?: string;
  telegram_allowed_chat_ids?: string;
  iot_enabled?: boolean;
  iot_serial_port?: string;
  iot_target_water_body_name?: string;
  weather_api_key?: string;
  weather_provider?: string;
  sentinel_client_id?: string;
  sentinel_client_secret?: string;
  gee_project_id?: string;
}

export async function getIntegrationsStatus(): Promise<IntegrationsStatusResponse> {
  const resp = await fetch(resolveApiUrl('/api/v1/integrations/status'));
  if (!resp.ok) {
    throw new Error(`Failed to fetch integrations status (${resp.status})`);
  }
  return resp.json();
}

export async function updateIntegrationsConfig(
  payload: IntegrationsConfigUpdateRequest,
): Promise<IntegrationsStatusResponse> {
  const resp = await fetch(resolveApiUrl('/api/v1/integrations/config'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!resp.ok) {
    const errText = await resp.text().catch(() => '');
    throw new Error(errText || `Failed to save integration configuration (${resp.status})`);
  }
  return resp.json();
}
