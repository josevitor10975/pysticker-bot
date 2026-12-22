const USERNAME_PATTERN = /^[a-z0-9._]{3,30}$/i;

function isUserJid(value) {
  return typeof value === 'string'
    && (value.endsWith('@lid') || value.endsWith('@s.whatsapp.net'));
}

export function updateUsernameCache(cache, contacts) {
  for (const contact of contacts || []) {
    if (!isUserJid(contact?.id)) continue;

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

export async function resolveHelpMention({ senderId, usernames, lidMapping }) {
  if (!isUserJid(senderId) || !(usernames instanceof Map)) return null;

  const candidateIds = [senderId];
  try {
    if (senderId.endsWith('@lid') && typeof lidMapping?.getPNForLID === 'function') {
      const phoneJid = await lidMapping.getPNForLID(senderId);
      if (isUserJid(phoneJid) && !candidateIds.includes(phoneJid)) candidateIds.push(phoneJid);
    } else if (
      senderId.endsWith('@s.whatsapp.net')
      && typeof lidMapping?.getLIDForPN === 'function'
    ) {
      const lid = await lidMapping.getLIDForPN(senderId);
      if (isUserJid(lid) && !candidateIds.includes(lid)) candidateIds.push(lid);
    }
  } catch {
    // A mapping lookup is optional; the help command must still work without it.
  }

  for (const candidateId of candidateIds) {
    const username = usernames.get(candidateId);
    if (typeof username === 'string' && USERNAME_PATTERN.test(username)) {
      return { text: `@${username}`, mentions: [senderId] };
    }
  }

  return null;
}
