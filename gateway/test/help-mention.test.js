import test from 'node:test';
import assert from 'node:assert/strict';
import { resolveHelpMention, updateUsernameCache } from '../src/help-mention.js';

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

test('constrói menção nativa para remetente identificado por JID', async () => {
  const senderId = '5511999999999@s.whatsapp.net';
  const result = await resolveHelpMention({
    senderId,
    usernames: new Map([[senderId, 'jose.vitor']]),
  });

  assert.deepEqual(result, { text: '@jose.vitor', mentions: [senderId] });
});

test('resolve username armazenado no JID equivalente quando remetente usa LID', async () => {
  const senderId = '123456789@lid';
  const phoneJid = '5511999999999@s.whatsapp.net';
  const result = await resolveHelpMention({
    senderId,
    usernames: new Map([[phoneJid, 'jose.vitor']]),
    lidMapping: { getPNForLID: async (lid) => lid === senderId ? phoneJid : null },
  });

  assert.deepEqual(result, { text: '@jose.vitor', mentions: [senderId] });
});

test('resolve username armazenado no LID equivalente quando remetente usa JID', async () => {
  const senderId = '5511999999999@s.whatsapp.net';
  const lid = '123456789@lid';
  const result = await resolveHelpMention({
    senderId,
    usernames: new Map([[lid, 'jose.vitor']]),
    lidMapping: { getLIDForPN: async (jid) => jid === senderId ? lid : null },
  });

  assert.deepEqual(result, { text: '@jose.vitor', mentions: [senderId] });
});

test('usa fallback sem menção quando username não está disponível', async () => {
  const result = await resolveHelpMention({
    senderId: '5511999999999@s.whatsapp.net',
    usernames: new Map(),
  });

  assert.equal(result, null);
});

test('usa fallback quando a resolução JID/LID falha', async () => {
  const result = await resolveHelpMention({
    senderId: '123456789@lid',
    usernames: new Map([['5511999999999@s.whatsapp.net', 'jose.vitor']]),
    lidMapping: { getPNForLID: async () => { throw new Error('mapping unavailable'); } },
  });

  assert.equal(result, null);
});

test('não usa pushName, grupo ou identificador inválido como username', async () => {
  const usernames = new Map([
    ['group@g.us', 'nome_grupo'],
    ['5511999999999@s.whatsapp.net', 'invalid username'],
  ]);

  assert.equal(await resolveHelpMention({
    senderId: 'group@g.us',
    usernames,
  }), null);
  assert.equal(await resolveHelpMention({
    senderId: '5511999999999@s.whatsapp.net',
    usernames,
  }), null);
});
