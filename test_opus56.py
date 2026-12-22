import io
import json
import unittest
import urllib.error
from unittest import mock

import opus56


class _FakeResp:
    def __init__(self, body: bytes):
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __iter__(self):
        return iter(self._body.splitlines(keepends=True))

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestOpus56SDK(unittest.TestCase):
    def test_normalize_base_url(self):
        self.assertEqual(opus56.normalize_base_url("https://modelpop.dev/v1/"), "https://modelpop.dev")
        self.assertEqual(opus56.normalize_base_url("https://modelpop.dev"), "https://modelpop.dev")
        with self.assertRaises(ValueError):
            opus56.normalize_base_url("ftp://modelpop.dev")

    def test_build_messages_payload_with_adaptive_thinking_and_cache(self):
        p = opus56.build_payload(
            "Audit this patch",
            system="You are a strict reviewer.",
            effort="high",
            max_tokens=8192,
            cache_system=True,
        )
        self.assertEqual(p["model"], "claude-opus-5-6")
        self.assertEqual(p["thinking"], {"type": "adaptive"})
        self.assertEqual(p["output_config"], {"effort": "high"})
        self.assertEqual(p["system"][0]["cache_control"], {"type": "ephemeral"})

    def test_build_chat_payload(self):
        p = opus56.build_payload("Hello", endpoint="chat", effort="max", system="Be brief")
        self.assertEqual(p["reasoning_effort"], "max")
        self.assertEqual(p["messages"][0]["role"], "system")

    def test_validation_guards(self):
        with self.assertRaises(ValueError):
            opus56.build_payload("   ")
        with self.assertRaises(ValueError):
            opus56.build_payload("hi", effort="ultra")
        with self.assertRaises(ValueError):
            opus56.build_payload("hi", max_tokens=200000)

    def test_extract_response_messages_and_chat(self):
        m = opus56.extract_response(
            {
                "content": [
                    {"type": "thinking", "thinking": "step 1", "signature": "sig123"},
                    {"type": "text", "text": "Final answer."},
                ]
            },
            endpoint="messages",
        )
        self.assertEqual(m["thinking"], "step 1")
        self.assertEqual(m["text"], "Final answer.")

        c = opus56.extract_response(
            {"choices": [{"message": {"content": "Chat answer", "reasoning_content": "plan"}}]},
            endpoint="chat",
        )
        self.assertEqual(c["text"], "Chat answer")
        self.assertEqual(c["thinking"], "plan")

    def test_retries_and_fallback_to_opus55(self):
        calls = []

        def fake_urlopen(req, timeout=None):
            payload = json.loads(req.data.decode("utf-8"))
            calls.append((req.full_url, req.headers.get("X-api-key"), payload["model"]))
            if payload["model"] == "claude-opus-5-6":
                raise urllib.error.HTTPError(
                    req.full_url, 503, "Service Unavailable", {}, io.BytesIO(b'{"error":"busy"}')
                )
            return _FakeResp(
                json.dumps(
                    {
                        "content": [{"type": "text", "text": "Fallback OK"}],
                        "usage": {"input_tokens": 10, "output_tokens": 5},
                    }
                ).encode("utf-8")
            )

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen), mock.patch("time.sleep"):
            res = opus56.call_opus56(
                "hello",
                api_key="sk-test",
                max_retries=2,
                fallback_model="claude-opus-5-5",
            )
        self.assertEqual(res["text"], "Fallback OK")
        self.assertEqual(res["model"], "claude-opus-5-5")
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0][1], "sk-test")

    def test_timeout_raises_explicit_error(self):
        with mock.patch("urllib.request.urlopen", side_effect=TimeoutError("timed out")), mock.patch("time.sleep"):
            with self.assertRaises(TimeoutError):
                opus56.call_opus56("hello", api_key="sk-test", max_retries=1, timeout=1.0)

    def test_sse_streaming_messages(self):
        sse = (
            b'event: content_block_delta\n'
            b'data: {"type":"content_block_delta","delta":{"type":"thinking_delta","thinking":"hmm"}}\n\n'
            b'event: content_block_delta\n'
            b'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Hello "}}\n\n'
            b'event: content_block_delta\n'
            b'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Opus 5.6"}}\n\n'
        )
        seen = []
        with mock.patch("urllib.request.urlopen", return_value=_FakeResp(sse)):
            res = opus56.call_opus56("hi", api_key="sk-test", stream=True, on_delta=seen.append)
        self.assertEqual(res["text"], "Hello Opus 5.6")
        self.assertEqual(seen, ["Hello ", "Opus 5.6"])


if __name__ == "__main__":
    unittest.main()
