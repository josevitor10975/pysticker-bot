import test from 'node:test';
import assert from 'node:assert/strict';
import { resolveHelpMention, resolveHelpMentionWithLookup, updateUsernameCache } from '../src/help-mention.js';

test('armazena usernames recebidos em contacts.update', () => {
  const usernames = new Map();
  updateUsernameCache(usernames, [
    { id: '5511999999999@s.whatsapp.net', username: 'jose.vitor' },
    { id: '123456789@lid', username: 'usuario_lid' },
  ]);

  assert.equal(usernames.get('5511999999999@s.whatsapp.net'), 'jose.vitor');
  assert.equal(usernames.get('123456789@lid'), 'usuario_lid');
});

test('remove username quando Baileys envia username undefined', () => {
  const usernames = new Map([['123456789@lid', 'usuario_lid']]);
  updateUsernameCache(usernames, [{ id: '123456789@lid', username: undefined }]);
  assert.equal(usernames.has('123456789@lid'), false);
});

test('preserva username em atualização parcial de contato sem campo username', () => {
  const usernames = new Map([['123456789@lid', 'usuario_lid']]);
  updateUsernameCache(usernames, [{ id: '123456789@lid', name: 'Nome de exibição' }]);
  assert.equal(usernames.get('123456789@lid'), 'usuario_lid');
});

test('prioriza participantUsername da mensagem sem depender do cache', () => {
  const senderId = '5511999999999@s.whatsapp.net';
  const result = resolveHelpMention({
    senderId,
    username: 'jose.vitor',
  });

  assert.deepEqual(result, { text: '@jose.vitor', mentions: [senderId] });
});

test('prioriza username da mensagem sobre valor antigo no cache', () => {
  const senderId = '5511999999999@s.whatsapp.net';
  const result = resolveHelpMention({
    senderId,
    username: 'username.atual',
    usernames: new Map([[senderId, 'username.antigo']]),
  });

  assert.deepEqual(result, { text: '@username.atual', mentions: [senderId] });
});

test('usa cache quando participantUsername está ausente ou inválido', () => {
  const senderId = '5511999999999@s.whatsapp.net';
  const result = resolveHelpMention({
    senderId,
    username: 'nome inválido',
    usernames: new Map([[senderId, 'jose.vitor']]),
  });

  assert.deepEqual(result, { text: '@jose.vitor', mentions: [senderId] });
});

test('constrói menção nativa para remetente identificado por JID usando cache', () => {
  const senderId = '5511999999999@s.whatsapp.net';
  const result = resolveHelpMention({
    senderId,
    usernames: new Map([[senderId, 'jose.vitor']]),
  });

  assert.deepEqual(result, { text: '@jose.vitor', mentions: [senderId] });
});

test('resolve username pelo identificador alternativo quando remetente usa LID', () => {
  const senderId = '123456789@lid';
  const phoneJid = '5511999999999@s.whatsapp.net';
  const result = resolveHelpMention({
    senderId,
    alternateSenderId: phoneJid,
    usernames: new Map([[phoneJid, 'jose.vitor']]),
  });

  assert.deepEqual(result, { text: '@jose.vitor', mentions: [senderId] });
});

test('resolve username pelo identificador alternativo quando remetente usa JID', () => {
  const senderId = '5511999999999@s.whatsapp.net';
  const lid = '123456789@lid';
  const result = resolveHelpMention({
    senderId,
    alternateSenderId: lid,
    usernames: new Map([[lid, 'jose.vitor']]),
  });

  assert.deepEqual(result, { text: '@jose.vitor', mentions: [senderId] });
});

test('usa fallback sem menção quando username não está disponível', () => {
  const result = resolveHelpMention({
    senderId: '5511999999999@s.whatsapp.net',
    usernames: new Map(),
  });

  assert.equal(result, null);
});

test('usa fallback quando o identificador alternativo não está disponível', () => {
  const result = resolveHelpMention({
    senderId: '123456789@lid',
    usernames: new Map([['5511999999999@s.whatsapp.net', 'jose.vitor']]),
  });

  assert.equal(result, null);
});

test('não usa pushName, grupo ou identificador inválido como username', () => {
  const usernames = new Map([
    ['group@g.us', 'nome_grupo'],
    ['5511999999999@s.whatsapp.net', 'invalid username'],
  ]);

  assert.equal(resolveHelpMention({
    senderId: 'group@g.us',
    username: 'nome_grupo',
    usernames,
  }), null);
  assert.equal(resolveHelpMention({
    senderId: '5511999999999@s.whatsapp.net',
    username: 'invalid username',
    usernames,
  }), null);
});

test('diagnostica fonte da menção sem expor identificadores ou usernames', async () => {
  const { inspectHelpMentionSources } = await import('../src/help-mention.js');
  const senderId = '5511999999999@s.whatsapp.net';
  const diagnostics = inspectHelpMentionSources({
    senderId,
    alternateSenderId: '123456789@lid',
    username: undefined,
    usernames: new Map([['123456789@lid', 'jose.vitor']]),
  });

  assert.deepEqual(diagnostics, {
    senderIdPresent: true,
    senderIdType: 'jid',
    alternateSenderIdPresent: true,
    alternateSenderIdType: 'lid',
    messageUsernamePresent: false,
    messageUsernameValid: false,
    senderCacheHit: false,
    alternateCacheHit: true,
    source: 'cache_alternate',
  });
  assert.equal(JSON.stringify(diagnostics).includes(senderId), false);
  assert.equal(JSON.stringify(diagnostics).includes('jose.vitor'), false);
});

test('diagnostica ausência de username e cache sem revelar dados pessoais', async () => {
  const { inspectHelpMentionSources } = await import('../src/help-mention.js');
  const diagnostics = inspectHelpMentionSources({
    senderId: '123456789@lid',
    usernames: new Map(),
  });

  assert.equal(diagnostics.senderIdType, 'lid');
  assert.equal(diagnostics.messageUsernameValid, false);
  assert.equal(diagnostics.senderCacheHit, false);
  assert.equal(diagnostics.alternateCacheHit, false);
  assert.equal(diagnostics.source, 'none');
});

test('consulta username ativamente pelo LID quando mensagem e cache não informam', async () => {
  const senderId = '123456789@lid';
  const usernames = new Map();
  const socket = {
    fetchUsernames: async (...ids) => {
      assert.deepEqual(ids, [senderId]);
      return [{ id: senderId, username: 'jose.vitor' }];
    },
  };

  const result = await resolveHelpMentionWithLookup({
    socket, senderId, usernames,
  });

  assert.deepEqual(result, {
    mention: { text: '@jose.vitor', mentions: [senderId] },
    lookupStatus: 'found',
  });
  assert.equal(usernames.get(senderId), 'jose.vitor');
});

test('resolve username quando Baileys retorna resultado associado ao JID alternativo', async () => {
  const senderId = '123456789@lid';
  const alternateSenderId = '5511999999999@s.whatsapp.net';
  const usernames = new Map();
  const socket = {
    fetchUsernames: async (...ids) => {
      assert.deepEqual(ids, [senderId, alternateSenderId]);
      return [{ id: alternateSenderId, username: 'jose.vitor' }];
    },
  };

  const result = await resolveHelpMentionWithLookup({
    socket, senderId, alternateSenderId, usernames,
  });

  assert.deepEqual(result, {
    mention: { text: '@jose.vitor', mentions: [senderId] },
    lookupStatus: 'found',
  });
  assert.equal(usernames.get(alternateSenderId), 'jose.vitor');
});

test('prioriza qualquer username válido entre LID e JID alternativo', async () => {
  const senderId = '123456789@lid';
  const alternateSenderId = '5511999999999@s.whatsapp.net';
  const result = await resolveHelpMentionWithLookup({
    socket: {
      fetchUsernames: async () => [
        { id: senderId, username: null },
        { id: alternateSenderId, username: 'jose.vitor' },
      ],
    },
    senderId,
    alternateSenderId,
    usernames: new Map(),
  });

  assert.deepEqual(result, {
    mention: { text: '@jose.vitor', mentions: [senderId] },
    lookupStatus: 'found',
  });
});

test('não consulta Baileys quando username já está disponível na mensagem ou cache', async () => {
  const senderId = '123456789@lid';
  const socket = { fetchUsernames: async () => { throw new Error('não deveria consultar'); } };

  const fromMessage = await resolveHelpMentionWithLookup({
    socket, senderId, username: 'jose.vitor', usernames: new Map(),
  });
  const fromCache = await resolveHelpMentionWithLookup({
    socket, senderId, usernames: new Map([[senderId, 'jose.vitor']]),
  });

  assert.equal(fromMessage.lookupStatus, 'not_needed');
  assert.equal(fromCache.lookupStatus, 'not_needed');
});

test('trata username null como ausência confirmada sem interromper o comando', async () => {
  const senderId = '123456789@lid';
  const result = await resolveHelpMentionWithLookup({
    socket: { fetchUsernames: async () => [{ id: senderId, username: null }] },
    senderId,
    usernames: new Map(),
  });

  assert.deepEqual(result, { mention: null, lookupStatus: 'not_found' });
});

test('distingue resultado sem correspondência de username ausente', async () => {
  const result = await resolveHelpMentionWithLookup({
    socket: { fetchUsernames: async () => [] },
    senderId: '123456789@lid',
    usernames: new Map(),
  });

  assert.deepEqual(result, { mention: null, lookupStatus: 'no_match' });
});

test('falha na consulta ativa não impede resposta sem menção', async () => {
  const result = await resolveHelpMentionWithLookup({
    socket: { fetchUsernames: async () => { throw new Error('offline'); } },
    senderId: '123456789@lid',
    usernames: new Map(),
  });

  assert.deepEqual(result, { mention: null, lookupStatus: 'error' });
});

test('não tenta consulta ativa sem identificador individual válido', async () => {
  const result = await resolveHelpMentionWithLookup({
    socket: { fetchUsernames: async () => { throw new Error('não deveria consultar'); } },
    senderId: '120363000@g.us',
    usernames: new Map(),
  });

  assert.deepEqual(result, { mention: null, lookupStatus: 'unavailable' });
});

test('aceita username entre 31 e 35 caracteres e rejeita formatos incompatíveis', () => {
  const senderId = '123456789@lid';
  const longUsername = 'a'.repeat(35);
  assert.deepEqual(resolveHelpMention({
    senderId, username: longUsername,
  }), { text: `@${longUsername}`, mentions: [senderId] });

  for (const username of ['.inicio', 'fim.', 'duplo..ponto', 'www.site', 'site.com', 'whatsapp']) {
    assert.equal(resolveHelpMention({ senderId, username }), null, username);
  }
});
