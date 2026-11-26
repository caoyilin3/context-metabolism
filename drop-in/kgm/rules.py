# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

"""规则分类：命中关键词就直接定性，不再问模型。

- 先判 correction（辟谣类文本里常同时出现“网传”，必须优先）；
- 再判 misinformation；
- 都不命中才交给 1.5B 抽三元组。
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from .schema import KnowledgeItem

MISINFORMATION_KEYWORDS = ["网传", "据说", "谣言", "不实"]
CORRECTION_KEYWORDS = ["辟谣", "澄清", "更正", "声明"]

# 标题前缀（按长度从长到短，避免“网传：”只被“网传”吃掉冒号）
_PREFIXES = [
    "网传：", "网传:", "网传 ", "网传",
    "据说：", "据说:", "据说 ",
    "辟谣：", "辟谣:", "辟谣 ",
    "澄清：", "澄清:", "澄清 ",
    "更正：", "更正:", "更正 ",
    "声明：", "声明:", "声明 ",
]


def article_text(article: Dict[str, Any]) -> str:
    return f"{article.get('title', '')}\n{article.get('content', '')}"


def classify_by_rules(article: Dict[str, Any]) -> Optional[str]:
    text = article_text(article)
    if any(keyword in text for keyword in CORRECTION_KEYWORDS):
        return "correction"
    if any(keyword in text for keyword in MISINFORMATION_KEYWORDS):
        return "misinformation"
    return None


def strip_prefix(title: str) -> str:
    text = (title or "").strip()
    for prefix in _PREFIXES:
        if text.startswith(prefix):
            return text[len(prefix):].strip(" ：:，,。")
    return text


def build_rule_item(article: Dict[str, Any], kind: str) -> KnowledgeItem:
    title = str(article.get("title") or "").strip()
    body = str(article.get("content") or "").strip()
    claim = strip_prefix(title) or title

    if kind == "correction":
        # 纠错：claim 用标题去前缀（保留主体）；匹配提示把标题主体和正文拼起来，
        # 正文常引用谣言原文（“针对网传 A 公司破产……”），标题负责提供主体。
        tags = ["辟谣"]
        hint = f"{claim} {body}".strip() or claim
    else:
        tags = ["谣言"]
        hint = None

    return KnowledgeItem(
        kind=kind,
        title=title[:120] or claim[:120],
        claim=claim[:500],
        tags=tags,
        valid_until=None,
        corrects_hint=hint,
        confidence=0.9,
    )
