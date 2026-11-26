# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

"""极快的 OpenAI 兼容 mock：模拟云端响应速度，用来压测并发锁。"""

from __future__ import annotations

import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 18766
MODEL = "fast-mock"
DELAY = float(sys.argv[2]) if len(sys.argv) > 2 else 0.05


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.rstrip("/").endswith("/models"):
            self._json({"object": "list", "data": [{"id": MODEL}]})
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        time.sleep(DELAY)
        if body.get("model") != MODEL:
            self._json({"error": "model not found"}, 400)
            return
        content = json.dumps(
            {"triples": [["某公司", "发布", "X4 模型"]]}, ensure_ascii=False)
        self._json({"choices": [{"message": {"content": content}}]})

    def _json(self, payload, code=200):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        return


if __name__ == "__main__":
    print(f"mock on {PORT} model={MODEL} delay={DELAY}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
