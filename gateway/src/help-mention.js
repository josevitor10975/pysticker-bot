const USERNAME_PATTERN = /^[a-z0-9._]{3,30}$/i;

function isUserJid(value) {
  return typeof value === 'string'
    && (value.endsWith('@lid') || value.endsWith('@s.whatsapp.net')
      || value.endsWith('@hosted.lid') || value.endsWith('@hosted'));
}

function isValidUsername(value) {
  return typeof value === 'string' && USERNAME_PATTERN.test(value);
}

export function updateUsernameCache(cache, contacts) {
  for (const contact of contacts || []) {
    if (!isUserJid(contact?.id)) continue;

    if (!Object.hasOwn(contact, 'username')) continue;

    if (contact.username === undefined) {
      cache.delete(contact.id);
      continue;
    }

    if (isValidUsername(contact.username)) {
      cache.set(contact.id, contact.username);
    } else {
      cache.delete(contact.id);
    }
  }
}

export function resolveHelpMention({
  senderId,
  alternateSenderId,
  username,
  usernames,
}) {
  if (!isUserJid(senderId)) return null;

  // The message key is the freshest source: it identifies the username
  // associated with the participant who sent this exact message.
  if (isValidUsername(username)) {
    return { text: `@${username}`, mentions: [senderId] };
  }

  // contacts.update is only a fallback when the message has no usable username.
  if (!(usernames instanceof Map)) return null;

  const candidateIds = [senderId];
  if (isUserJid(alternateSenderId) && !candidateIds.includes(alternateSenderId)) {
    candidateIds.push(alternateSenderId);
  }

  for (const candidateId of candidateIds) {
    const cachedUsername = usernames.get(candidateId);
    if (isValidUsername(cachedUsername)) {
      return { text: `@${cachedUsername}`, mentions: [senderId] };
    }
  }

  return null;
}


function identifierType(value) {
  if (typeof value !== 'string') return 'missing';
  if (value.endsWith('@s.whatsapp.net')) return 'jid';
  if (value.endsWith('@lid')) return 'lid';
  if (value.endsWith('@hosted.lid')) return 'hosted_lid';
  if (value.endsWith('@hosted')) return 'hosted';
  return 'other';
}

export function inspectHelpMentionSources({
  senderId,
  alternateSenderId,
  username,
  usernames,
}) {
  const senderIdValid = isUserJid(senderId);
  const alternateSenderIdValid = isUserJid(alternateSenderId);
  const cache = usernames instanceof Map ? usernames : null;
  const senderCacheHit = Boolean(
    senderIdValid && isValidUsername(cache?.get(senderId)),
  );
  const alternateCacheHit = Boolean(
    alternateSenderIdValid && isValidUsername(cache?.get(alternateSenderId)),
  );
  const messageUsernameValid = isValidUsername(username);

  let source = 'none';
  if (!senderIdValid) source = 'invalid_sender';
  else if (messageUsernameValid) source = 'message';
  else if (senderCacheHit) source = 'cache_sender';
  else if (alternateCacheHit) source = 'cache_alternate';

  return {
    senderIdPresent: typeof senderId === 'string',
    senderIdType: identifierType(senderId),
    alternateSenderIdPresent: typeof alternateSenderId === 'string',
    alternateSenderIdType: identifierType(alternateSenderId),
    messageUsernamePresent: typeof username === 'string',
    messageUsernameValid,
    senderCacheHit,
    alternateCacheHit,
    source,
  };
}
