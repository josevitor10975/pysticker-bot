import makeWASocket, {
  DisconnectReason,
  downloadMediaMessage,
  useMultiFileAuthState,
} from '@whiskeysockets/baileys';
import qrcode from 'qrcode-terminal';
import {
  extractMedia,
  getOriginMetadata,
  isAuthorizedGroup,
  resolveCommand,
} from './media.js';
import { downloadJobOutput, enqueueMedia, waitForJob } from './python-api.js';

function statusCodeFromDisconnect(error) {
  return error?.output?.statusCode ?? error?.statusCode;
}

export async function startWhatsAppGateway(config, logger) {
  let socket;
  let reconnectTimer;
  let stopping = false;

  async function handleIncomingMessage(message) {
    if (!message?.message || message.key?.fromMe) return;

    const chatId = message.key?.remoteJid;
    if (!isAuthorizedGroup(chatId, config.authorizedGroups)) {
      logger.debug({ chatId }, 'Evento ignorado: grupo não autorizado.');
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

    if (media.announcedSize > config.maxUploadBytes) {
      logger.warn(
        { messageId: origin.messageId, announcedSize: media.announcedSize },
        'Mídia ignorada: tamanho anunciado excede MAX_UPLOAD_MB.',
      );
      return;
    }

    logger.info(
      { chatId: origin.chatId, messageId: origin.messageId, mediaType: media.mediaType },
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
      command,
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

    if (completed.status === 'completed') {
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
      });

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
      return;
    }

    logger.warn(
      {
        messageId: origin.messageId,
        jobId: completed.job_id,
      },
      'O processamento da mídia falhou.',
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

    socket.ev.on('connection.update', ({ connection, lastDisconnect, qr }) => {
      if (qr) {
        logger.info('Leia o QR Code abaixo com o WhatsApp do número dedicado ao bot.');
        qrcode.generate(qr, { small: true });
      }

      if (connection === 'open') {
        logger.info('Gateway conectado ao WhatsApp.');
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
  };
}
