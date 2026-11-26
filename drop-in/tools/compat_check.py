# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

"""兼容性实测：同一份代码分别接三种端点风格。

- prefill：支持非标准 prefill 字段（本项目自带的本地服务）
- strict ：严格 OpenAI 兼容，拒绝未知字段（vLLM / 官方 SDK 风格）
- cloud  ：返回 <think>…</think> + 代码块包裹的 JSON（R1 云端风格）
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODE = {"value": "prefill"}
MODEL = "compat-mock"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.rstrip("/").endswith("/models"):
            self._json({"object": "list", "data": [{"id": MODEL}]})
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        if MODE["value"] == "strict" and "prefill" in body:
            self._json({"error": {"message": "unknown field prefill"}}, 400)
            return
        triples = {"triples": [["某公司", "发布", "X4 模型"]]}
        content = json.dumps(triples, ensure_ascii=False)
        if MODE["value"] == "cloud":
            content = "<think>先想想用户要什么</think>\n```json\n" + content + "\n```"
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


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    results = []
    for mode in ("prefill", "strict", "cloud"):
        MODE["value"] = mode
        data_dir = ROOT / "data" / f"compat-{mode}"
        if data_dir.exists():
            shutil.rmtree(data_dir)
        env = os.environ.copy()
        env.update({
            "LLM_BASE_URL": f"http://127.0.0.1:{port}/v1",
            "LLM_MODEL": MODEL,
            "LLM_API_KEY": "",
        })
        proc = subprocess.run(
            [sys.executable, "main.py", "run",
             "--source", "samples/loop_full.jsonl",
             "--data", f"data/compat-{mode}", "--output", "output/compat"],
            cwd=ROOT, env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=180,
        )
        time.sleep(0.2)
        items = None
        try:
            kb = json.loads((data_dir / "kb.json").read_text(encoding="utf-8"))
            payload = kb.get("items", kb)
            items = len(payload)
        except Exception:
            pass
        tail = [line for line in (proc.stdout or "").splitlines() if "失败" in line or "新增" in line]
        results.append({
            "mode": mode, "exit": proc.returncode, "kb_items": items,
            "tail": tail[-2:],
        })
        print(json.dumps(results[-1], ensure_ascii=False), flush=True)

    server.shutdown()
    out = ROOT / "output" / "eval" / "compat_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = all(r["exit"] == 0 and r["kb_items"] for r in results)
    print(f"\n全部模式通过: {ok}  报告: {out}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
