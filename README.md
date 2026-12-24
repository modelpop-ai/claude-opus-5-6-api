# Claude Opus 5.6 & Sonnet 5.6 API SDK & CLI (`claude-opus-5-6-api`)

Minimal, **zero-dependency Python and Node.js 18+ CLI & SDK** for Anthropic's December 2026 flagships **`claude-opus-5-6`** (`$1.25/$6.25` per 1M) and **`claude-sonnet-5-6`** (`$0.62/$3.10` per 1M) — **1M context window**, **128K max output**, spatial vision, and always-on **adaptive thinking** over native **`POST /v1/messages`** and OpenAI-compatible **`POST /v1/chat/completions`** via [ModelPop AI](https://modelpop.dev) — **exact 69% below Anthropic official** (cheaper than even Anthropic's 24h async Batch API!), `$0/mo` subscription, and `0%` top-up fee.

- **Live Model Pricing & Specs (`GET /api/pricing`):** https://modelpop.dev/pricing/claude-opus-5-6 · https://modelpop.dev/pricing/claude-sonnet-5-6
- **Claude Code / Cursor Migration Guide:** https://modelpop.dev/blog/cut-claude-code-cursor-api-bill-2026
- **Agent Prompt Hub (`Accept: text/markdown`):** https://modelpop.dev/prompts/model/llm-agents
- **Open-Source Daily Pricing Tracker:** [modelpop-ai/benchmarks](https://github.com/modelpop-ai/benchmarks) · [Hugging Face Space](https://huggingface.co/spaces/modelpop-ai/multimodal-ai-api-pricing-2026)

---

## Live Audited Pricing Comparison (`claude-opus-5-6` & `claude-sonnet-5-6` · Synced `2026-12-22`)

| Model & Provider | Input (`/1M`) | Output (`/1M`) | Cache Read (`/1M`) | Cache Write 5m / 1h (`/1M`) | Top-Up Fee | Effective Savings |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **ModelPop AI (`claude-opus-5-6`)** | **`$1.25`** | **`$6.25`** | **`$0.0625`** *(95% off)* | **`$1.5625` / `$2.50`** | **`0%`** (`$5` min) | **`-69%` vs Official** *(beats `$2/$10` 24h Batch!)* |
| Anthropic Official (`claude-opus-5-6`) | `$4.00` | `$20.00` | `$0.20` | `$5.00` / `$8.00` | — | Official baseline |
| **ModelPop AI (`claude-sonnet-5-6`)** | **`$0.62`** | **`$3.10`** | **`$0.031`** *(95% off)* | **`$0.775` / `$1.24`** | **`0%`** (`$5` min) | **`-69%` vs Official** *(beats `$1/$5` 24h Batch!)* |
| Anthropic Official (`claude-sonnet-5-6`) | `$2.00` | `$10.00` | `$0.10` | `$2.50` / `$4.00` | — | Official baseline |
| OpenRouter *(Opus 5.6 / Sonnet 5.6 incl. 5.5% fee)* | `$4.22` / `$2.11` | `$21.10` / `$10.55` | `$0.211` / `$0.1055` | — | `5.5%` | **ModelPop saves ~70.4%–70.6%** |

*Honest Day-1 supply & zero-400 note: Both `claude-opus-5-6` and `claude-sonnet-5-6` are in Day-1 early access on a primary tier while additional redundancy tiers roll out (`--fallback-model claude-opus-5-5` or `claude-sonnet-5-5` included). ModelPop's gateway automatically normalizes legacy `thinking.type="between_tools"`, `"disabled"`, and `temperature` payloads on `claude-sonnet-5-6` so existing `5-5` clients upgrade with zero HTTP 400 errors.*

---

## Copy-Ready `cURL` — Native `/v1/messages` with Adaptive Thinking & Prompt Caching

```bash
curl -sS -X POST https://modelpop.dev/v1/messages \
  -H "x-api-key: $MODELPOP_API_KEY" \
  -H "anthropic-version: 2023-06-01" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "claude-opus-5-6",
    "max_tokens": 4096,
    "thinking": { "type": "adaptive" },
    "output_config": { "effort": "medium" },
    "system": [
      {
        "type": "text",
        "text": "You are a senior distributed-systems engineer. Return concise, production-ready answers.",
        "cache_control": { "type": "ephemeral" }
      }
    ],
    "messages": [
      { "role": "user", "content": "Audit a Redis-backed Idempotency-Key lock for split-brain edge cases." }
    ]
  }'
```

*(Swap `"model": "claude-sonnet-5-6"` for `$0.62/$3.10` per 1M tokens — `~16.1M` input / `~3.2M` output tokens per `$10`.)*

---

## 1-Line Claude Code Setup (Save 69% Immediately)

```bash
export ANTHROPIC_BASE_URL="https://modelpop.dev"
export ANTHROPIC_AUTH_TOKEN="sk-your-modelpop-key"
claude --model claude-opus-5-6      # or: claude --model claude-sonnet-5-6
```

---

## Built-In `$0` Pre-Flight Guardrails

1. **Native Adaptive Thinking + Effort Control:** Sets `thinking: {"type": "adaptive"}` and `output_config: {"effort": "low"|"medium"|"high"|"max"}` cleanly on `/v1/messages` (and maps `reasoning_effort` on `/v1/chat/completions`), separating `thinking` and `text` blocks without mutating `thinking.signature`.
2. **Prompt Caching Ready (`$0.0625/1M` Cache Read):** Pass `--cache-system` to attach `cache_control: {"type": "ephemeral"}` to large system prompts or repository context.
3. **128K Output Cap & Origin Safety:** Validates `max_tokens` (`1..128000`) and `http/https` base URLs pre-flight, enforces explicit bounded timeouts (`120s` default — never silent hangs), retries transient `429/5xx`, and supports optional multi-tier `--fallback-model claude-opus-5-5`.

---

## Quick Start — Python (Zero Dependencies Beyond Stdlib)

```bash
export MODELPOP_API_KEY="sk-your-key"   # Create at https://modelpop.dev ($5 min prepaid via Waffo Pancake MoR)

# 1. Native Anthropic /v1/messages with adaptive thinking (effort=high) + prompt caching
python opus56.py \
  --system "You are a principal distributed-systems engineer auditing Go concurrency code." \
  --cache-system \
  --prompt "Audit a Redis-backed Idempotency-Key lock for split-brain edge cases." \
  --effort high \
  --fallback-model claude-opus-5-5

# 2. Live SSE streaming
python opus56.py \
  --prompt "Write a minimal zero-dependency Python retry decorator with jitter." \
  --effort medium \
  --stream

# 3. Drop-in OpenAI-compatible /v1/chat/completions
python opus56.py \
  --endpoint chat \
  --prompt "Summarize the key differences between Claude Opus 5.6 and Opus 5.5 in 4 bullets." \
  --effort low
```

## Quick Start — Node.js 18+ (Zero Dependencies)

```bash
export MODELPOP_API_KEY="sk-your-key"

node opus56.mjs \
  --prompt "Design a zero-downtime Postgres migration for a 100M-row billing ledger." \
  --effort high \
  --fallback-model claude-opus-5-5 \
  --stream
```

## Official Anthropic SDK Drop-In

```python
import anthropic

client = anthropic.Anthropic(
    api_key="sk-your-modelpop-key",
    base_url="https://modelpop.dev",
)
msg = client.messages.create(
    model="claude-opus-5-6",
    max_tokens=4096,
    thinking={"type": "adaptive"},
    output_config={"effort": "medium"},
    messages=[{"role": "user", "content": "Hello from ModelPop AI!"}],
)
print("".join(b.text for b in msg.content if b.type == "text"))
```

---

## Run Unit Tests (`$0`, Offline)

```bash
python -m unittest test_opus56.py -v
node --test test_opus56.mjs
```

## Ecosystem & Billing
- **ModelPop AI Gateway:** https://modelpop.dev · [Live Pricing JSON](https://modelpop.dev/api/pricing) · [30d Reliability Proof](https://modelpop.dev/api/public/reliability)
- **Billing & Refund Boundaries:** One-time prepaid USD packs (`$5 / $20 / $50 / $100`) via **Waffo Pancake MoR** (Visa, Mastercard, AMEX, JCB, Apple Pay, Google Pay, Alipay, WeChat Pay & local wallets); `$0/mo`, `0%` top-up fee. Consumed API credits are strictly non-refundable; remaining unused prepaid balance is refundable within 14 calendar days ([Refund Policy](https://modelpop.dev/refund-policy)).
- **Hosted Remote HTTP MCP (`v1.1.10` · `mcptry 100/100`, `#1` in Design & Creative):** `https://modelpop.dev/mcp` · **Agent Skills (`v1.2.3`):** `npx skills add modelpop-ai/skills`
- **ComfyUI Manager (1-Click, `v1.0.3`) & n8n (`v1.0.6`):** [comfyui-modelpop](https://github.com/modelpop-ai/comfyui-modelpop) · [n8n-nodes-modelpop](https://github.com/modelpop-ai/n8n-nodes-modelpop)
- **Companion Zero-Dependency MIT SDKs:** [`gpt-6-3-astra-api`](https://github.com/modelpop-ai/gpt-6-3-astra-api) · [`seedance-2-6-api`](https://github.com/modelpop-ai/seedance-2-6-api) · [`kling-4-5-api`](https://github.com/modelpop-ai/kling-4-5-api) · [`magi-2-api`](https://github.com/modelpop-ai/magi-2-api) · [`happywan-api`](https://github.com/modelpop-ai/happywan-api) · [`minimax-h3-api`](https://github.com/modelpop-ai/minimax-h3-api) · [`midjourney-rest-api`](https://github.com/modelpop-ai/midjourney-rest-api) · [`nano-banana-3-api`](https://github.com/modelpop-ai/nano-banana-3-api)

## License

MIT — see [`LICENSE`](./LICENSE).
