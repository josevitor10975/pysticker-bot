import test from 'node:test';
import assert from 'node:assert/strict';
import { renderTerminalQr, startPairingServer } from './pairing-server.js';

test('renderTerminalQr preserves QR blocks and ANSI background colors', () => {
  const html = renderTerminalQr('\\u001b[40m  \\u001b[47m██\\u001b[0m');
  assert.match(html, /background:#111/);
  assert.match(html, /background:#fff/);
  assert.match(html, /██/);
});

test('renderTerminalQr escapes terminal text before embedding it in HTML', () => {
  const html = renderTerminalQr('<script>alert(1)</script>');
  assert.equal(html.includes('<script>'), false);
  assert.match(html, /&lt;script&gt;/);
});

test('pairing server requires its own Basic auth token and serves live state', async () => {
  const logger = { info() {} };
  const pairing = await startPairingServer(
    { pairingUiToken: 'pairing-secret', pairingUiPort: 0 },
    logger,
  );

  try {
    const baseUrl = `http://127.0.0.1:${pairing.port}`;
    const denied = await fetch(`${baseUrl}/pairing/status`);
    assert.equal(denied.status, 401);

    const authorization = `Basic ${Buffer.from('operator:pairing-secret').toString('base64')}`;
    const page = await fetch(`${baseUrl}/pairing`, {
      headers: { authorization },
    });
    assert.equal(page.status, 200);
    assert.match(page.headers.get('cache-control'), /no-store/);

    pairing.updateQr('\\u001b[40m██\\u001b[0m');
    const status = await fetch(`${baseUrl}/pairing/status`, {
      headers: { authorization },
    });
    assert.equal(status.status, 200);
    const state = await status.json();
    assert.equal(state.connected, false);
    assert.match(state.qrHtml, /██/);

    pairing.setConnected(true);
    const connected = await fetch(`${baseUrl}/pairing/status`, {
      headers: { authorization },
    });
    const connectedState = await connected.json();
    assert.equal(connectedState.connected, true);
    assert.equal(connectedState.qrHtml, null);
  } finally {
    await pairing.stop();
  }
});
