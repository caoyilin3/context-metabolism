#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

"""kg_metabolism 命令行入口。

    python main.py demo                 # 离线样本跑一遍完整代谢（无需 Key）
    python main.py run                  # 用 DeepSeek 抽取 samples/articles.jsonl
    python main.py run --source x.jsonl --dry-run --no-cleanup
    python main.py status               # 看库里的条目与纠错链
    python main.py cleanup --dry-run    # 只预演清理
    python main.py check                # 检查环境/Key/内核
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))


def _utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _mask(value: str) -> str:
    if not value:
        return "未配置"
    return f"{value[:8]}****{value[-4:]}" if len(value) > 12 else "已配置（过短）"


def cmd_check(args) -> int:
    from kgm.config import Config
    from kgm.kernel import KernelNotFound, load_kernel
    from kgm.llm import DeepSeekClient

    config = Config.load()
    if args.data:
        config.data_dir = Path(args.data)
    print("== 环境 ==")
    print(f"项目   : {PROJECT_ROOT}")
    print(f"数据   : {config.data_dir}")
    print(f"输出   : {config.output_dir}")
    print(f"内核   : {config.kg_path}")
    print(f"端点   : {config.chat_url}  ({'本地' if config.is_local else '远程'})")
    print(f"模型   : {config.model}")
    print(f"API Key: {_mask(config.api_key)}" + ("（本地可不填）" if config.is_local else ""))
    if config.env_loaded:
        print(f".env   : 读取 {len(config.env_loaded)} 项")

    try:
        kg = load_kernel(config.kg_path)
        print(f"内核版本: {getattr(kg, '__version__', '未知')}")
    except KernelNotFound as exc:
        print(f"❌ {exc}")
        return 3

    client = DeepSeekClient(config.api_key, config.model, config.base_url, config.timeout)
    health = client.health()
    if health["reachable"]:
        print(f"端点状态: 可达，{len(health['models'])} 个模型")
        if health["model_available"]:
            print(f"模型检查: ✅ {config.model} 可用")
        else:
            from kgm.local import pick_model
            suggestion = pick_model(health["models"], config.model)
            print(f"模型检查: ⚠️ 服务端没有 {config.model}，建议 LLM_MODEL={suggestion}")
    else:
        print(f"端点状态: ❌ 不可达（{config.chat_url}）")
        print("  本地部署：先启动服务，再运行 python main.py discover 扫描端口")
    return 0


def cmd_discover(args) -> int:
    from kgm.config import Config
    from kgm.local import discover, pick_model

    config = Config.load()
    print(f"扫描常见本地端点（超时 {args.timeout}s）...")
    found = discover(timeout=args.timeout)
    if not found:
        print("\n没有发现本地模型服务。")
        print("  确认 Ollama / vLLM / LM Studio / llama.cpp 已启动；")
        print("  或直接指定：LLM_BASE_URL=http://<host>:<port>/v1")
        return 1

    for item in found:
        print(f"\n[{item['name']}] {item['endpoint']}  ({item['latency_ms']} ms)")
        for model in item["models"][:20]:
            print(f"   - {model}")
        print(f"   建议：LLM_BASE_URL={item['base_url']}")
        print(f"         LLM_MODEL={pick_model(item['models'], config.model)}")
    return 0


def cmd_run(args) -> int:
    from kgm.config import Config
    from kgm.kernel import KernelNotFound
    from kgm.lock import RunLockedError
    from kgm.pipeline import run
    from kgm.report import summary_lines

    config = Config.load()
    if args.data:
        config.data_dir = Path(args.data)
    if args.output:
        config.output_dir = Path(args.output)

    source = Path(args.source) if args.source else PROJECT_ROOT / "samples" / "articles.jsonl"
    fixtures = Path(args.fixtures) if args.fixtures else None

    if not args.offline:
        try:
            config.require_credentials()
        except RuntimeError as exc:
            print(f"❌ {exc}")
            return 2

        if config.is_local:
            from kgm.local import resolve_model

            model, models, reachable = resolve_model(config)
            if not reachable:
                print(f"❌ 本地模型端点不可达：{config.chat_url}")
                print("   先启动本地服务（Ollama / vLLM / LM Studio…），")
                print("   或运行 python main.py discover 自动扫描；")
                print("   没有模型时可用 python main.py demo 走离线样本。")
                return 4
            if model != config.model:
                print(f"ℹ️ 服务端没有 {config.model}，改用 {model}")
                config.model = model

    try:
        result = run(
            config,
            source,
            offline=args.offline,
            do_cleanup=not args.no_cleanup,
            dry_run=args.dry_run,
            fixtures=fixtures,
        )
    except KernelNotFound as exc:
        print(f"❌ {exc}")
        return 3
    except RunLockedError as exc:
        print(f"⏭️ {exc}")
        return 5
    except RuntimeError as exc:  # 缺少 Key、端点不可达等可预期错误
        print(f"❌ {exc}")
        return 2

    print("== 运行完成 ==")
    for line in summary_lines(result):
        print(f"  {line}")
    if result.warnings:
        print(f"  告警 {len(result.warnings)} 条（见报告）")
    print(f"  报告：{result.report_paths.get('markdown', config.output_dir)}")
    return 0 if not result.add_errors else 1


def cmd_demo(args) -> int:
    from kgm.config import Config
    from kgm.pipeline import run
    from kgm.report import summary_lines

    config = Config.load()
    config.data_dir = Path(args.data) if args.data else PROJECT_ROOT / "data"
    config.output_dir = Path(args.output) if args.output else PROJECT_ROOT / "output"
    # demo 每次都从干净的库开始，保证结果可复现
    if config.store_path.exists() and not args.keep:
        config.store_path.unlink()
    if config.audit_path.exists() and not args.keep:
        config.audit_path.unlink()
    tombstones = config.data_dir / "tombstones.json"
    if tombstones.exists() and not args.keep:
        tombstones.unlink()

    result = run(
        config,
        PROJECT_ROOT / "samples" / "articles.jsonl",
        offline=True,
        do_cleanup=True,
        fixtures=PROJECT_ROOT / "samples" / "fixtures" / "extraction_offline.json",
        now=datetime.now(timezone.utc),
    )
    print("== 离线演示（不需要 API Key）==")
    for line in summary_lines(result):
        print(f"  {line}")
    print("\n— 纠错链 —")
    for chain in result.chains:
        corrected_by = [getattr(entry, "id", entry)
                        for entry in chain["chain"].get("corrected_by") or []]
        print(f"  {chain['fake']} ← {chain['supplement']}  corrected_by={corrected_by}")
    print(f"\n报告：{result.report_paths.get('markdown', config.output_dir)}")
    return 0


def cmd_status(args) -> int:
    from kgm.config import Config
    from kgm.pipeline import _snapshot
    from kgm.kernel import KnowledgeBase

    config = Config.load()
    if args.data:
        config.data_dir = Path(args.data)
    if not config.store_path.exists():
        print(f"库不存在: {config.store_path}（先跑 python main.py demo）")
        return 1

    kb = KnowledgeBase(config.kg_path, config.store_path, config.audit_path)
    snapshot = _snapshot(kb)
    print("== 库状态 ==")
    print(json.dumps(snapshot, ensure_ascii=False, indent=2))

    print("\n== 活跃条目 ==")
    for item in kb.list_active():
        print(f"  [{item.content_type:14}] {item.id}  {item.title}")

    print("\n== 错误信息（含已下架）==")
    for item in kb.active_fake_items():
        state = item.status.value
        print(f"  {item.id}  {state}  被 {item.superseded_by} 纠正"
              if item.superseded_by else f"  {item.id}  {state}")

    integrity = kb.integrity()
    print(f"\n完整性: {'OK' if not any(integrity.values()) else integrity}")
    return 0


def cmd_cleanup(args) -> int:
    from kgm.config import Config
    from kgm.kernel import KnowledgeBase

    config = Config.load()
    if args.data:
        config.data_dir = Path(args.data)
    if not config.store_path.exists():
        print(f"库不存在: {config.store_path}")
        return 1
    kb = KnowledgeBase(config.kg_path, config.store_path, config.audit_path)
    report = kb.cleanup(dry_run=args.dry_run)
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kg_metabolism",
        description="知识代谢：DeepSeek 抽取 + knowledge_graph 生命周期内核",
    )
    sub = parser.add_subparsers(dest="command")

    p_demo = sub.add_parser("demo", help="离线样本演示（无需 Key）")
    p_demo.add_argument("--data", help="数据目录（默认 data/demo）")
    p_demo.add_argument("--output", help="报告目录")
    p_demo.add_argument("--keep", action="store_true", help="保留上次的库，不重置")
    p_demo.set_defaults(func=cmd_demo)

    p_run = sub.add_parser("run", help="真实运行（连本地/远程模型）")
    p_run.add_argument("--source", help="输入 .jsonl/.json/.txt（默认 samples/articles.jsonl）")
    p_run.add_argument("--offline", action="store_true", help="用离线样本代替模型调用")
    p_run.add_argument("--fixtures", help="离线样本文件路径")
    p_run.add_argument("--no-cleanup", action="store_true", help="不执行清理")
    p_run.add_argument("--dry-run", action="store_true", help="清理只预演")
    p_run.add_argument("--data", help="数据目录（默认 data）")
    p_run.add_argument("--output", help="报告目录")
    p_run.set_defaults(func=cmd_run)

    p_discover = sub.add_parser("discover", help="扫描本地模型服务（Ollama/vLLM/LM Studio…）")
    p_discover.add_argument("--timeout", type=float, default=1.5,
                            help="单个端点的探测超时（秒）")
    p_discover.set_defaults(func=cmd_discover)

    p_status = sub.add_parser("status", help="查看库状态")
    p_status.add_argument("--data")
    p_status.set_defaults(func=cmd_status)

    p_clean = sub.add_parser("cleanup", help="执行清理")
    p_clean.add_argument("--dry-run", action="store_true")
    p_clean.add_argument("--data")
    p_clean.set_defaults(func=cmd_cleanup)

    p_check = sub.add_parser("check", help="检查环境与配置")
    p_check.add_argument("--data")
    p_check.set_defaults(func=cmd_check)

    return parser


def main(argv=None) -> int:
    _utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
