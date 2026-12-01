# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

import io
import json
import unittest
import urllib.error
from unittest import mock

from _support import PROJECT_ROOT  # noqa: F401 - 确保 sys.path 生效

from kgm import llm


class FakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def http_error(code, body):
    return urllib.error.HTTPError("http://x", code, "err", {}, io.BytesIO(body.encode("utf-8")))


def make_client(model="deepseek-v4-flash", base_url="http://x"):
    return llm.DeepSeekClient("", model, base_url, timeout=5)


MODELS = [{"id": "local-deepseek"}, {"id": "qwen2.5:7b"}]


def fake_urlopen(request, timeout=None):
    """GET /models 返回模型列表；POST 只接受 local-deepseek。"""
    if request.get_method() == "GET":
        return FakeResponse({"data": MODELS})
    payload = json.loads(request.data.decode("utf-8"))
    if payload["model"] != "local-deepseek":
        raise http_error(400, '{"error":"model not found"}')
    return FakeResponse({"choices": [{"message": {"content": "ok"}}]})


class TestLLMClient(unittest.TestCase):
    def test_401_raises_with_hint(self):
        with mock.patch.object(llm.urllib.request, "urlopen",
                               side_effect=http_error(401, '{"error":"invalid key"}')):
            with self.assertRaises(llm.LLMError) as ctx:
                make_client().chat("s", "u")
        self.assertEqual(ctx.exception.status, 401)
        self.assertIn("invalid key", ctx.exception.body)
        self.assertIn("LLM_API_KEY", str(ctx.exception))

    def test_model_error_switches_to_server_model(self):
        with mock.patch.object(llm.urllib.request, "urlopen", side_effect=fake_urlopen):
            client = make_client()
            self.assertEqual(client.chat("s", "u"), "ok")
        self.assertEqual(client.used_model, "local-deepseek")
        self.assertEqual(client.stats["fallback"], 1)

    def test_no_auth_header_without_key(self):
        captured = {}

        def capture(request, timeout=None):
            captured["headers"] = dict(request.headers)
            return FakeResponse({"choices": [{"message": {"content": "ok"}}]})

        with mock.patch.object(llm.urllib.request, "urlopen", side_effect=capture):
            make_client(model="local-deepseek").chat("s", "u")
        self.assertNotIn("Authorization", captured["headers"])

    def test_auth_header_with_key(self):
        captured = {}

        def capture(request, timeout=None):
            captured["headers"] = dict(request.headers)
            return FakeResponse({"choices": [{"message": {"content": "ok"}}]})

        with mock.patch.object(llm.urllib.request, "urlopen", side_effect=capture):
            llm.DeepSeekClient("sk-local", "m", "http://x").chat("s", "u")
        self.assertEqual(captured["headers"].get("Authorization"), "Bearer sk-local")

    def test_500_retries_then_succeeds(self):
        calls = []

        def fake(request, timeout=None):
            calls.append(1)
            if len(calls) == 1:
                raise http_error(500, "boom")
            return FakeResponse({"choices": [{"message": {"content": "ok"}}]})

        with mock.patch.object(llm.urllib.request, "urlopen", side_effect=fake), \
                mock.patch.object(llm.time, "sleep", lambda *_: None):
            client = make_client(model="local-deepseek")
            self.assertEqual(client.chat("s", "u"), "ok")
        self.assertEqual(client.stats["retries"], 1)

    def test_list_models(self):
        with mock.patch.object(llm.urllib.request, "urlopen", side_effect=fake_urlopen):
            self.assertEqual(make_client().list_models(), ["local-deepseek", "qwen2.5:7b"])

    def test_parse_json_with_code_fence(self):
        self.assertEqual(
            llm.DeepSeekClient._parse_json('```json\n{"items": []}\n```'),
            {"items": []},
        )

    def test_parse_json_rejects_non_json(self):
        with self.assertRaises(llm.LLMError):
            llm.DeepSeekClient._parse_json("抱歉，我无法完成")


def strict_server(request, timeout=None):
    payload = json.loads(request.data.decode("utf-8"))
    if "prefill" in payload:
        raise http_error(400, '{"error":{"message":"unknown field prefill"}}')
    return FakeResponse({"choices": [{"message": {"content": '{"triples":[]}'}}]})


class TestCompatibility(unittest.TestCase):
    def test_prefill_rejected_then_retried_without(self):
        with mock.patch.object(llm.urllib.request, "urlopen", side_effect=strict_server):
            client = make_client(model="local-deepseek")
            payload = client.chat_json("s", "u", prefill='{"triples":[')
        self.assertEqual(payload, {"triples": []})
        self.assertEqual(client.stats["prefill_disabled"], 1)

    def test_think_wrapped_fenced_json(self):
        content = "<think>思考中\n不要输出这个</think>\n```json\n{\"triples\": [[\"A\", \"发布\", \"B\"]]}\n```"
        with mock.patch.object(llm.urllib.request, "urlopen",
                               side_effect=lambda *a, **k: FakeResponse(
                                   {"choices": [{"message": {"content": content}}]})):
            payload = make_client(model="m").chat_json("s", "u")
        self.assertEqual(payload["triples"], [["A", "发布", "B"]])

    def test_clean_content(self):
        self.assertEqual(
            llm.DeepSeekClient._clean_content('<think>x</think>  {"a":1} '),
            '{"a":1}',
        )


class TestUrlNormalization(unittest.TestCase):
    def test_variants(self):
        expected = "http://127.0.0.1:11434/v1/chat/completions"
        self.assertEqual(llm.normalize_chat_url("http://127.0.0.1:11434"), expected)
        self.assertEqual(llm.normalize_chat_url("http://127.0.0.1:11434/"), expected)
        self.assertEqual(llm.normalize_chat_url("http://127.0.0.1:11434/v1"), expected)
        self.assertEqual(llm.normalize_chat_url(expected), expected)


if __name__ == "__main__":
    unittest.main()
