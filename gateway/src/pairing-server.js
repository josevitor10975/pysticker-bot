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
<meta name="theme-color" content="#f5f5f5">
<title>PySticker Bot — Pareamento</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Roboto:wght@300;400;500;600;700&display=swap" rel="stylesheet">
<style>
:root {
  color-scheme: light;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", sans-serif;
  font-synthesis: none;
  text-rendering: optimizeLegibility;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  background: #f5f5f5;
  color: #1d1d1f;
}
* { box-sizing: border-box; }
body {
  min-height: 100vh;
  margin: 0;
  display: grid;
  place-items: center;
  padding: 32px 20px;
  background: #f5f5f5;
}
main {
  width: min(100%, 460px);
  padding: 42px;
  border: 1px solid rgba(0,0,0,.055);
  border-radius: 24px;
  background: rgba(255,255,255,.98);
  box-shadow: 0 2px 8px rgba(0,0,0,.025), 0 12px 28px rgba(0,0,0,.045), 0 30px 70px rgba(0,0,0,.075), 0 60px 110px rgba(0,0,0,.035);
}
.brand {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  margin-bottom: 30px;
}
.brand-mark {
  display: grid;
  width: 34px;
  height: 34px;
  place-items: center;
  border-radius: 10px;
  background: #171717;
  color: #fff;
}
.brand-name {
  color: #171717;
  font-size: 16px;
  font-weight: 600;
  letter-spacing: -.025em;
}
h1 {
  margin: 0;
  color: #171717;
  font-size: 30px;
  font-weight: 500;
  letter-spacing: -.045em;
  line-height: 1.2;
  text-align: center;
}
.subtitle {
  max-width: 310px;
  margin: 10px auto 0;
  color: #737373;
  font-size: 16px;
  font-weight: 400;
  line-height: 1.55;
  text-align: center;
}
.status {
  display: flex;
  min-height: 50px;
  align-items: center;
  justify-content: center;
  gap: 9px;
  margin: 28px 0 16px;
  padding: 10px 14px;
  border: 1px solid #e5e5e5;
  border-radius: 10px;
  background: #fafafa;
  color: #525252;
  font-size: 14px;
  font-weight: 500;
  text-align: center;
}
.status-dot {
  width: 7px;
  height: 7px;
  flex: 0 0 7px;
  border-radius: 50%;
  background: #a3a3a3;
}
.status[data-state="connected"] {
  border-color: #d4d4d4;
  background: #f5f5f5;
  color: #171717;
}
.status[data-state="connected"] .status-dot { background: #171717; }
.qr-stage {
  display: grid;
  place-items: center;
  min-height: 300px;
  padding: 18px;
  border: 1px solid #e8e8ed;
  border-radius: 18px;
  background: linear-gradient(145deg, #f8f8fa, #f1f1f3);
  box-shadow: inset 0 1px 2px rgba(255,255,255,.9), 0 5px 16px rgba(0,0,0,.035);
}
.qr-stage[hidden] { display: none; }
#qr {
  display: block;
  max-width: 100%;
  margin: 0;
  overflow: auto;
  padding: 13px;
  border-radius: 10px;
  box-shadow: 0 2px 8px rgba(0,0,0,.055);
  background: #fff;
  color: #000;
  font: 8px/8px monospace;
  white-space: pre;
}
#hint {
  margin: 18px 0 0;
  color: #737373;
  font-size: 15px;
  font-weight: 400;
  line-height: 1.6;
  text-align: center;
}
.steps {
  display: flex;
  justify-content: center;
  gap: 7px;
  margin-top: 12px;
  color: #a3a3a3;
  font-size: 13px;
  font-weight: 400;
  text-align: center;
}
.steps span { color: #525252; font-weight: 500; }
footer {
  margin-top: 28px;
  padding-top: 18px;
  border-top: 1px solid #eee;
  color: #a3a3a3;
  font-size: 12px;
  font-weight: 400;
  line-height: 1.55;
  text-align: center;
}
@media (max-width: 520px) {
  body { padding: 18px 14px; }
  main { padding: 32px 22px; border-radius: 20px; box-shadow: 0 2px 8px rgba(0,0,0,.025), 0 14px 34px rgba(0,0,0,.06), 0 36px 76px rgba(0,0,0,.07); }
  h1 { font-size: 27px; }
  .qr-stage { min-height: 240px; padding: 10px; }
  #qr { font-size: 7px; line-height: 7px; }
}
</style>
</head>
<body>
<main>
  <div class="brand" aria-label="PySticker Bot">
    <span class="brand-mark" aria-hidden="true">
      <svg width="19" height="19" viewBox="0 0 24 24" fill="none">
        <path d="M7 7.5 12 4l5 3.5v6.2c0 3.1-2.1 5.4-5 6.8-2.9-1.4-5-3.7-5-6.8V7.5Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>
        <path d="m9.2 12 1.8 1.8 3.8-4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
      </svg>
    </span>
    <span class="brand-name">PySticker Bot</span>
  </div>

  <h1>Conecte seu WhatsApp</h1>
  <p class="subtitle">Vincule o número que será utilizado pelo PySticker Bot para receber e transformar suas mídias.</p>

  <div id="status" class="status" data-state="waiting" role="status" aria-live="polite">
    <span class="status-dot" aria-hidden="true"></span>
    <span id="status-text">Aguardando o Gateway...</span>
  </div>

  <div id="qr-stage" class="qr-stage" hidden>
    <pre id="qr" aria-label="QR Code de pareamento"></pre>
  </div>

  <p id="hint">Mantenha esta página aberta. O código aparecerá assim que o Gateway estiver pronto.</p>
  <div class="steps" aria-label="Instruções de pareamento">
    <span>WhatsApp</span> / Aparelhos conectados / Conectar aparelho
  </div>

  <footer>Conexão protegida. Não compartilhe esta página nem suas credenciais de acesso.</footer>
</main>
<script>
const statusNode=document.querySelector('#status');
const statusText=document.querySelector('#status-text');
const qrStage=document.querySelector('#qr-stage');
const qrNode=document.querySelector('#qr');
const hintNode=document.querySelector('#hint');
async function refresh(){
  try{
    const response=await fetch('/pairing/status',{cache:'no-store',credentials:'same-origin'});
    if(!response.ok)throw new Error('Não foi possível consultar o Gateway.');
    const state=await response.json();
    if(state.connected){
      statusNode.dataset.state='connected';
      statusText.textContent='WhatsApp conectado';
      qrStage.hidden=true;
      qrNode.replaceChildren();
      hintNode.textContent='Pareamento concluído. Seu WhatsApp já está conectado ao PySticker Bot.';
    }else if(state.qrHtml){
      statusNode.dataset.state='ready';
      statusText.textContent='Aguardando leitura do QR Code';
      qrStage.hidden=false;
      qrNode.innerHTML=state.qrHtml;
      hintNode.textContent='Abra o WhatsApp no celular e escaneie o código exibido acima. O QR Code é atualizado automaticamente.';
    }else{
      statusNode.dataset.state='waiting';
      statusText.textContent='Preparando conexão';
      qrStage.hidden=true;
      qrNode.replaceChildren();
      hintNode.textContent='Mantenha esta página aberta. O código aparecerá assim que o Gateway estiver pronto.';
    }
  }catch(error){
    statusNode.dataset.state='error';
    statusText.textContent=error.message;
    qrStage.hidden=true;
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
