# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

"""上下文记忆层：价值打分 → 低价值压缩 → 淘汰后从 knowledge_graph 动态召回。

设计要点：
- 打分用确定性规则，不依赖模型（模型只负责压缩摘要这一件事）；
- “刚才说错了”会把上一条高价值信息标为 superseded，并从上下文剔除；
- 高价值信息同时写入内核（science / 永久），被纠正时在核心里置为 deprecated；
- 上下文快满时，只压缩“低价值且较老”的连续片段，不动最近几轮。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

HIGH_VALUE_KEYWORDS = [
    "我叫", "我的名字", "我是", "我偏好", "我喜欢", "我正在", "我的目标",
    "我在做", "记住", "项目叫", "论文", "研究方向", "我的项目",
]
LOW_VALUE_KEYWORDS = [
    "你好", "您好", "谢谢", "哈哈", "在吗", "天气", "吃了", "早安", "晚安",
    "再见", "随便聊聊", "无聊",
]
CORRECTION_KEYWORDS = ["说错了", "刚才说错", "更正", "纠正", "改一下", "收回刚才"]


@dataclass
class Turn:
    id: str
    role: str
    text: str
    score: float
    kind: str                      # high / low / normal / correction / summary
    created_at: str = ""
    superseded_by: Optional[str] = None
    kb_id: Optional[str] = None

    @property
    def tokens(self) -> int:
        return max(1, len(self.text) // 2)


def score_text(text: str) -> tuple[float, str]:
    """返回 (价值分, 类型)。规则命中即可，不调模型。"""
    if any(keyword in text for keyword in CORRECTION_KEYWORDS):
        return 0.8, "correction"
    if any(keyword in text for keyword in HIGH_VALUE_KEYWORDS):
        return 0.9, "high"
    if any(keyword in text for keyword in LOW_VALUE_KEYWORDS):
        return 0.1, "low"
    if re.search(r"(报错|Error|Exception|Traceback)", text):
        return 0.2, "low"           # 过期的报错，默认低价值
    return 0.5, "normal"


class ContextManager:
    """一个自包含的对话上下文；KB 与 LLM 都是可选的。"""

    def __init__(self, budget_tokens: int = 600, keep_recent: int = 3,
                 kb: Any = None, llm: Any = None) -> None:
        self.budget_tokens = budget_tokens
        self.keep_recent = keep_recent
        self.kb = kb
        self.llm = llm
        self.turns: List[Turn] = []
        self._counter = 0

    # ------------------------------------------------------------------ 写入
    def add(self, role: str, text: str) -> Turn:
        self._counter += 1
        score, kind = score_text(text)
        turn = Turn(
            id=f"t{self._counter}",
            role=role,
            text=text.strip(),
            score=score,
            kind=kind,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        self.turns.append(turn)

        if kind == "correction":
            self._supersede_previous(turn)
            self._remember(turn)          # 纠正后的新事实也要能召回
        elif kind == "high" or score >= 0.85:
            self._remember(turn)
        return turn

    def _supersede_previous(self, correction: Turn) -> None:
        """把最近一条未被取代的高价值轮次标为 superseded，并同步内核。"""
        for turn in reversed(self.turns[:-1]):
            if turn.superseded_by is None and turn.score >= 0.8:
                turn.superseded_by = correction.id
                if turn.kb_id and self.kb is not None:
                    try:
                        self.kb.engine.update(
                            turn.kb_id, status="deprecated",
                            metadata={"superseded_by_turn": correction.id},
                        )
                    except Exception:
                        pass
                return

    def _remember(self, turn: Turn) -> None:
        if self.kb is None:
            return
        import hashlib

        digest = hashlib.sha1(turn.text.encode("utf-8")).hexdigest()[:10]
        item_id = f"context-{digest}"
        try:
            existing = self.kb.engine.get(item_id)
            if existing is None:
                self.kb.engine.add(
                    item_id, turn.text[:60], turn.text, "science",
                    tags=["context", turn.kind],
                    metadata={"turn_id": turn.id, "score": turn.score,
                              "source": "context"},
                    created_at=datetime.now(timezone.utc),
                )
            turn.kb_id = item_id
        except Exception:
            pass

    # ------------------------------------------------------------------ 读取
    def messages(self) -> List[Dict[str, str]]:
        result = []
        for turn in self.turns:
            if turn.superseded_by is not None:
                continue
            role = "system" if turn.kind == "summary" else turn.role
            result.append({"role": role, "content": turn.text})
        return result

    def tokens(self) -> int:
        return sum(turn.tokens for turn in self.turns if turn.superseded_by is None)

    def needs_compaction(self) -> bool:
        return self.tokens() > self.budget_tokens * 0.8

    # ------------------------------------------------------------------ 压缩
    def compact(self) -> Optional[Turn]:
        """把最长的连续低价值旧片段压成一句摘要。"""
        candidates = self.turns[:-self.keep_recent] if self.keep_recent else self.turns
        best_start, best_len = -1, 0
        start = None
        for index, turn in enumerate(candidates):
            if turn.kind in ("low", "normal") and turn.superseded_by is None:
                if start is None:
                    start = index
            else:
                if start is not None and index - start > best_len:
                    best_start, best_len = start, index - start
                start = None
        if start is not None and len(candidates) - start > best_len:
            best_start, best_len = start, len(candidates) - start
        if best_len < 2:
            return None

        block = candidates[best_start:best_start + best_len]
        summary_text = self._summarize([turn.text for turn in block], len(block))
        summary = Turn(
            id=f"t{self._counter + 1}",
            role="system",
            text=summary_text,
            score=0.2,
            kind="summary",
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        self._counter += 1
        # 用摘要替换这一块
        index = self.turns.index(block[0])
        self.turns[index:index + best_len] = [summary]
        return summary

    def _summarize(self, texts: List[str], count: int) -> str:
        prompt = "把下面这段对话压缩成一句中文陈述，只输出这句话：\n" + "\n".join(texts)
        if self.llm is not None:
            try:
                text = self.llm.chat("你是对话压缩器，只输出一句摘要。", prompt,
                                     max_tokens=80, temperature=0)
                text = (text or "").strip()
                if text and len(text) <= 100:
                    return text
            except Exception:
                pass
        return f"日常闲聊 {count} 条"

    def evict_to_budget(self) -> List[Turn]:
        """超预算时按「低价值优先、同等价值旧的先走」淘汰；高价值事实已在 KB 里，可召回。"""
        removed: List[Turn] = []
        while self.tokens() > self.budget_tokens:
            candidates = [(index, turn) for index, turn in enumerate(self.turns)
                          if turn.superseded_by is None and turn.kind != "summary"]
            if not candidates:
                break
            candidates.sort(key=lambda pair: (pair[1].score, pair[0]))
            index, _ = candidates[0]
            removed.append(self.turns.pop(index))
        return removed

    # ------------------------------------------------------------------ 召回
    def recall(self, query: str, limit: int = 3) -> List[Any]:
        """从内核里找回仍有效的相关条目（淘汰出窗口的事实）。"""
        if self.kb is None:
            return []
        items = self.kb.engine.search(query, match="any", ranked=True)
        now = datetime.now(timezone.utc)
        alive = []
        for item in items:
            if item.status.value != "active":
                continue
            if item.expire_at is not None and item.expire_at < now:
                continue
            alive.append(item)
        return alive[:limit]
