#!/usr/bin/env node
/**
 * Zero-dependency Node.js 18+ SDK & CLI for Claude Opus 5.6 via ModelPop AI (https://modelpop.dev).
 * Pricing: $1.25/1M input · $6.25/1M output · $0.0625/1M cache read (69% off official $4/$20).
 * Supports native Anthropic POST /v1/messages (adaptive thinking + prompt caching) and OpenAI /v1/chat/completions.
 */

import { fileURLToPath } from 'node:url'

export const DEFAULT_BASE_URL = 'https://modelpop.dev'
export const DEFAULT_MODEL = 'claude-opus-5-6'
export const DEFAULT_ANTHROPIC_VERSION = '2023-06-01'
export const VALID_EFFORTS = new Set(['low', 'medium', 'high', 'max'])
export const VALID_ENDPOINTS = new Set(['messages', 'chat'])

export function normalizeBaseUrl(baseUrl) {
  let clean = (baseUrl || DEFAULT_BASE_URL).trim().replace(/\/+$/, '')
  let parsed
  try {
    parsed = new URL(clean)
  } catch {
    throw new Error(`Invalid MODELPOP_BASE_URL: ${baseUrl}`)
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error(`Unsupported protocol in MODELPOP_BASE_URL: ${parsed.protocol}`)
  }
  if (clean.endsWith('/v1')) clean = clean.slice(0, -3)
  return clean
}

export function buildPayload({
  prompt,
  model = DEFAULT_MODEL,
  endpoint = 'messages',
  system,
  effort = 'medium',
  maxTokens = 4096,
  temperature,
  cacheSystem = false,
  stream = false,
}) {
  if (!prompt || typeof prompt !== 'string' || !prompt.trim()) {
    throw new Error('prompt must be a non-empty string')
  }
  if (!VALID_ENDPOINTS.has(endpoint)) {
    throw new Error(`endpoint must be "messages" or "chat", got "${endpoint}"`)
  }
  if (effort !== undefined && effort !== null && !VALID_EFFORTS.has(effort)) {
    throw new Error(`effort must be low, medium, high, or max, got "${effort}"`)
  }
  if (!Number.isInteger(maxTokens) || maxTokens <= 0 || maxTokens > 128000) {
    throw new Error('maxTokens must be an integer between 1 and 128000')
  }

  if (endpoint === 'messages') {
    const payload = {
      model,
      max_tokens: maxTokens,
      messages: [{ role: 'user', content: prompt }],
    }
    if (system) {
      payload.system = cacheSystem
        ? [{ type: 'text', text: system, cache_control: { type: 'ephemeral' } }]
        : system
    }
    if (effort !== undefined && effort !== null) {
      payload.thinking = { type: 'adaptive' }
      payload.output_config = { effort }
    }
    if (temperature !== undefined) payload.temperature = temperature
    if (stream) payload.stream = true
    return payload
  }

  const messages = []
  if (system) messages.push({ role: 'system', content: system })
  messages.push({ role: 'user', content: prompt })

  const payload = { model, max_tokens: maxTokens, messages }
  if (effort !== undefined && effort !== null) payload.reasoning_effort = effort
  if (temperature !== undefined) payload.temperature = temperature
  if (stream) payload.stream = true
  return payload
}

export function extractResponse(data, endpoint = 'messages') {
  if (endpoint === 'messages') {
    const textParts = []
    const thinkingParts = []
    for (const block of data?.content || []) {
      if (block?.type === 'text' && typeof block.text === 'string') textParts.push(block.text)
      else if (block?.type === 'thinking' && typeof block.thinking === 'string') thinkingParts.push(block.thinking)
    }
    return { text: textParts.join(''), thinking: thinkingParts.join('') }
  }
  const msg = data?.choices?.[0]?.message || {}
  const content = msg.content
  let text = ''
  if (typeof content === 'string') text = content
  else if (Array.isArray(content)) {
    text = content.map((b) => (typeof b?.text === 'string' ? b.text : '')).join('')
  }
  return { text, thinking: typeof msg.reasoning_content === 'string' ? msg.reasoning_content : '' }
}

export async function callOpus56(opts) {
  const apiKey = (opts.apiKey ?? process.env.MODELPOP_API_KEY ?? '').trim()
  if (!apiKey) throw new Error('Missing MODELPOP_API_KEY (create one at https://modelpop.dev)')
  const timeoutMs = (opts.timeoutSec ?? 120) * 1000
  if (timeoutMs <= 0) throw new Error('timeoutSec must be > 0')

  const endpoint = opts.endpoint ?? 'messages'
  const root = normalizeBaseUrl(opts.baseUrl ?? process.env.MODELPOP_BASE_URL ?? DEFAULT_BASE_URL)
  const path = endpoint === 'messages' ? '/v1/messages' : '/v1/chat/completions'
  const url = `${root}${path}`
  const maxRetries = Math.max(1, opts.maxRetries ?? 3)
  const primaryModel = opts.model ?? DEFAULT_MODEL
  const modelsToTry = [primaryModel]
  if (opts.fallbackModel && opts.fallbackModel !== primaryModel) {
    modelsToTry.push(opts.fallbackModel)
  }

  let lastErr
  for (const activeModel of modelsToTry) {
    const payload = buildPayload({ ...opts, model: activeModel, endpoint })
    const headers = {
      'Content-Type': 'application/json',
      Accept: opts.stream ? 'text/event-stream' : 'application/json',
      'User-Agent': 'modelpop-claude-opus-5-6-api/1.0.0',
    }
    if (endpoint === 'messages') {
      headers['x-api-key'] = apiKey
      headers['anthropic-version'] = DEFAULT_ANTHROPIC_VERSION
    } else {
      headers.Authorization = `Bearer ${apiKey}`
    }

    for (let attempt = 1; attempt <= maxRetries; attempt++) {
      try {
        const res = await fetch(url, {
          method: 'POST',
          headers,
          body: JSON.stringify(payload),
          signal: AbortSignal.timeout(timeoutMs),
        })

        if ([429, 500, 502, 503, 504].includes(res.status)) {
          const body = (await res.text()).slice(0, 300)
          lastErr = new Error(`HTTP ${res.status} (${activeModel}): ${body}`)
          if (attempt < maxRetries) {
            await new Promise((r) => setTimeout(r, Math.min(2000 * attempt, 8000)))
            continue
          }
          break
        }
        if (!res.ok) {
          const body = (await res.text()).slice(0, 400)
          throw new Error(`HTTP ${res.status} from ${path}: ${body}`)
        }

        if (opts.stream) {
          const chunks = []
          const decoder = new TextDecoder()
          let buf = ''
          for await (const rawChunk of res.body) {
            buf += decoder.decode(rawChunk, { stream: true })
            const lines = buf.split('\n')
            buf = lines.pop() ?? ''
            for (const line of lines) {
              const trimmed = line.trim()
              if (!trimmed.startsWith('data:')) continue
              const dataStr = trimmed.slice(5).trim()
              if (!dataStr || dataStr === '[DONE]') continue
              let ev
              try {
                ev = JSON.parse(dataStr)
              } catch {
                continue
              }
              const delta =
                endpoint === 'messages'
                  ? ev?.type === 'content_block_delta' && ev?.delta?.type === 'text_delta'
                    ? ev.delta.text || ''
                    : ''
                  : ev?.choices?.[0]?.delta?.content || ''
              if (delta) {
                chunks.push(delta)
                if (opts.onDelta) opts.onDelta(delta)
              }
            }
          }
          return { text: chunks.join(''), streamed: true, endpoint, model: activeModel }
        }

        const textBody = await res.text()
        let parsed
        try {
          parsed = JSON.parse(textBody)
        } catch {
          throw new Error(`Non-JSON response from ${path}: ${textBody.slice(0, 200)}`)
        }
        const extracted = extractResponse(parsed, endpoint)
        return {
          text: extracted.text,
          thinking: extracted.thinking,
          usage: parsed.usage,
          raw: parsed,
          endpoint,
          model: activeModel,
        }
      } catch (err) {
        const retryable =
          err?.name === 'TimeoutError' ||
          err?.name === 'AbortError' ||
          err?.code === 'ECONNRESET' ||
          err?.cause?.code === 'ECONNRESET'
        if (retryable) {
          lastErr = err
          if (attempt < maxRetries) {
            await new Promise((r) => setTimeout(r, Math.min(2000 * attempt, 8000)))
            continue
          }
          break
        }
        throw err
      }
    }
  }
  throw lastErr || new Error(`Failed across ${modelsToTry.join(', ')}`)
}

function parseCli(argv) {
  const out = {
    endpoint: 'messages',
    model: DEFAULT_MODEL,
    effort: 'medium',
    maxTokens: 4096,
    cacheSystem: false,
    stream: false,
    showThinking: false,
    timeoutSec: 120,
  }
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i]
    if (a === '--prompt') out.prompt = argv[++i]
    else if (a === '--system') out.system = argv[++i]
    else if (a === '--model') out.model = argv[++i]
    else if (a === '--fallback-model') out.fallbackModel = argv[++i]
    else if (a === '--endpoint') out.endpoint = argv[++i]
    else if (a === '--effort') out.effort = argv[++i]
    else if (a === '--max-tokens') out.maxTokens = Number.parseInt(argv[++i], 10)
    else if (a === '--temperature') out.temperature = Number.parseFloat(argv[++i])
    else if (a === '--timeout') out.timeoutSec = Number.parseFloat(argv[++i])
    else if (a === '--cache-system') out.cacheSystem = true
    else if (a === '--stream') out.stream = true
    else if (a === '--show-thinking') out.showThinking = true
  }
  return out
}

const isMain = process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]
if (isMain) {
  const args = parseCli(process.argv.slice(2))
  const result = await callOpus56({
    ...args,
    onDelta: args.stream ? (d) => process.stdout.write(d) : undefined,
  })
  if (args.stream) process.stdout.write('\n')
  else {
    if (args.showThinking && result.thinking) {
      console.error(`[thinking]\n${result.thinking}\n[/thinking]\n`)
    }
    console.log(result.text)
    if (result.usage) console.error(`\n[model=${result.model} usage] ${JSON.stringify(result.usage)}`)
  }
}
