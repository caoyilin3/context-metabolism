# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

"""演示：价值打分 → 低价值压缩 → 淘汰后从 knowledge_graph 动态召回。"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--llm", action="store_true", help="尝试用本地 1.5B 做压缩摘要")
    args = parser.parse_args()

    from kgm.config import Config
    from kgm.context import ContextManager
    from kgm.kernel import KnowledgeBase
    from kgm.llm import DeepSeekClient

    config = Config.load()
    data = ROOT / "data" / "context-demo"
    if data.exists():
        shutil.rmtree(data)
    kb = KnowledgeBase(config.kg_path, data / "kb.json", data / "audit.jsonl")
    llm = (DeepSeekClient(config.api_key, config.model, config.base_url, config.timeout)
           if args.llm else None)

    ctx = ContextManager(budget_tokens=18, keep_recent=2, kb=kb, llm=llm)
    report = []

    def say(role: str, text: str) -> None:
        turn = ctx.add(role, text)
        line = f"  {turn.id:3} {turn.kind:7} score={turn.score:.1f}  {text}"
        report.append(line)
        print(line)

    report.append("== 1. 价值打分 ==")
    say("user", "你好呀")
    say("user", "我叫曹译霖，正在写知识代谢的论文")
    say("user", "今天天气不错")
    say("user", "中午吃了面条")
    say("user", "晚上看了会儿电影")
    say("assistant", "好的，记下了")

    report.append(f"\n窗口 token：{ctx.tokens()} / 预算 {ctx.budget_tokens}"
                  f"（需要压缩：{ctx.needs_compaction()}）")

    report.append("\n== 2. 低价值压缩 ==")
    summary = ctx.compact()
    report.append(f"压缩结果：{summary.text if summary else '无低价值片段可压缩'}")
    report.append(f"压缩后 token：{ctx.tokens()}")
    for message in ctx.messages():
        report.append(f"  [{message['role']}] {message['content']}")

    report.append("\n== 3. 纠错替换 ==")
    say("user", "刚才说错了，我是在写知识代谢的专利")
    report.append("纠正后上下文（旧说法已从窗口剔除）：")
    for message in ctx.messages():
        report.append(f"  [{message['role']}] {message['content']}")

    report.append("\n== 4. 淘汰 + 动态召回 ==")
    say("user", "我的项目叫 KGM，做知识代谢")
    evicted = ctx.evict_to_budget()
    report.append(f"淘汰出窗口：{[t.text for t in evicted]}")
    report.append(f"剩余 token：{ctx.tokens()}")

    fresh = ContextManager(budget_tokens=18, kb=kb)
    for query in ("KGM", "专利", "论文"):
        hits = fresh.recall(query)
        report.append(f"  问：{query} → {len(hits)} 条")
        for item in hits:
            report.append(f"    ← {item.id}  {item.title}  status={item.status.value}")

    report.append("\n== 库内核状态 ==")
    for item in kb.engine.list_by_type("science", include_hidden=True):
        report.append(f"  {item.id}  {item.status.value}  {item.title}")

    out = ROOT / "output" / "context-demo"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.txt").write_text("\n".join(report), encoding="utf-8")
    print(f"\n报告：{out / 'report.txt'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
