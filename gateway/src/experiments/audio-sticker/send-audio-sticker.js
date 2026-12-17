/**
 * Isolated adapter for Baileys 7.2.3 native sound sticker support.
 * Baileys performs media validation, upload and protobuf wrapping.
 */
export async function sendAudioSticker(socket, chatJid, stickerBuffer, soundBuffer) {
  if (!socket || typeof socket.sendMessage !== 'function') {
    throw new TypeError('Uma conexão Baileys válida é obrigatória.');
  }

  if (typeof chatJid !== 'string' || !chatJid.trim()) {
    throw new TypeError('O JID do chat de teste é obrigatório.');
  }

  if (!Buffer.isBuffer(stickerBuffer) || stickerBuffer.length === 0) {
    throw new TypeError('O arquivo WebP precisa ser um Buffer não vazio.');
  }

  if (!Buffer.isBuffer(soundBuffer) || soundBuffer.length === 0) {
    throw new TypeError('O arquivo de áudio precisa ser um Buffer não vazio.');
  }

  // Baileys 7.2.3 natively accepts { sticker, sound } and sends one message.
  return socket.sendMessage(chatJid, {
    sticker: stickerBuffer,
    sound: soundBuffer,
  });
}
