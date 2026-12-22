const USERNAME_PATTERN = /^[a-z0-9._]{3,30}$/i;

function isUserJid(value) {
  return typeof value === 'string'
    && (value.endsWith('@lid') || value.endsWith('@s.whatsapp.net')
      || value.endsWith('@hosted.lid') || value.endsWith('@hosted'));
}

export function updateUsernameCache(cache, contacts) {
  for (const contact of contacts || []) {
    if (!isUserJid(contact?.id)) continue;

    if (!Object.hasOwn(contact, 'username')) continue;

    if (contact.username === undefined) {
      cache.delete(contact.id);
      continue;
    }

    if (typeof contact.username === 'string' && USERNAME_PATTERN.test(contact.username)) {
      cache.set(contact.id, contact.username);
    } else {
      cache.delete(contact.id);
    }
  }
}

export function resolveHelpMention({ senderId, alternateSenderId, usernames }) {
  if (!isUserJid(senderId) || !(usernames instanceof Map)) return null;

  const candidateIds = [senderId];
  if (isUserJid(alternateSenderId) && !candidateIds.includes(alternateSenderId)) {
    candidateIds.push(alternateSenderId);
  }

  for (const candidateId of candidateIds) {
    const username = usernames.get(candidateId);
    if (typeof username === 'string' && USERNAME_PATTERN.test(username)) {
      return { text: `@${username}`, mentions: [senderId] };
    }
  }

  return null;
}
