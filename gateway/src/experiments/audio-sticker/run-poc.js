import 'dotenv/config';
import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import pino from 'pino';
import makeWASocket, { useMultiFileAuthState } from '@whiskeysockets/baileys';
import qrcode from 'qrcode-terminal';
import { sendAudioSticker } from './send-audio-sticker.js';

function requiredEnv(name) {
  const value = process.env[name]?.trim();
  if (!value) throw new Error(`Configure ${name} no gateway/.env.`);
  return value;
}

async function main() {
  if (process.env.AUDIO_STICKER_POC_CONFIRM !== 'SEND') {
    throw new Error(
      'Envio bloqueado. Defina AUDIO_STICKER_POC_CONFIRM=SEND para autorizar a POC.',
    );
  }

  const chatJid = requiredEnv('AUDIO_STICKER_TEST_CHAT_JID');
  const stickerPath = resolve(requiredEnv('AUDIO_STICKER_TEST_WEBP'));
  const soundPath = resolve(requiredEnv('AUDIO_STICKER_TEST_OGG'));
  const authDirectory = resolve(process.env.BAILEYS_AUTH_DIR || '.auth');
  const logger = pino({ level: process.env.LOG_LEVEL || 'info' });

  const [stickerBuffer, soundBuffer] = await Promise.all([
    readFile(stickerPath),
    readFile(soundPath),
  ]);

  logger.info(
    {
      chatJid,
      stickerBytes: stickerBuffer.length,
      soundBytes: soundBuffer.length,
    },
    'Arquivos da POC carregados. O Baileys validará os limites e formatos do áudio.',
  );

  const { state, saveCreds } = await useMultiFileAuthState(authDirectory);
  const socket = makeWASocket({
    auth: { creds: state.creds, keys: state.keys },
    logger,
    markOnlineOnConnect: false,
    syncFullHistory: false,
  });

  socket.ev.on('creds.update', saveCreds);

  try {
    await new Promise((resolveConnection, rejectConnection) => {
      const timeout = setTimeout(
        () => rejectConnection(new Error('Tempo limite aguardando conexão WhatsApp.')),
        120_000,
      );

      socket.ev.on('connection.update', ({ connection, lastDisconnect, qr }) => {
        if (qr) {
          logger.info('Leia o QR Code com a conta de teste do WhatsApp.');
          qrcode.generate(qr, { small: true });
        }

        if (connection === 'open') {
          clearTimeout(timeout);
          resolveConnection();
        }

        if (connection === 'close') {
          clearTimeout(timeout);
          rejectConnection(lastDisconnect?.error || new Error('Conexão WhatsApp encerrada.'));
        }
      });
    });

    const sent = await sendAudioSticker(socket, chatJid, stickerBuffer, soundBuffer);
    logger.info(
      { messageId: sent?.key?.id, chatJid },
      'Baileys aceitou o envio de uma única mensagem de figurinha sonora.',
    );
  } finally {
    socket.end(new Error('POC de figurinha sonora encerrada.'));
  }
}

main().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
