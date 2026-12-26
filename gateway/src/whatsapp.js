import makeWASocket, {
  DisconnectReason,
  downloadMediaMessage,
  useMultiFileAuthState,
} from '@whiskeysockets/baileys';
import qrcode from 'qrcode-terminal';
import { startPairingServer } from './pairing-server.js';
import {
  extractMedia,
  getOriginMetadata,
  isAuthorizedGroup,
  resolveCommand,
  resolveHelpCommand,
} from './media.js';
import { HELP_MESSAGE } from './messages.js';
import { inspectHelpMentionSources, resolveHelpMentionWithLookup, updateUsernameCache } from './help-mention.js';
import { downloadJobOutput, enqueueMedia, waitForJob } from './python-api.js';
import { sendAudioSticker } from './experiments/audio-sticker/send-audio-sticker.js';

function statusCodeFromDisconnect(error) {
  return error?.output?.statusCode ?? error?.statusCode;
}

function isCompatibleCommand(command, mediaType) {
  if (command === '.make' || command === '.make .clean') return mediaType === 'image';
  if (command === '.make .silent' || command === '.make .sound') return mediaType === 'video';
  return false;
}

export async function startWhatsAppGateway(config, logger) {
  let socket;
  let reconnectTimer;
  let stopping = false;
  const usernames = new Map();
  const pairingServer = await startPairingServer(config, logger);

  async function handleIncomingMessage(message) {
    if (!message?.message || message.key?.fromMe) return;

    const chatId = message.key?.remoteJid;
    if (!isAuthorizedGroup(chatId, config.authorizedGroups)) {
      logger.debug({ chatId }, 'Evento ignorado: grupo não autorizado.');
      return;
    }

    if (resolveHelpCommand(message.message)) {
      try {
        const senderId = message.key?.participant;
        const alternateSenderId = message.key?.participantAlt;
        const username = message.key?.participantUsername;
        const mentionDiagnostics = inspectHelpMentionSources({
          senderId,
          alternateSenderId,
          username,
          usernames,
        });
        const { mention, lookupStatus } = await resolveHelpMentionWithLookup({
          socket,
          senderId,
          alternateSenderId,
          username,
          usernames,
        });
        const response = mention
          ? { text: `${mention.text}\n\n${HELP_MESSAGE}`, mentions: mention.mentions }
          : { text: HELP_MESSAGE };

        await socket.sendMessage(chatId, response);
        logger.info(
          {
            chatId,
            messageId: message.key?.id,
            mentioned: Boolean(mention),
            mentionDiagnostics: {
              ...mentionDiagnostics,
              cacheSize: usernames.size,
              lookupStatus,
            },
          },
          'Central de ajuda enviada.',
        );
      } catch (error) {
        logger.error(
          { err: error, chatId, messageId: message.key?.id },
          'Falha ao enviar a central de ajuda pelo WhatsApp.',
        );
      }
      return;
    }

    const media = extractMedia(message.message);
    if (!media) return;

    const origin = getOriginMetadata(message);
    if (!origin) {
      logger.warn('Mensagem com mídia ignorada: metadados de origem incompletos.');
      return;
    }

    const command = resolveCommand(media.caption);
    if (!command) {
      logger.debug(
        { chatId: origin.chatId, messageId: origin.messageId },
        'Mídia ignorada: comando .make explícito ausente.',
      );
      return;
    }

    if (!isCompatibleCommand(command.trim().toLowerCase().replace(/\s+/g, ' '), media.mediaType)) {
      logger.warn(
        { messageId: origin.messageId, command, mediaType: media.mediaType },
        'Comando ignorado: combinação de comando e mídia incompatível.',
      );
      return;
    }

    if (media.announcedSize > config.maxUploadBytes) {
      logger.warn(
        { messageId: origin.messageId, announcedSize: media.announcedSize },
        'Mídia ignorada: tamanho anunciado excede MAX_UPLOAD_MB.',
      );
      return;
    }

    logger.info(
      { chatId: origin.chatId, messageId: origin.messageId, mediaType: media.mediaType, command },
      'Mídia recebida do WhatsApp.',
    );

    const buffer = await downloadMediaMessage(
      message,
      'buffer',
      {},
      {
        logger,
        reuploadRequest: socket.updateMediaMessage,
      },
    );

    if (!buffer?.length) {
      logger.warn({ messageId: origin.messageId }, 'A mídia recebida está vazia.');
      return;
    }

    if (buffer.length > config.maxUploadBytes) {
      logger.warn(
        { messageId: origin.messageId, sizeBytes: buffer.length },
        'Mídia ignorada: tamanho baixado excede MAX_UPLOAD_MB.',
      );
      return;
    }

    const accepted = await enqueueMedia({
      config,
      buffer,
      fileName: media.fileName,
      mimeType: media.mimeType,
      chatId: origin.chatId,
      senderId: origin.senderId,
      messageId: origin.messageId,
      command: command.trim().toLowerCase().replace(/\s+/g, ' '),
    });

    logger.info(
      {
        messageId: origin.messageId,
        jobId: accepted.job_id,
        mediaType: accepted.media_type,
        status: accepted.status,
      },
      'API Python aceitou a mídia.',
    );

    const completed = await waitForJob({
      config,
      jobId: accepted.job_id,
      logger,
    });

    if (completed.status !== 'completed') {
      logger.warn(
        { messageId: origin.messageId, jobId: completed.job_id },
        'O processamento da mídia falhou.',
      );
      return;
    }

    const sticker = completed.outputs?.find(
      (output) => output.kind === 'sticker' && output.mime_type === 'image/webp',
    );

    if (!sticker) {
      logger.warn(
        { messageId: origin.messageId, jobId: completed.job_id, outputs: completed.outputs },
        'Processamento concluído, mas não há figurinha WebP para entregar.',
      );
      return;
    }

    const stickerBuffer = await downloadJobOutput({
      config,
      jobId: completed.job_id,
      outputId: sticker.id,
      expectedMimeType: 'image/webp',
    });

    if (completed.command === '.make .sound') {
      const sound = completed.outputs?.find(
        (output) => output.kind === 'audio' && output.mime_type === 'audio/ogg',
      );

      if (!sound) {
        logger.error(
          { messageId: origin.messageId, jobId: completed.job_id },
          'Job .make .sound concluído sem saída de áudio; envio bloqueado.',
        );
        return;
      }

      const soundBuffer = await downloadJobOutput({
        config,
        jobId: completed.job_id,
        outputId: sound.id,
        expectedMimeType: 'audio/ogg',
      });

      await sendAudioSticker(
        socket,
        completed.origin.chat_id,
        stickerBuffer,
        soundBuffer,
      );

      logger.info(
        {
          messageId: origin.messageId,
          jobId: completed.job_id,
          stickerOutputId: sticker.id,
          soundOutputId: sound.id,
          chatId: completed.origin.chat_id,
        },
        'Figurinha sonora enviada em uma única mensagem.',
      );
      return;
    }

    await socket.sendMessage(completed.origin.chat_id, {
      sticker: stickerBuffer,
      mimetype: 'image/webp',
    });

    logger.info(
      {
        messageId: origin.messageId,
        jobId: completed.job_id,
        outputId: sticker.id,
        chatId: completed.origin.chat_id,
      },
      'Figurinha enviada ao chat de origem.',
    );
  }

  async function connect() {
    if (stopping) return;

    const { state, saveCreds } = await useMultiFileAuthState(config.authDirectory);
    socket = makeWASocket({
      auth: {
        creds: state.creds,
        keys: state.keys,
      },
      logger,
      markOnlineOnConnect: false,
      syncFullHistory: false,
    });

    socket.ev.on('creds.update', saveCreds);

    socket.ev.on('contacts.update', (contacts) => {
      updateUsernameCache(usernames, contacts);
    });

    socket.ev.on('connection.update', ({ connection, lastDisconnect, qr }) => {
      if (qr) {
        logger.info('Leia o QR Code abaixo com o WhatsApp do número dedicado ao bot.');
        qrcode.generate(qr, { small: true }, (output) => {
          pairingServer.updateQr(output);
        });
      }

      if (connection === 'open') {
        pairingServer.setConnected(true);
        logger.info('Gateway conectado ao WhatsApp.');
      }

      if (connection === 'close') {
        pairingServer.setConnected(false);
      }

      if (connection === 'close' && !stopping) {
        const statusCode = statusCodeFromDisconnect(lastDisconnect?.error);
        if (statusCode === DisconnectReason.loggedOut) {
          logger.error('Sessão Baileys desconectada. Remova a sessão local e autentique novamente.');
          return;
        }

        logger.warn({ statusCode }, 'Conexão WhatsApp encerrada; tentando reconectar em 3 segundos.');
        clearTimeout(reconnectTimer);
        reconnectTimer = setTimeout(() => {
          connect().catch((error) => {
            logger.error({ err: error }, 'Falha ao reconectar ao WhatsApp.');
          });
        }, 3000);
      }
    });

    socket.ev.on('messages.upsert', ({ messages, type }) => {
      if (type !== 'notify') return;

      for (const message of messages) {
        handleIncomingMessage(message).catch((error) => {
          logger.error(
            { err: error, messageId: message?.key?.id },
            'Falha ao encaminhar ou acompanhar mídia pela API Python.',
          );
        });
      }
    });
  }

  await connect();

  return async function stop() {
    stopping = true;
    clearTimeout(reconnectTimer);
    socket?.end(new Error('Gateway encerrado pelo operador.'));
    await pairingServer.stop();
  };
}
