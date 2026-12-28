import { createServer } from 'node:http';
import { timingSafeEqual } from 'node:crypto';

function escapeHtml(value) {
  return value.replace(/[&<>"']/g, (character) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  })[character]);
}

export function renderTerminalQr(output) {
  let background = '#fff';
  let foreground = '#111';
  let html = '';
  let text = '';

  const flush = () => {
    if (!text) return;
    html += `<span style="background:${background};color:${foreground}">${escapeHtml(text)}</span>`;
    text = '';
  };

  for (let index = 0; index < output.length;) {
    if (output[index] === '\u001b' && output[index + 1] === '[') {
      const end = output.indexOf('m', index + 2);
      if (end !== -1) {
        flush();
        const codes = output.slice(index + 2, end).split(';').map((code) => Number(code || 0));
        for (const code of codes) {
          if (code === 0) {
            background = '#fff';
            foreground = '#111';
          } else if (code === 7) {
            [background, foreground] = [foreground, background];
          } else if (code === 27) {
            background = '#fff';
            foreground = '#111';
          } else if (code === 30) {
            foreground = '#111';
          } else if (code === 37) {
            foreground = '#fff';
          } else if (code === 40) {
            background = '#111';
          } else if (code === 47) {
            background = '#fff';
          }
        }
        index = end + 1;
        continue;
      }
    }
    text += output[index];
    index += 1;
  }

  flush();
  return html;
}

function isAuthorized(request, token) {
  const header = request.headers.authorization || '';
  if (!header.startsWith('Basic ')) return false;

  let decoded;
  try {
    decoded = Buffer.from(header.slice(6), 'base64').toString('utf8');
  } catch {
    return false;
  }

  const separator = decoded.indexOf(':');
  if (separator < 0) return false;

  const supplied = Buffer.from(decoded.slice(separator + 1));
  const expected = Buffer.from(token);
  return supplied.length === expected.length && timingSafeEqual(supplied, expected);
}

const PAGE = `<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>PySticker Bot — Pareamento</title>
<style>
:root{color-scheme:dark;font-family:Inter,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:#090909;color:#f5f5f5}
main{width:min(100%,440px);padding:32px;border:1px solid #292929;border-radius:18px;background:#111;text-align:center}
h1{margin:0 0 8px;font-size:23px;letter-spacing:-.04em}
p{margin:0;color:#aaa;line-height:1.55}
#status{margin:24px 0 16px;color:#ddd;font-size:14px}
#qr{display:inline-block;max-width:100%;overflow:auto;padding:12px;background:#fff;color:#000;border-radius:8px;font:9px/9px monospace;white-space:pre}
#qr:empty{display:none}
#hint{margin-top:18px;font-size:13px}
footer{margin-top:28px;color:#666;font-size:11px}
</style>
</head>
<body>
<main>
<h1>PySticker Bot</h1>
<p>Conecte o número dedicado ao bot pelo WhatsApp.</p>
<div id="status" role="status" aria-live="polite">Aguardando o Gateway...</div>
<pre id="qr" aria-label="QR Code de pareamento"></pre>
<p id="hint">Abra o WhatsApp no celular, acesse Aparelhos conectados e leia o QR Code.</p>
<footer>Esta página contém uma credencial temporária de autenticação. Não compartilhe.</footer>
</main>
<script>
const statusNode=document.querySelector('#status');
const qrNode=document.querySelector('#qr');
const hintNode=document.querySelector('#hint');
async function refresh(){
  try{
    const response=await fetch('/pairing/status',{cache:'no-store',credentials:'same-origin'});
    if(!response.ok)throw new Error('Não foi possível consultar o Gateway.');
    const state=await response.json();
    if(state.connected){
      statusNode.textContent='WhatsApp conectado.';
      qrNode.replaceChildren();
      hintNode.textContent='Pareamento concluído. Você já pode fechar esta página.';
    }else if(state.qrHtml){
      statusNode.textContent='Aguardando leitura do QR Code.';
      qrNode.innerHTML=state.qrHtml;
      hintNode.textContent='WhatsApp → Aparelhos conectados → Conectar aparelho. O código é atualizado automaticamente.';
    }else{
      statusNode.textContent='Aguardando o Baileys gerar um QR Code...';
      qrNode.replaceChildren();
    }
  }catch(error){
    statusNode.textContent=error.message;
    qrNode.replaceChildren();
  }
}
refresh();
setInterval(refresh,1000);
</script>
</body>
</html>`;

export async function startPairingServer({ pairingUiToken, pairingUiPort = 3000 }, logger) {
  if (!pairingUiToken) {
    logger.info('Interface de pareamento desativada: PAIRING_UI_TOKEN não configurado.');
    return {
      enabled: false,
      updateQr() { },
      setConnected() { },
      async stop() { },
    };
  }

  const state = { qrHtml: null, connected: false };

  const server = createServer((request, response) => {
    response.setHeader('Cache-Control', 'no-store, no-cache, must-revalidate');
    response.setHeader('Pragma', 'no-cache');
    response.setHeader('X-Content-Type-Options', 'nosniff');
    response.setHeader('Referrer-Policy', 'no-referrer');
    response.setHeader('X-Frame-Options', 'DENY');

    if (!isAuthorized(request, pairingUiToken)) {
      response.writeHead(401, { 'WWW-Authenticate': 'Basic realm="PySticker Pairing", charset="UTF-8"' });
      response.end('Autenticação necessária.');
      return;
    }

    const url = new URL(request.url || '/', 'http://localhost');
    if (request.method !== 'GET') {
      response.writeHead(405, { Allow: 'GET' });
      response.end();
      return;
    }

    if (url.pathname === '/pairing' || url.pathname === '/pairing/') {
      response.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      response.end(PAGE);
      return;
    }

    if (url.pathname === '/pairing/status') {
      response.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
      response.end(JSON.stringify(state));
      return;
    }

    response.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    response.end('Não encontrado.');
  });

  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(pairingUiPort, '0.0.0.0', () => {
      server.removeListener('error', reject);
      resolve();
    });
  });

  logger.info({ port: pairingUiPort }, 'Interface protegida de pareamento disponível.');
  return {
    enabled: true,
    port: server.address().port,
    updateQr(output) {
      state.connected = false;
      state.qrHtml = renderTerminalQr(output);
    },
    setConnected(connected) {
      state.connected = connected;
      if (connected) state.qrHtml = null;
    },
    async stop() {
      await new Promise((resolve, reject) => {
        server.close((error) => (error ? reject(error) : resolve()));
      });
    },
  };
}
