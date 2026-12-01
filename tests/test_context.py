# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

import tempfile
import unittest
from pathlib import Path

from _support import kernel_available

from kgm.context import ContextManager, score_text
from kgm.kernel import KnowledgeBase

KG_PATH = Path(r"D:\knowledge_graph_clean")


class TestScoring(unittest.TestCase):
    def test_high_value(self):
        score, kind = score_text("我叫曹译霖，正在写知识代谢论文")
        self.assertEqual(kind, "high")
        self.assertGreaterEqual(score, 0.9)

    def test_low_value(self):
        for text in ("你好", "今天天气不错", "中午吃了面条", "哈哈"):
            score, kind = score_text(text)
            self.assertEqual(kind, "low", text)
            self.assertLess(score, 0.3)

    def test_correction(self):
        self.assertEqual(score_text("刚才说错了，是在写专利")[1], "correction")

    def test_normal(self):
        self.assertEqual(score_text("这个接口的参数是 timeout")[1], "normal")


@unittest.skipUnless(kernel_available(KG_PATH), "未找到 knowledge_graph 内核")
class TestContextManager(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.kb = KnowledgeBase(KG_PATH, root / "kb.json", root / "audit.jsonl")
        self.ctx = ContextManager(budget_tokens=15, keep_recent=2, kb=self.kb)

    def tearDown(self):
        self.tmp.cleanup()

    def test_high_value_written_to_kb(self):
        turn = self.ctx.add("user", "我叫曹译霖，正在写知识代谢论文")
        self.assertIsNotNone(turn.kb_id)
        self.assertIsNotNone(self.kb.engine.get(turn.kb_id))

    def test_correction_supersedes_previous_and_kb(self):
        old = self.ctx.add("user", "我正在写知识代谢论文")
        self.ctx.add("user", "刚才说错了，我是在写知识代谢的专利")

        self.assertIsNotNone(old.superseded_by)
        self.assertNotIn(old.text, [m["content"] for m in self.ctx.messages()])
        item = self.kb.engine.get(old.kb_id)
        self.assertEqual(item.status.value, "deprecated")

    def test_compaction_replaces_low_value_block(self):
        self.ctx.add("user", "你好")
        self.ctx.add("user", "今天天气不错")
        self.ctx.add("user", "中午吃了面条")
        self.ctx.add("user", "晚上打算看会儿电影")
        self.ctx.add("user", "我叫曹译霖，正在写论文")
        before = self.ctx.tokens()
        self.assertTrue(self.ctx.needs_compaction())

        summary = self.ctx.compact()
        self.assertIsNotNone(summary)
        self.assertLess(self.ctx.tokens(), before)
        self.assertTrue(any(m["content"].startswith("日常闲聊") for m in self.ctx.messages()))

    def test_keep_recent_not_compacted(self):
        self.ctx.add("user", "你好")
        self.ctx.add("user", "今天天气不错")
        self.ctx.add("user", "中午吃了面条")
        self.ctx.add("user", "哈哈哈")
        summary = self.ctx.compact()
        self.assertIsNotNone(summary)
        # 最近两轮必须保留原文
        texts = [m["content"] for m in self.ctx.messages()]
        self.assertIn("中午吃了面条", texts)
        self.assertIn("哈哈哈", texts)

    def test_recall_finds_fact_after_eviction(self):
        self.ctx.add("user", "我的项目叫 KGM，做知识代谢")
        fresh = ContextManager(budget_tokens=40, kb=self.kb)
        hits = fresh.recall("知识代谢")
        self.assertTrue(hits)
        self.assertIn("知识代谢", hits[0].title + hits[0].content)

    def test_eviction_then_recall(self):
        ctx = ContextManager(budget_tokens=3, kb=self.kb)
        ctx.add("user", "我叫曹译霖，正在写知识代谢论文")
        removed = ctx.evict_to_budget()
        self.assertTrue(removed)
        self.assertLessEqual(ctx.tokens(), 3)
        fresh = ContextManager(budget_tokens=3, kb=self.kb)
        self.assertTrue(fresh.recall("知识代谢"))

    def test_eviction_drops_low_value_first(self):
        ctx = ContextManager(budget_tokens=5, kb=self.kb)
        ctx.add("user", "你好呀")
        ctx.add("user", "今天天气不错")
        ctx.add("user", "我叫曹译霖正在写知识代谢论文")
        removed = ctx.evict_to_budget()
        self.assertEqual(removed[0].text, "你好呀")
        self.assertLessEqual(ctx.tokens(), 5)

    def test_recall_skips_deprecated(self):
        old = self.ctx.add("user", "我的项目叫 KGM，做知识代谢")
        self.ctx.add("user", "刚才说错了，项目不叫 KGM")
        fresh = ContextManager(budget_tokens=40, kb=self.kb)
        ids = [item.id for item in fresh.recall("KGM")]
        self.assertNotIn(old.kb_id, ids)


if __name__ == "__main__":
    unittest.main()
