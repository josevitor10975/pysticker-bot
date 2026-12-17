import test from 'node:test';
import assert from 'node:assert/strict';
import { waitForJob } from '../src/python-api.js';

const config = {
  pythonApiUrl: 'http://127.0.0.1:8000',
  internalApiToken: 'test-token',
  apiTimeoutMs: 1000,
  jobPollIntervalMs: 1,
  jobPollTimeoutMs: 100,
};

test('consulta o job até receber estado completed', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => { globalThis.fetch = originalFetch; });

  const statuses = ['queued', 'processing', 'completed'];
  const requests = [];

  globalThis.fetch = async (url, options) => {
    requests.push({ url, options });
    const status = statuses.shift();
    return new Response(JSON.stringify({
      job_id: 'job-123',
      status,
      outputs: [],
    }), { status: 200, headers: { 'content-type': 'application/json' } });
  };

  const result = await waitForJob({
    config,
    jobId: 'job-123',
    logger: { debug() {} },
  });

  assert.equal(result.status, 'completed');
  assert.equal(requests.length, 3);
  assert.equal(requests[0].url, 'http://127.0.0.1:8000/internal/v1/jobs/job-123');
  assert.equal(requests[0].options.headers.Authorization, 'Bearer test-token');
});

test('encerra o acompanhamento quando o job falha', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => { globalThis.fetch = originalFetch; });

  globalThis.fetch = async () => new Response(
    JSON.stringify({ job_id: 'job-123', status: 'failed', outputs: [] }),
    { status: 200, headers: { 'content-type': 'application/json' } },
  );

  const result = await waitForJob({ config, jobId: 'job-123' });
  assert.equal(result.status, 'failed');
});

test('rejeita estado de job desconhecido', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => { globalThis.fetch = originalFetch; });

  globalThis.fetch = async () => new Response(
    JSON.stringify({ job_id: 'job-123', status: 'unexpected' }),
    { status: 200, headers: { 'content-type': 'application/json' } },
  );

  await assert.rejects(
    waitForJob({ config, jobId: 'job-123' }),
    /estado de job desconhecido/,
  );
});

test('propaga erro HTTP da consulta', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => { globalThis.fetch = originalFetch; });

  globalThis.fetch = async () => new Response(
    JSON.stringify({ detail: 'Job não encontrado ou expirado.' }),
    { status: 404, headers: { 'content-type': 'application/json' } },
  );

  await assert.rejects(
    waitForJob({ config, jobId: 'missing' }),
    /HTTP 404/,
  );
});

test('encerra o polling quando o tempo máximo é excedido', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => { globalThis.fetch = originalFetch; });

  globalThis.fetch = async () => new Response(
    JSON.stringify({ job_id: 'job-123', status: 'processing' }),
    { status: 200, headers: { 'content-type': 'application/json' } },
  );

  await assert.rejects(
    waitForJob({
      config: { ...config, jobPollIntervalMs: 5, jobPollTimeoutMs: 10 },
      jobId: 'job-123',
      logger: { debug() {} },
    }),
    /Tempo limite de acompanhamento excedido/,
  );
});
