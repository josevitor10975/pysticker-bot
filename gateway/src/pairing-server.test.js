import test from 'node:test';
import assert from 'node:assert/strict';
import { renderTerminalQr } from './pairing-server.js';

test('renderTerminalQr preserves QR blocks and ANSI background colors', () => {
  const html = renderTerminalQr('\u001b[40m  \u001b[47m██\u001b[0m');
  assert.match(html, /background:#111/);
  assert.match(html, /background:#fff/);
  assert.match(html, /██/);
});

test('renderTerminalQr escapes terminal text before embedding it in HTML', () => {
  const html = renderTerminalQr('<script>alert(1)</script>');
  assert.equal(html.includes('<script>'), false);
  assert.match(html, /&lt;script&gt;/);
});
