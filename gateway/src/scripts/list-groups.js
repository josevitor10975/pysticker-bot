import 'dotenv/config';
import makeWASocket, {
  DisconnectReason,
  useMultiFileAuthState,
} from '@whiskeysockets/baileys';
import pino from 'pino';
import qrcode from 'qrcode-terminal';
import { resolve } from 'node:path';

const authDirectory = resolve(process.env.BAILEYS_AUTH_DIR || '.auth');
const targetGroupName = (process.env.TARGET_GROUP_NAME || 'PyStickerBot Grupo').trim();

async function main() {
  const { state, saveCreds } = await useMultiFileAuthState(authDirectory);
  const socket = makeWASocket({
    auth: {
      creds: state.creds,
      keys: state.keys,
    },
    logger: pino({ level: 'silent' }),
    markOnlineOnConnect: false,
    syncFullHistory: false,
  });

  let listed = false;

  socket.ev.on('creds.update', saveCreds);

  await new Promise((resolvePromise, rejectPromise) => {
    socket.ev.on('connection.update', async ({ connection, lastDisconnect, qr }) => {
      if (qr) {
        console.log('Escaneie o QR em WhatsApp → Aparelhos conectados → Conectar um aparelho.');
        qrcode.generate(qr, { small: true });
      }

      if (connection === 'open' && !listed) {
        listed = true;

        try {
          const groups = Object.values(await socket.groupFetchAllParticipating());

          console.log(`Grupos encontrados: ${groups.length}\n`);
          for (const group of groups) {
            console.log(`${group.subject} -> ${group.id}`);
          }

          const matches = groups.filter((group) => group.subject === targetGroupName);
          console.log('');

          if (matches.length === 1) {
            console.log(`Grupo encontrado: ${matches[0].subject}`);
            console.log(`JID: ${matches[0].id}`);
          } else if (matches.length > 1) {
            console.log(`Foram encontrados ${matches.length} grupos com o nome exato "${targetGroupName}":`);
            for (const group of matches) console.log(group.id);
            rejectPromise(new Error('Nome de grupo não é único; escolha o JID correto.'));
            return;
          } else {
            console.log(`Nenhum grupo com o nome exato "${targetGroupName}" foi encontrado.`);
            rejectPromise(new Error('Grupo não encontrado. Verifique se a conta conectada participa dele.'));
            return;
          }

          resolvePromise();
        } catch (error) {
          rejectPromise(error);
        } finally {
          socket.end(new Error('Consulta de grupos concluída.'));
        }
      }

      if (connection === 'close' && !listed) {
        const statusCode = lastDisconnect?.error?.output?.statusCode;
        const reason = statusCode === DisconnectReason.loggedOut
          ? 'Sessão desconectada. Remova a pasta de autenticação e autentique novamente.'
          : `Conexão encerrada antes da listagem (status: ${statusCode ?? 'desconhecido'}).`;
        rejectPromise(new Error(reason));
      }
    });
  });
}

main().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
