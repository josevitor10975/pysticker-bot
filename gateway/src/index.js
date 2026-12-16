import pino from 'pino';
import { loadConfig } from './config.js';
import { startWhatsAppGateway } from './whatsapp.js';

async function main() {
  const config = loadConfig();
  const logger = pino({ level: config.logLevel });

  const stop = await startWhatsAppGateway(config, logger);

  const shutdown = async (signal) => {
    logger.info({ signal }, 'Encerrando gateway WhatsApp.');
    await stop();
    process.exit(0);
  };

  process.once('SIGINT', shutdown);
  process.once('SIGTERM', shutdown);
}

main().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
