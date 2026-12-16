import makeWASocket, {
  DisconnectReason,
  downloadMediaMessage,
  useMultiFileAuthState,
} from '@whiskeysockets/baileys';
import qrcode from 'qrcode-terminal';
import {
  extractMedia,
  getOriginMetadata,
  resolveCommand,
} from './media.js';
import { enqueueMedia } from './python-api.js';

function statusCodeFromDisconnect(error) {
  return error?.output?.statusCode ?? error?.statusCode;
}

export async function startWhatsAppGateway(config, logger) {
  let socket;
  let reconnectTimer;
  let stopping = false;

  async function handleIncomingMessage(message) {
    if (!message?.message || message.key?.fromMe) return;
    if (message.key?.remoteJid === 'status@broadcast') return;

    const media = extractMedia(message.message);
    if (!media) return;

    const origin = getOriginMetadata(message);
    if (!origin) {
      logger.warn('Mensagem com mídia ignorada: metadados de origem incompletos.');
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

    const command = resolveCommand(media.caption);
    const result = await enqueueMedia({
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
        jobId: result.job_id,
        mediaType: result.media_type,
        status: result.status,
      },
      'API Python aceitou a mídia.',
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
            'Falha ao encaminhar mídia para a API Python.',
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
