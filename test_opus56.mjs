import test from 'node:test'
import assert from 'node:assert/strict'
import { buildPayload, callOpus56, extractResponse, normalizeBaseUrl } from './opus56.mjs'

test('normalizeBaseUrl strips /v1 and rejects bad protocols', () => {
  assert.equal(normalizeBaseUrl('https://modelpop.dev/v1/'), 'https://modelpop.dev')
  assert.throws(() => normalizeBaseUrl('file:///etc/passwd'))
})

test('buildPayload formats native /v1/messages with adaptive thinking and cache_control', () => {
  const p = buildPayload({
    prompt: 'Review this Go handler',
    system: 'Be strict',
    effort: 'high',
    maxTokens: 8192,
    cacheSystem: true,
  })
  assert.equal(p.model, 'claude-opus-5-6')
  assert.deepEqual(p.thinking, { type: 'adaptive' })
  assert.deepEqual(p.output_config, { effort: 'high' })
  assert.deepEqual(p.system[0].cache_control, { type: 'ephemeral' })
})

test('buildPayload rejects invalid effort or out-of-range maxTokens', () => {
  assert.throws(() => buildPayload({ prompt: '  ' }))
  assert.throws(() => buildPayload({ prompt: 'hi', effort: 'extreme' }))
  assert.throws(() => buildPayload({ prompt: 'hi', maxTokens: 128001 }))
})

test('extractResponse separates thinking and text blocks', () => {
  const res = extractResponse(
    {
      content: [
        { type: 'thinking', thinking: 'internal', signature: 'sig' },
        { type: 'text', text: 'Ship it.' },
      ],
    },
    'messages'
  )
  assert.equal(res.thinking, 'internal')
  assert.equal(res.text, 'Ship it.')
})

test('callOpus56 falls back cleanly from 503 on opus-5-6 to claude-opus-5-5', async () => {
  const seenModels = []
  const origFetch = globalThis.fetch
  globalThis.fetch = async (_url, init) => {
    const body = JSON.parse(init.body)
    seenModels.push(body.model)
    if (body.model === 'claude-opus-5-6') {
      return new Response(JSON.stringify({ error: 'busy' }), { status: 503 })
    }
    return new Response(
      JSON.stringify({
        content: [{ type: 'text', text: 'Fallback OK' }],
        usage: { input_tokens: 12, output_tokens: 4 },
      }),
      { status: 200 }
    )
  }
  try {
    const res = await callOpus56({
      prompt: 'hi',
      apiKey: 'sk-test',
      maxRetries: 1,
      fallbackModel: 'claude-opus-5-5',
    })
    assert.equal(res.text, 'Fallback OK')
    assert.equal(res.model, 'claude-opus-5-5')
    assert.deepEqual(seenModels, ['claude-opus-5-6', 'claude-opus-5-5'])
  } finally {
    globalThis.fetch = origFetch
  }
})

test('callOpus56 throws explicitly on timeout (never silent success)', async () => {
  const origFetch = globalThis.fetch
  globalThis.fetch = async () => {
    const e = new Error('aborted')
    e.name = 'TimeoutError'
    throw e
  }
  try {
    await assert.rejects(
      () => callOpus56({ prompt: 'hi', apiKey: 'sk-test', maxRetries: 1, timeoutSec: 1 }),
      (err) => err.name === 'TimeoutError'
    )
  } finally {
    globalThis.fetch = origFetch
  }
})
