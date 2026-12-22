const MIME_TYPES = {
  'image/jpeg': { mediaType: 'image', extension: '.jpg' },
  'image/png': { mediaType: 'image', extension: '.png' },
  'image/webp': { mediaType: 'image', extension: '.webp' },
  'image/gif': { mediaType: 'image', extension: '.gif' },
  'audio/ogg': { mediaType: 'audio', extension: '.ogg' },
  'video/mp4': { mediaType: 'video', extension: '.mp4' },
};

const MESSAGE_WRAPPERS = [
  'ephemeralMessage',
  'viewOnceMessage',
  'viewOnceMessageV2',
  'viewOnceMessageV2Extension',
  'documentWithCaptionMessage',
];

export function unwrapMessageContent(content) {
  let current = content;

  for (let depth = 0; depth < 6 && current; depth += 1) {
    const wrapper = MESSAGE_WRAPPERS.find((key) => current[key]?.message);
    if (!wrapper) break;
    current = current[wrapper].message;
  }

  return current;
}

function normalizeMimeType(value) {
  return (value || '').split(';', 1)[0].trim().toLowerCase();
}

export function extractMedia(messageContent) {
  const content = unwrapMessageContent(messageContent);
  if (!content) return null;

  const candidates = [
    { key: 'imageMessage', fallbackMime: 'image/jpeg' },
    { key: 'videoMessage', fallbackMime: 'video/mp4' },
    { key: 'audioMessage', fallbackMime: 'audio/ogg' },
    { key: 'documentMessage', fallbackMime: '' },
  ];

  for (const candidate of candidates) {
    const media = content[candidate.key];
    if (!media) continue;

    const mimeType = normalizeMimeType(media.mimetype || candidate.fallbackMime);
    const definition = MIME_TYPES[mimeType];
    if (!definition) return null;

    return {
      ...definition,
      mimeType,
      caption: media.caption || '',
      fileName: media.fileName || `whatsapp-media${definition.extension}`,
      announcedSize: Number(media.fileLength || 0),
      media,
    };
  }

  return null;
}

export function resolveCommand(caption) {
  const value = caption?.trim();
  if (!value || !/^\\.make(?:\\s|$)/i.test(value)) return null;
  return value;
}

export function resolveHelpCommand(messageContent) {
  const content = unwrapMessageContent(messageContent);
  if (!content || extractMedia(content)) return false;

  const text = typeof content.conversation === 'string'
    ? content.conversation
    : content.extendedTextMessage?.text;

  if (typeof text !== 'string') return false;

  const contextInfo = content.extendedTextMessage?.contextInfo;
  if (contextInfo?.quotedMessage) return false;

  return /^\\.help$/i.test(text.trim());
}

export function isAuthorizedGroup(chatId, authorizedGroups) {
  return (
    typeof chatId === 'string' &&
    chatId.endsWith('@g.us') &&
    authorizedGroups instanceof Set &&
    authorizedGroups.has(chatId)
  );
}

export function getOriginMetadata(message) {
  const chatId = message?.key?.remoteJid;
  const senderId = message?.key?.participant || chatId;
  const messageId = message?.key?.id;

  if (!chatId || !senderId || !messageId) return null;

  return { chatId, senderId, messageId };
}
