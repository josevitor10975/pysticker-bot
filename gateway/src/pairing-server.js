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
<meta name="theme-color" content="#ececee">
<title>PySticker Bot — Pareamento</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Schibsted+Grotesk:wght@400;500;600&display=swap" rel="stylesheet">
<style>
:root {
  color-scheme: light;
  --ground: #ececee;
  --paper: #fff;
  --ink: #18181b;
  --body: #55555e;
  --muted: #686871;
  --line: #d6d6da;
  font-family: "Schibsted Grotesk", system-ui, sans-serif;
  -webkit-font-smoothing: antialiased;
  background: var(--ground);
  color: var(--ink);
}
* { box-sizing: border-box; }
body { min-height: 100vh; margin: 0; display: flex; flex-direction: column; padding: 32px; }
body::before {
  content: "";
  position: fixed;
  inset: 0;
  z-index: -1;
  pointer-events: none;
  background: radial-gradient(circle at 100% 0, #8ee6ad, rgba(112,220,151,.38) 18vmax, transparent 40vmax);
}
.site-header {
  width: min(100%, 1120px);
  min-height: 64px;
  margin: 0 auto;
  padding: 10px 18px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  border: 1px solid rgba(255,255,255,.85);
  border-radius: 999px;
  background: rgba(255,255,255,.78);
  box-shadow: 0 8px 28px rgba(24,24,27,.08), 0 1px 3px rgba(24,24,27,.06), inset 0 1px 0 rgba(255,255,255,.9);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
}
.brand { display: flex; align-items: center; gap: 10px; font-size: 15px; font-weight: 600; white-space: nowrap; }
.brand svg { width: 28px; height: 28px; }
.site-nav { display: flex; align-items: center; justify-content: flex-end; gap: 6px; }
.site-nav a {
  padding: 9px 13px;
  border-radius: 999px;
  color: var(--body);
  font-size: 13px;
  font-weight: 500;
  text-decoration: none;
  transition: background .2s ease, color .2s ease;
}
.site-nav a:hover, .site-nav a:focus-visible { background: #edf7ef; color: #176b36; outline: none; }
main {
  flex: 1;
  display: grid;
  grid-template-columns: minmax(0, 400px) minmax(0, 400px);
  align-content: center;
  align-items: center;
  justify-content: center;
  gap: 112px;
  padding: 48px 0;
}
h1 { margin: 0; font-size: 48px; font-weight: 500; line-height: 1.05; letter-spacing: -.035em; text-wrap: balance; }
.subtitle { max-width: 36ch; margin: 20px 0 0; color: var(--body); font-size: 17px; line-height: 1.55; }
ol { margin: 40px 0 0; padding: 0; list-style: none; counter-reset: step; }
li {
  counter-increment: step;
  display: flex;
  gap: 16px;
  padding: 16px 0;
  border-top: 1px solid var(--line);
  font-size: 15px;
  line-height: 1.5;
}
li::before { content: counter(step); width: 12px; color: var(--muted); font-variant-numeric: tabular-nums; }
.pair { display: flex; flex-direction: column; align-items: center; }
.sticker {
  --peel: 40px;
  width: min(100%, 368px);
  aspect-ratio: 1;
  filter: drop-shadow(0 1px 1px rgba(24,24,27,.08)) drop-shadow(0 24px 32px rgba(24,24,27,.10));
  position: relative;
}
.face {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  padding: 28px;
  border-radius: 36px;
  background: var(--paper);
  clip-path: polygon(0 0, 100% 0, 100% calc(100% - var(--peel)), calc(100% - var(--peel)) 100%, 0 100%);
}
.sticker::after {
  content: "";
  position: absolute;
  right: 0;
  bottom: 0;
  width: var(--peel);
  height: var(--peel);
  border-radius: 12px 0 0 0;
  background: linear-gradient(135deg, #f7f7f8 0%, #dcdce0 50%, transparent 50.5%);
}
#qr {
  margin: 0;
  background: #fff;
  color: #000;
  font: 8px/8px monospace;
  white-space: pre;
}
.placeholder { width: 100%; height: 100%; border: 2px dashed var(--line); border-radius: 16px; display: grid; place-items: center; }
.placeholder svg { width: 64px; height: 64px; color: #b4b4bb; }
[hidden] { display: none !important; }
.status { display: flex; align-items: center; gap: 10px; margin: 32px 0 0; font-size: 15px; font-weight: 500; }
.status-dot { width: 8px; height: 8px; flex: none; border-radius: 50%; background: #9a9aa2; }
[data-state="ready"] .status-dot { background: var(--ink); animation: pulse 2s ease-in-out infinite; }
[data-state="connected"] .status-dot { background: var(--ink); }
[data-state="error"] .status-dot { background: transparent; border: 2px solid var(--ink); }
[data-state="connected"] .placeholder { border: 0; }
[data-state="connected"] .placeholder svg { width: 112px; height: 112px; color: var(--ink); }
#hint { max-width: 34ch; min-height: 3em; margin: 8px 0 0; color: var(--body); font-size: 14px; line-height: 1.5; text-align: center; }
footer { color: var(--muted); font-size: 13px; line-height: 1.5; }
@keyframes pulse { 50% { opacity: .25; } }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; } }
@media (max-width: 860px) {
  body { padding: 18px 20px; }
  .site-header { border-radius: 28px; flex-wrap: wrap; justify-content: center; padding: 12px 16px; gap: 8px; }
  .site-nav { width: 100%; flex-wrap: wrap; gap: 2px; justify-content: center; }
  .site-nav a { padding: 8px 10px; }
  main { grid-template-columns: minmax(0, 400px); gap: 48px; padding: 40px 0; }
  h1 { font-size: 36px; }
  .face { padding: 18px; }
  footer { text-align: center; }
}
</style>
</head>
<body>
<header class="site-header">
  <a class="brand" href="https://github.com/josevitor10975/pysticker-bot" target="_blank" rel="noopener noreferrer" aria-label="PySticker Bot no GitHub">
    <svg viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <path d="M4 20.5h11a3.25 3.25 0 0 0 0-6.5H9a3.25 3.25 0 0 1 0-6.5h6" stroke-width="2.5"/>
      <path d="M14 4.5h3.5a3 3 0 0 1 0 6H14Z" fill="#18181b" stroke-width="1.5"/>
      <path d="M20.5 7.5H22l1-1.2M22 7.5l1 1.2" stroke-width="1"/>
      <circle cx="17" cy="6.6" r=".9" fill="#fff" stroke="none"/>
    </svg>
    <span>PySticker Bot</span>
  </a>
  <nav class="site-nav" aria-label="Links do projeto">
    <a href="https://github.com/josevitor10975/pysticker-bot" target="_blank" rel="noopener noreferrer">GitHub</a>
    <a href="https://github.com/josevitor10975/pysticker-bot#readme" target="_blank" rel="noopener noreferrer">Documentação</a>
    <a href="https://github.com/josevitor10975/pysticker-bot/releases" target="_blank" rel="noopener noreferrer">Releases</a>
  </nav>
</header>

<main id="app" data-state="waiting">
  <section>
    <h1>Conecte seu WhatsApp</h1>
    <p class="subtitle">Vincule o número que o bot vai usar para receber e transformar suas mídias.</p>
    <ol aria-label="Como conectar">
      <li>Abra o WhatsApp no celular</li>
      <li>Toque em Aparelhos conectados</li>
      <li>Toque em Conectar aparelho e aponte a câmera para o código</li>
    </ol>
  </section>

  <section class="pair">
    <div class="sticker">
      <div class="face" id="face">
        <pre id="qr" role="img" aria-label="QR Code de pareamento" hidden></pre>
        <div class="placeholder" id="placeholder" aria-hidden="true">
          <svg id="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
            <path id="icon-path" d="M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4"/>
          </svg>
        </div>
      </div>
    </div>
    <p class="status" role="status" aria-live="polite">
      <span class="status-dot" aria-hidden="true"></span>
      <span id="status-text">Aguardando o Gateway</span>
    </p>
    <p id="hint">O código aparece aqui assim que o Gateway estiver pronto.</p>
  </section>
</main>

<footer>Não compartilhe esta página nem suas credenciais de acesso.</footer>

<script>
const $=(s)=>document.querySelector(s);
const app=$('#app');
const face=$('#face');
const qrNode=$('#qr');
const placeholder=$('#placeholder');
const iconPath=$('#icon-path');
const FRAME='M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4';
const CHECK='M5 12.5l4.5 4.5L19 7.5';
let lastQr='';

function fitQr(){
  if(qrNode.hidden)return;
  qrNode.style.zoom=1;
  const space=face.clientWidth-2*parseFloat(getComputedStyle(face).paddingLeft);
  qrNode.style.zoom=Math.min(space/qrNode.offsetWidth,space/qrNode.offsetHeight);
}

function render(name,status,hint,qr){
  app.dataset.state=name;
  if($('#status-text').textContent!==status)$('#status-text').textContent=status;
  $('#hint').textContent=hint;
  qrNode.hidden=!qr;
  placeholder.hidden=Boolean(qr);
  iconPath.setAttribute('d',name==='connected'?CHECK:FRAME);
  if(qr!==lastQr){
    lastQr=qr;
    qrNode.innerHTML=qr;
    fitQr();
  }
}

async function refresh(){
  try{
    const response=await fetch('/pairing/status',{cache:'no-store',credentials:'same-origin'});
    if(!response.ok)throw new Error();
    const state=await response.json();
    if(state.connected){
      render('connected','WhatsApp conectado','Pareamento concluído. Você já pode fechar esta página.','');
    }else if(state.qrHtml){
      render('ready','Aguardando a leitura','O código se atualiza sozinho.',state.qrHtml);
    }else{
      render('waiting','Preparando a conexão','O código aparece aqui assim que o Gateway estiver pronto.','');
    }
  }catch{
    render('error','Sem resposta do Gateway','Verifique se ele está ativo. Uma nova tentativa é feita automaticamente.','');
  }
  setTimeout(refresh,1000);
}
addEventListener('resize',fitQr);
refresh();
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
