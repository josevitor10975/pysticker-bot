import 'dotenv/config';
import { resolve } from 'node:path';

function positiveInteger(value, fallback, name) {
  const parsed = Number.parseInt(value ?? '', 10);
  if (!Number.isInteger(parsed) || parsed <= 0) {
    if (value == null || value === '') return fallback;
    throw new Error(`${name} precisa ser um número inteiro positivo.`);
  }
  return parsed;
}

export function loadConfig(env = process.env) {
  const internalApiToken = env.INTERNAL_API_TOKEN?.trim();
  if (!internalApiToken) {
    throw new Error('Configure INTERNAL_API_TOKEN no ambiente do gateway.');
  }

  const pythonApiUrl = new URL(env.PYTHON_API_URL || 'http://127.0.0.1:8000');
  if (!['http:', 'https:'].includes(pythonApiUrl.protocol)) {
    throw new Error('PYTHON_API_URL precisa utilizar HTTP ou HTTPS.');
  }

  const authorizedGroups = new Set(
    (env.AUTHORIZED_GROUPS || '')
      .split(',')
      .map((groupId) => groupId.trim())
      .filter(Boolean),
  );

  for (const groupId of authorizedGroups) {
    if (!groupId.endsWith('@g.us')) {
      throw new Error('AUTHORIZED_GROUPS aceita somente JIDs de grupos terminados em @g.us.');
    }
  }

  return {
    authorizedGroups,
    pythonApiUrl: pythonApiUrl.toString().replace(/\/$/, ''),
    internalApiToken,
    maxUploadBytes:
      positiveInteger(env.MAX_UPLOAD_MB, 15, 'MAX_UPLOAD_MB') * 1024 * 1024,
    apiTimeoutMs: positiveInteger(env.API_TIMEOUT_MS, 60000, 'API_TIMEOUT_MS'),
    jobPollIntervalMs: positiveInteger(env.JOB_POLL_INTERVAL_MS, 2000, 'JOB_POLL_INTERVAL_MS'),
    jobPollTimeoutMs: positiveInteger(env.JOB_POLL_TIMEOUT_MS, 300000, 'JOB_POLL_TIMEOUT_MS'),
    authDirectory: resolve(env.BAILEYS_AUTH_DIR || '.auth'),
    logLevel: env.LOG_LEVEL || 'info',
    pairingUiToken: env.PAIRING_UI_TOKEN?.trim() || '',
    pairingUiPort: positiveInteger(env.PAIRING_UI_PORT, 3000, 'PAIRING_UI_PORT'),
  };
}
