# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

"""插件包测试的公共支持：宿主可配置，默认指向 D:\kg_metabolism。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

HOST = Path(os.getenv("KGM_HOST", r"D:\kg_metabolism"))
if str(HOST) not in sys.path:
    sys.path.insert(0, str(HOST))

PACK = Path(__file__).resolve().parents[1]
KG_PATH = Path(os.getenv("KG_PATH", r"D:\knowledge_graph_clean"))
FIXTURES = PACK / "samples" / "fixtures" / "extraction_offline.json"
PROJECT_ROOT = HOST

from kgm.config import Config  # noqa: E402


def make_config(tmpdir: Path, kg_path: Path | None = None) -> Config:
    return Config(
        kg_path=Path(kg_path) if kg_path else KG_PATH,
        data_dir=Path(tmpdir) / "data",
        output_dir=Path(tmpdir) / "output",
        api_key="",
        model="local-deepseek-1.5b",
    )


def kernel_available(kg_path: Path) -> bool:
    return (Path(kg_path) / "knowledge_graph" / "__init__.py").exists()
