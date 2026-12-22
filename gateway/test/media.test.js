import test from 'node:test';
import assert from 'node:assert/strict';
import {
  extractMedia,
  getOriginMetadata,
  isAuthorizedGroup,
  resolveCommand,
  resolveHelpCommand,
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

test('exige comando .make explícito na legenda da mídia', () => {
  assert.equal(resolveCommand(undefined), null);
  assert.equal(resolveCommand(''), null);
  assert.equal(resolveCommand('legenda comum'), null);
  assert.equal(resolveCommand('.make'), '.make');
  assert.equal(resolveCommand(' .MAKE CLEAN '), '.MAKE CLEAN');
  assert.equal(resolveCommand('.make-something'), null);
});

test('autoriza somente JIDs de grupos cadastrados explicitamente', () => {
  const allowed = new Set(['120363000000000000@g.us']);

  assert.equal(isAuthorizedGroup('120363000000000000@g.us', allowed), true);
  assert.equal(isAuthorizedGroup('120363999999999999@g.us', allowed), false);
  assert.equal(isAuthorizedGroup('5511999999999@s.whatsapp.net', allowed), false);
  assert.equal(isAuthorizedGroup('120363000000000000@g.us', new Set()), false);
  assert.equal(isAuthorizedGroup(null, allowed), false);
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


test('resolve somente reconhece a raiz do comando make e deixa opções para validação', () => {
  assert.equal(resolveCommand('.make .sound'), '.make .sound');
  assert.equal(resolveCommand('.make .silent'), '.make .silent');
  assert.equal(resolveCommand('.make .clean'), '.make .clean');
  assert.equal(resolveCommand('.make sound'), '.make sound');
  assert.equal(resolveCommand('.make .sound extra'), '.make .sound extra');
});

test('reconhece .help isolado em mensagens de texto simples e estendidas', () => {
  assert.equal(resolveHelpCommand({ conversation: '.help' }), true);
  assert.equal(resolveHelpCommand({ conversation: '  .HELP  ' }), true);
  assert.equal(resolveHelpCommand({ extendedTextMessage: { text: '.help' } }), true);
  assert.equal(resolveHelpCommand({
    ephemeralMessage: { message: { conversation: '.help' } },
  }), true);
});

test('não reconhece .help em textos maiores, mensagens citadas ou legendas de mídia', () => {
  assert.equal(resolveHelpCommand({ conversation: '.help agora' }), false);
  assert.equal(resolveHelpCommand({ conversation: 'preciso de .help' }), false);
  assert.equal(resolveHelpCommand({
    extendedTextMessage: {
      text: '.help',
      contextInfo: { quotedMessage: { conversation: 'mensagem anterior' } },
    },
  }), false);
  assert.equal(resolveHelpCommand({
    imageMessage: { caption: '.help', mimetype: 'image/jpeg' },
  }), false);
  assert.equal(resolveHelpCommand({
    videoMessage: { caption: '.help', mimetype: 'video/mp4' },
  }), false);
  assert.equal(resolveHelpCommand({}), false);
});
