#!/usr/bin/env python3
"""Zero-dependency Python SDK & CLI for Claude Opus 5.6 via ModelPop AI (https://modelpop.dev).

Pricing: $1.25/1M input · $6.25/1M output · $0.0625/1M cache read (69% off official $4/$20).
Supports both native Anthropic POST /v1/messages (with adaptive thinking effort & prompt caching)
and drop-in OpenAI POST /v1/chat/completions, SSE streaming, bounded timeouts, and 429/5xx retries.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List, Optional

DEFAULT_BASE_URL = "https://modelpop.dev"
DEFAULT_MODEL = "claude-opus-5-6"
DEFAULT_ANTHROPIC_VERSION = "2023-06-01"
VALID_EFFORTS = ("low", "medium", "high", "max")
VALID_ENDPOINTS = ("messages", "chat")


def normalize_base_url(base_url: str) -> str:
    clean = (base_url or DEFAULT_BASE_URL).strip().rstrip("/")
    parsed = urllib.parse.urlparse(clean)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid MODELPOP_BASE_URL: {base_url!r}")
    if clean.endswith("/v1"):
        clean = clean[:-3]
    return clean


def build_payload(
    prompt: str,
    *,
    model: str = DEFAULT_MODEL,
    endpoint: str = "messages",
    system: Optional[str] = None,
    effort: Optional[str] = "medium",
    max_tokens: int = 4096,
    temperature: Optional[float] = None,
    cache_system: bool = False,
    stream: bool = False,
) -> Dict[str, Any]:
    if not prompt or not prompt.strip():
        raise ValueError("prompt must be a non-empty string")
    if endpoint not in VALID_ENDPOINTS:
        raise ValueError(f"endpoint must be one of {VALID_ENDPOINTS}, got {endpoint!r}")
    if effort is not None and effort not in VALID_EFFORTS:
        raise ValueError(f"effort must be one of {VALID_EFFORTS}, got {effort!r}")
    if not isinstance(max_tokens, int) or max_tokens <= 0 or max_tokens > 128000:
        raise ValueError("max_tokens must be an integer between 1 and 128000")

    if endpoint == "messages":
        payload: Dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            if cache_system:
                payload["system"] = [
                    {
                        "type": "text",
                        "text": system,
                        "cache_control": {"type": "ephemeral"},
                    }
                ]
            else:
                payload["system"] = system
        if effort is not None:
            payload["thinking"] = {"type": "adaptive"}
            payload["output_config"] = {"effort": effort}
        if temperature is not None:
            payload["temperature"] = temperature
        if stream:
            payload["stream"] = True
        return payload

    messages: List[Dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": messages,
    }
    if effort is not None:
        payload["reasoning_effort"] = effort
    if temperature is not None:
        payload["temperature"] = temperature
    if stream:
        payload["stream"] = True
    return payload


def extract_response(data: Dict[str, Any], endpoint: str = "messages") -> Dict[str, str]:
    if endpoint == "messages":
        text_parts: List[str] = []
        thinking_parts: List[str] = []
        for block in data.get("content") or []:
            if not isinstance(block, dict):
                continue
            btype = block.get("type")
            if btype == "text" and isinstance(block.get("text"), str):
                text_parts.append(block["text"])
            elif btype == "thinking" and isinstance(block.get("thinking"), str):
                thinking_parts.append(block["thinking"])
        return {"text": "".join(text_parts), "thinking": "".join(thinking_parts)}

    choices = data.get("choices") or []
    if choices and isinstance(choices[0], dict):
        msg = choices[0].get("message") or {}
        content = msg.get("content")
        reasoning = msg.get("reasoning_content") or ""
        text = ""
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            text = "".join(
                b.get("text", "") for b in content if isinstance(b, dict) and isinstance(b.get("text"), str)
            )
        return {"text": text, "thinking": reasoning if isinstance(reasoning, str) else ""}
    return {"text": "", "thinking": ""}


def call_opus56(
    prompt: str,
    *,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    model: str = DEFAULT_MODEL,
    endpoint: str = "messages",
    system: Optional[str] = None,
    effort: Optional[str] = "medium",
    max_tokens: int = 4096,
    temperature: Optional[float] = None,
    cache_system: bool = False,
    stream: bool = False,
    timeout: float = 120.0,
    max_retries: int = 3,
    fallback_model: Optional[str] = None,
    on_delta: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    key = (api_key if api_key is not None else os.environ.get("MODELPOP_API_KEY", "")).strip()
    if not key:
        raise ValueError("Missing MODELPOP_API_KEY (create one at https://modelpop.dev)")
    if timeout <= 0:
        raise ValueError("timeout must be > 0 seconds")

    root = normalize_base_url(base_url or os.environ.get("MODELPOP_BASE_URL", DEFAULT_BASE_URL))
    path = "/v1/messages" if endpoint == "messages" else "/v1/chat/completions"
    url = f"{root}{path}"

    models_to_try = [model]
    if fallback_model and fallback_model != model:
        models_to_try.append(fallback_model)

    last_err: Optional[Exception] = None
    for active_model in models_to_try:
        payload = build_payload(
            prompt,
            model=active_model,
            endpoint=endpoint,
            system=system,
            effort=effort,
            max_tokens=max_tokens,
            temperature=temperature,
            cache_system=cache_system,
            stream=stream,
        )
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream" if stream else "application/json",
            "User-Agent": "modelpop-claude-opus-5-6-api/1.0.0",
        }
        if endpoint == "messages":
            headers["x-api-key"] = key
            headers["anthropic-version"] = DEFAULT_ANTHROPIC_VERSION
        else:
            headers["Authorization"] = f"Bearer {key}"

        for attempt in range(1, max(1, max_retries) + 1):
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    if stream:
                        chunks: List[str] = []
                        for raw_line in resp:
                            line = raw_line.decode("utf-8", "replace").strip()
                            if not line.startswith("data:"):
                                continue
                            data_str = line[5:].strip()
                            if not data_str or data_str == "[DONE]":
                                continue
                            try:
                                ev = json.loads(data_str)
                            except json.JSONDecodeError:
                                continue
                            delta = ""
                            if endpoint == "messages":
                                if ev.get("type") == "content_block_delta":
                                    d = ev.get("delta") or {}
                                    if d.get("type") == "text_delta":
                                        delta = d.get("text") or ""
                            else:
                                choices = ev.get("choices") or []
                                if choices and isinstance(choices[0], dict):
                                    delta = (choices[0].get("delta") or {}).get("content") or ""
                            if delta:
                                chunks.append(delta)
                                if on_delta:
                                    on_delta(delta)
                        return {"text": "".join(chunks), "streamed": True, "endpoint": endpoint, "model": active_model}

                    raw = resp.read().decode("utf-8", "replace")
                    try:
                        parsed = json.loads(raw)
                    except json.JSONDecodeError as je:
                        raise RuntimeError(f"Non-JSON response from {path}: {raw[:200]}") from je
                    extracted = extract_response(parsed, endpoint=endpoint)
                    return {
                        "text": extracted["text"],
                        "thinking": extracted["thinking"],
                        "usage": parsed.get("usage"),
                        "raw": parsed,
                        "endpoint": endpoint,
                        "model": active_model,
                    }
            except urllib.error.HTTPError as e:
                err_body = e.read().decode("utf-8", "replace")[:400]
                if e.code in (429, 500, 502, 503, 504):
                    last_err = RuntimeError(f"HTTP {e.code} ({active_model}): {err_body}")
                    if attempt < max_retries:
                        time.sleep(min(2.0 * attempt, 8.0))
                        continue
                    break
                raise RuntimeError(f"HTTP {e.code} from {path}: {err_body}") from e
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                last_err = TimeoutError(f"Request to {path} ({active_model}) failed: {e}")
                if attempt < max_retries:
                    time.sleep(min(2.0 * attempt, 8.0))
                    continue
                break

    if isinstance(last_err, TimeoutError):
        raise last_err
    raise RuntimeError(f"Failed across {models_to_try}: {last_err}")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Call Claude Opus 5.6 via ModelPop AI ($1.25/$6.25 per 1M, -69% vs official)."
    )
    parser.add_argument("--prompt", required=True, help="User prompt text")
    parser.add_argument("--system", default=None, help="Optional system prompt")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Model ID (default: {DEFAULT_MODEL})")
    parser.add_argument(
        "--fallback-model",
        default=None,
        help="Optional multi-tier failover model on 429/5xx (e.g. claude-opus-5-5 or claude-sonnet-5-5)",
    )
    parser.add_argument(
        "--endpoint",
        choices=VALID_ENDPOINTS,
        default="messages",
        help="API endpoint: native Anthropic 'messages' (/v1/messages) or OpenAI 'chat' (/v1/chat/completions)",
    )
    parser.add_argument(
        "--effort",
        choices=VALID_EFFORTS,
        default="medium",
        help="Adaptive thinking effort level (default: medium)",
    )
    parser.add_argument("--max-tokens", type=int, default=4096, help="Max output tokens (1..128000, default: 4096)")
    parser.add_argument("--temperature", type=float, default=None, help="Optional sampling temperature")
    parser.add_argument(
        "--cache-system",
        action="store_true",
        help="Attach ephemeral prompt cache_control to --system on /v1/messages ($0.0625/1M cache read)",
    )
    parser.add_argument("--stream", action="store_true", help="Stream SSE text tokens live")
    parser.add_argument("--show-thinking", action="store_true", help="Print adaptive thinking summary to stderr")
    parser.add_argument("--timeout", type=float, default=120.0, help="Request timeout in seconds (default: 120)")
    args = parser.parse_args(argv)

    result = call_opus56(
        args.prompt,
        model=args.model,
        fallback_model=args.fallback_model,
        endpoint=args.endpoint,
        system=args.system,
        effort=args.effort,
        max_tokens=args.max_tokens,
        temperature=args.temperature,
        cache_system=args.cache_system,
        stream=args.stream,
        timeout=args.timeout,
        on_delta=(lambda d: (sys.stdout.write(d), sys.stdout.flush())) if args.stream else None,
    )
    if args.stream:
        sys.stdout.write("\n")
    else:
        if args.show_thinking and result.get("thinking"):
            print(f"[thinking]\n{result['thinking']}\n[/thinking]\n", file=sys.stderr)
        print(result["text"])
        if result.get("usage"):
            print(f"\n[model={result['model']} usage] {json.dumps(result['usage'])}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
