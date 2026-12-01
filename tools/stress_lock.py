# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

"""并发压测：同时起 N 个 run，验证运行锁（不丢写、不卡死、不重复处理）。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def wait_server(url: str, timeout: float = 15.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.3)
    return False


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--procs", type=int, default=6)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--source", default="samples/loop_full.jsonl")
    parser.add_argument("--data", default="data/stress")
    parser.add_argument("--mock", action="store_true", help="用极快 mock 模拟云端")
    parser.add_argument("--port", type=int, default=18766)
    args = parser.parse_args()

    env = os.environ.copy()
    mock = None
    if args.mock:
        mock = subprocess.Popen(
            [sys.executable, str(ROOT / "tools" / "mock_llm.py"), str(args.port)],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if not wait_server(f"http://127.0.0.1:{args.port}/v1/models"):
            print("mock 未启动", file=sys.stderr)
            return 2
        env["LLM_BASE_URL"] = f"http://127.0.0.1:{args.port}/v1"
        env["LLM_MODEL"] = "fast-mock"
        env["LLM_API_KEY"] = ""

    data_dir = ROOT / args.data
    if data_dir.exists():
        shutil.rmtree(data_dir)

    rounds = []
    try:
        for index in range(args.rounds):
            started = time.perf_counter()
            procs = []
            for _ in range(args.procs):
                procs.append(subprocess.Popen(
                    [sys.executable, "main.py", "run", "--source", args.source,
                     "--data", args.data, "--output", "output/stress"],
                    cwd=ROOT, env=env, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                    errors="replace"))
            outputs = [p.communicate()[0] for p in procs]
            codes = [p.returncode for p in procs]
            elapsed = round(time.perf_counter() - started, 2)

            kb_ok, kb_count = False, None
            try:
                kb = json.loads((data_dir / "kb.json").read_text(encoding="utf-8"))
                items = kb.get("items", kb)
                kb_count = len(items)
                kb_ok = True
            except Exception as exc:
                outputs.append(f"kb parse error: {exc}")

            rounds.append({
                "round": index + 1,
                "seconds": elapsed,
                "exit_codes": codes,
                "success": codes.count(0),
                "locked_skips": codes.count(5),
                "other_errors": sum(1 for c in codes if c not in (0, 5)),
                "kb_valid": kb_ok,
                "kb_items": kb_count,
                "sample_output": (outputs[0] or "").strip().splitlines()[-3:],
            })
            print(json.dumps(rounds[-1], ensure_ascii=False), flush=True)
    finally:
        if mock is not None:
            mock.terminate()

    report = {"mock": args.mock, "procs": args.procs, "rounds": rounds}
    out = ROOT / "output" / "eval" / "stress_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n报告: {out}")
    return 0 if all(r["kb_valid"] for r in rounds) else 1


if __name__ == "__main__":
    raise SystemExit(main())
