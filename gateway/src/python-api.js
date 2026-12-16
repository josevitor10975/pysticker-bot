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
