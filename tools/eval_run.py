# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

"""评测：跑单元测试 + 用当前模型跑固定数据集，记录耗时/命中率/格式崩溃。"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kgm.config import Config  # noqa: E402
from kgm.pipeline import run  # noqa: E402


def run_tests() -> dict:
    started = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    elapsed = time.perf_counter() - started
    tail = (proc.stderr or "").strip().splitlines()
    count = ""
    for line in tail:
        if line.startswith("Ran "):
            count = line
    return {"seconds": round(elapsed, 2), "returncode": proc.returncode,
            "summary": count or tail[-1] if tail else ""}


def run_pipeline(config: Config, dataset: Path, data_dir: Path) -> dict:
    import shutil
    if data_dir.exists():
        shutil.rmtree(data_dir)
    config.data_dir = data_dir
    config.output_dir = ROOT / "output" / "eval" / data_dir.name

    started = time.perf_counter()
    result = run(config, dataset, offline=False)
    elapsed = time.perf_counter() - started

    corrections = result.items_by_kind.get("correction", 0)
    linked = result.corrections_linked
    return {
        "model": result.model,
        "seconds": round(elapsed, 2),
        "articles": result.articles,
        "items_by_kind": result.items_by_kind,
        "added": result.added,
        "duplicates": result.duplicates,
        "format_crashes": len(result.add_errors),
        "format_crash_details": result.add_errors[:5],
        "corrections": corrections,
        "corrections_linked": linked,
        "corrections_unlinked": result.corrections_unlinked,
        "correction_hit_rate": round(linked / corrections, 3) if corrections else None,
        "cleanup_deleted": len(result.cleanup.get("deleted") or []),
        "active": result.snapshot.get("active"),
        "warnings": result.warnings[:5],
    }


def main() -> int:
    config = Config.load()
    dataset = ROOT / "samples" / "eval_set.jsonl"
    tests = run_tests()
    pipeline = run_pipeline(config, dataset, ROOT / "data" / "eval-local")

    report = {"tests": tests, "pipeline": pipeline,
              "endpoint": config.chat_url, "model": config.model}
    out = ROOT / "output" / "eval"
    out.mkdir(parents=True, exist_ok=True)
    (out / "eval_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
