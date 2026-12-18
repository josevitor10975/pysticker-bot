async function requestJob({ config, jobId }) {
  const response = await fetch(
    `${config.pythonApiUrl}/internal/v1/jobs/${encodeURIComponent(jobId)}`,
    {
      method: 'GET',
      headers: {
        Authorization: `Bearer ${config.internalApiToken}`,
      },
      signal: AbortSignal.timeout(config.apiTimeoutMs),
    },
  );

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = payload.detail || response.statusText || 'Falha na API Python.';
    throw new Error(`API Python respondeu HTTP ${response.status}: ${detail}`);
  }

  return payload;
}

export async function waitForJob({ config, jobId, logger }) {
  const startedAt = Date.now();

  while (Date.now() - startedAt < config.jobPollTimeoutMs) {
    const job = await requestJob({ config, jobId });

    if (job.status === 'completed' || job.status === 'failed') {
      return job;
    }

    if (job.status !== 'queued' && job.status !== 'processing') {
      throw new Error(`API Python retornou estado de job desconhecido: ${job.status}`);
    }

    logger?.debug(
      { jobId, status: job.status },
      'Job ainda está em processamento; aguardando próxima consulta.',
    );

    const remaining = config.jobPollTimeoutMs - (Date.now() - startedAt);
    if (remaining <= 0) break;

    await new Promise((resolvePromise) => {
      setTimeout(resolvePromise, Math.min(config.jobPollIntervalMs, remaining));
    });
  }

  throw new Error(`Tempo limite de acompanhamento excedido para o job ${jobId}.`);
}

export async function downloadJobOutput({ config, jobId, outputId, expectedMimeType = 'image/webp' }) {
  const response = await fetch(
    `${config.pythonApiUrl}/internal/v1/jobs/${encodeURIComponent(jobId)}/outputs/${encodeURIComponent(outputId)}`,
    {
      method: 'GET',
      headers: {
        Authorization: `Bearer ${config.internalApiToken}`,
      },
      signal: AbortSignal.timeout(config.apiTimeoutMs),
    },
  );

  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    const detail = payload.detail || response.statusText || 'Falha ao baixar saída da API Python.';
    throw new Error(`API Python respondeu HTTP ${response.status}: ${detail}`);
  }

  const contentType = response.headers.get('content-type')?.split(';', 1)[0].trim().toLowerCase();
  if (contentType !== expectedMimeType) {
    throw new Error(`Tipo de saída inesperado: ${contentType || 'desconhecido'}; esperado: ${expectedMimeType}.`);
  }

  const buffer = Buffer.from(await response.arrayBuffer());
  if (!buffer.length) {
    throw new Error('A API Python retornou uma saída vazia.');
  }

  return buffer;
}

export async function enqueueMedia({
  config,
  buffer,
  fileName,
  mimeType,
  chatId,
  senderId,
  messageId,
  command,
}) {
  const form = new FormData();
  form.append('file', new Blob([buffer], { type: mimeType }), fileName);
  form.append('chat_id', chatId);
  form.append('sender_id', senderId);
  form.append('message_id', messageId);
  form.append('command', command);

  const response = await fetch(
    `${config.pythonApiUrl}/internal/v1/media`,
    {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${config.internalApiToken}`,
      },
      body: form,
      signal: AbortSignal.timeout(config.apiTimeoutMs),
    },
  );

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = payload.detail || response.statusText || 'Falha na API Python.';
    throw new Error(`API Python respondeu HTTP ${response.status}: ${detail}`);
  }

  return payload;
}
