import test from 'node:test';
import assert from 'node:assert/strict';
import {
  extractMedia,
  getOriginMetadata,
  resolveCommand,
  unwrapMessageContent,
} from '../src/media.js';

test('identifica uma imagem recebida pelo WhatsApp', () => {
  const media = extractMedia({
    imageMessage: { caption: 'minha imagem', mimetype: 'image/jpeg' },
  });

  assert.equal(media.mediaType, 'image');
  assert.equal(media.mimeType, 'image/jpeg');
  assert.equal(media.extension, '.jpg');
  assert.equal(media.caption, 'minha imagem');
});

test('desembrulha mensagens efêmeras e view-once', () => {
  const content = {
    ephemeralMessage: {
      message: {
        viewOnceMessageV2: {
          message: {
            imageMessage: { mimetype: 'image/png' },
          },
        },
      },
    },
  };

  assert.ok(unwrapMessageContent(content).imageMessage);
  assert.equal(extractMedia(content).mimeType, 'image/png');
});

test('reconhece áudio OGG/Opus mesmo com parâmetros no MIME type', () => {
  const media = extractMedia({
    audioMessage: { mimetype: 'audio/ogg; codecs=opus' },
  });

  assert.equal(media.mediaType, 'audio');
  assert.equal(media.mimeType, 'audio/ogg');
  assert.equal(media.extension, '.ogg');
});

test('reconhece vídeo MP4', () => {
  const media = extractMedia({
    videoMessage: { mimetype: 'video/mp4' },
  });

  assert.equal(media.mediaType, 'video');
  assert.equal(media.extension, '.mp4');
});

test('aceita documentos apenas quando o MIME type é suportado', () => {
  const supported = extractMedia({
    documentMessage: { mimetype: 'image/webp', fileName: 'sticker.webp' },
  });
  const unsupported = extractMedia({
    documentMessage: { mimetype: 'application/pdf', fileName: 'file.pdf' },
  });

  assert.equal(supported.fileName, 'sticker.webp');
  assert.equal(supported.mediaType, 'image');
  assert.equal(unsupported, null);
});

test('usa .make por padrão e preserva comandos .make explícitos', () => {
  assert.equal(resolveCommand(undefined), '.make');
  assert.equal(resolveCommand('legenda comum'), '.make');
  assert.equal(resolveCommand(' .MAKE CLEAN '), '.MAKE CLEAN');
});

test('extrai chat, remetente e mensagem sem interpretar os identificadores', () => {
  const metadata = getOriginMetadata({
    key: {
      remoteJid: 'group@g.us',
      participant: 'sender@s.whatsapp.net',
      id: 'message-123',
    },
  });

  assert.deepEqual(metadata, {
    chatId: 'group@g.us',
    senderId: 'sender@s.whatsapp.net',
    messageId: 'message-123',
  });
});

test('retorna null quando faltam metadados de origem', () => {
  assert.equal(getOriginMetadata({ key: { remoteJid: 'chat@g.us' } }), null);
});
