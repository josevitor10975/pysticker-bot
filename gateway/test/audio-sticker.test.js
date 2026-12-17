import test from 'node:test';
import assert from 'node:assert/strict';
import { sendAudioSticker } from '../src/experiments/audio-sticker/send-audio-sticker.js';

test('envia sticker e áudio juntos em uma única chamada sendMessage', async () => {
  const sticker = Buffer.from('webp-test');
  const sound = Buffer.from('ogg-test');
  const calls = [];
  const socket = {
    async sendMessage(...args) {
      calls.push(args);
      return { key: { id: 'message-123' } };
    },
  };

  const result = await sendAudioSticker(
    socket,
    '5511999999999@s.whatsapp.net',
    sticker,
    sound,
  );

  assert.equal(calls.length, 1);
  assert.equal(calls[0][0], '5511999999999@s.whatsapp.net');
  assert.deepEqual(calls[0][1], { sticker, sound });
  assert.equal(result.key.id, 'message-123');
});

test('rejeita conexão Baileys inválida', async () => {
  await assert.rejects(
    sendAudioSticker(null, 'chat@s.whatsapp.net', Buffer.from('webp'), Buffer.from('ogg')),
    /conexão Baileys válida/,
  );
});

test('rejeita JID vazio', async () => {
  await assert.rejects(
    sendAudioSticker({ sendMessage() {} }, ' ', Buffer.from('webp'), Buffer.from('ogg')),
    /JID do chat de teste/,
  );
});

test('rejeita sticker vazio ou que não seja Buffer', async () => {
  const socket = { sendMessage() {} };

  await assert.rejects(
    sendAudioSticker(socket, 'chat@s.whatsapp.net', Buffer.alloc(0), Buffer.from('ogg')),
    /WebP precisa ser um Buffer não vazio/,
  );
  await assert.rejects(
    sendAudioSticker(socket, 'chat@s.whatsapp.net', 'sticker.webp', Buffer.from('ogg')),
    /WebP precisa ser um Buffer não vazio/,
  );
});

test('rejeita áudio vazio ou que não seja Buffer', async () => {
  const socket = { sendMessage() {} };

  await assert.rejects(
    sendAudioSticker(socket, 'chat@s.whatsapp.net', Buffer.from('webp'), Buffer.alloc(0)),
    /áudio precisa ser um Buffer não vazio/,
  );
  await assert.rejects(
    sendAudioSticker(socket, 'chat@s.whatsapp.net', Buffer.from('webp'), 'audio.ogg'),
    /áudio precisa ser um Buffer não vazio/,
  );
});
