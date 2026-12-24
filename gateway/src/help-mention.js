const USERNAME_PATTERN = /^[a-z0-9._]{3,35}$/i;
const RESERVED_USERNAMES = new Set(['whatsapp', 'instagram', 'facebook', 'oculus']);
const DOMAIN_SUFFIX_PATTERN = /\.(com|org|net|edu|gov|mil|int|biz|info|name|pro|br)$/i;

function isUserJid(value) {
  return typeof value === 'string'
    && (value.endsWith('@lid') || value.endsWith('@s.whatsapp.net')
      || value.endsWith('@hosted.lid') || value.endsWith('@hosted'));
}

function isValidUsername(value) {
  if (typeof value !== 'string' || !USERNAME_PATTERN.test(value)) return false;

  const normalized = value.toLowerCase();
  return /[a-z]/i.test(value)
    && !normalized.startsWith('.')
    && !normalized.endsWith('.')
    && !normalized.includes('..')
    && !normalized.startsWith('www.')
    && !DOMAIN_SUFFIX_PATTERN.test(normalized)
    && !RESERVED_USERNAMES.has(normalized);
}

export function updateUsernameCache(cache, contacts) {
  for (const contact of contacts || []) {
    if (!isUserJid(contact?.id)) continue;
    if (!Object.hasOwn(contact, 'username')) continue;

    if (contact.username === undefined || contact.username === null) {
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

  if (isValidUsername(username)) {
    return { text: `@${username}`, mentions: [senderId] };
  }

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

/**
 * Resolve a help mention from the message, the in-memory contact cache, and
 * finally Baileys' active username lookup. The lookup is deliberately
 * best-effort: it must never prevent the help response from being sent.
 */
export async function resolveHelpMentionWithLookup({
  socket,
  senderId,
  alternateSenderId,
  username,
  usernames,
}) {
  const cachedMention = resolveHelpMention({
    senderId,
    alternateSenderId,
    username,
    usernames,
  });

  if (cachedMention) {
    return { mention: cachedMention, lookupStatus: 'not_needed' };
  }

  if (!isUserJid(senderId) || typeof socket?.fetchUsernames !== 'function') {
    return { mention: null, lookupStatus: 'unavailable' };
  }

  const candidateIds = [senderId];
  if (isUserJid(alternateSenderId) && !candidateIds.includes(alternateSenderId)) {
    candidateIds.push(alternateSenderId);
  }

  try {
    // Baileys accepts multiple JIDs. Query both identities together because
    // the returned username record may be keyed by participantAlt (JID),
    // even when the message sender is represented by a LID.
    const results = await socket.fetchUsernames(...candidateIds);
    console.log('[HELP USERNAME LOOKUP]', {
      isArray: Array.isArray(results),
      count: Array.isArray(results) ? results.length : null,
      results: Array.isArray(results)
        ? results.map((item) => ({
            keys: Object.keys(item ?? {}),
            idType: typeof item?.id,
            idDomain: typeof item?.id === 'string'
              ? item.id.split('@').at(-1)
              : null,
            usernamePresent: typeof item?.username === 'string',
            usernameType: typeof item?.username,
          }))
        : null,
    });
    const matchingResults = Array.isArray(results)
      ? results.filter((item) => candidateIds.includes(item?.id))
      : [];

    if (matchingResults.length === 0) {
      return { mention: null, lookupStatus: 'no_match' };
    }

    const validResult = matchingResults.find((item) => isValidUsername(item?.username));
    if (validResult) {
      usernames?.set(validResult.id, validResult.username);
      return {
        mention: { text: `@${validResult.username}`, mentions: [senderId] },
        lookupStatus: 'found',
      };
    }

    const hasMissingUsername = matchingResults.some(
      (item) => item?.username === null || item?.username === undefined || item?.username === '',
    );
    if (hasMissingUsername) {
      return { mention: null, lookupStatus: 'not_found' };
    }

    return { mention: null, lookupStatus: 'invalid_username' };
  } catch {
    return { mention: null, lookupStatus: 'error' };
  }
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
