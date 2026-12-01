# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

import tempfile
import unittest
from pathlib import Path

from _support import kernel_available

from kgm.kernel import KnowledgeBase, normalize_claim, stable_id, to_datetime
from kgm.schema import KnowledgeItem

KG_PATH = Path(r"D:\knowledge_graph_clean")


class TestKernelHelpers(unittest.TestCase):
    def test_stable_id_ignores_punctuation_and_case(self):
        self.assertEqual(
            stable_id("news", "OpenAI 发布 GPT-5.1！"),
            stable_id("news", "openai发布gpt51"),
        )

    def test_normalize_claim(self):
        self.assertEqual(normalize_claim("喝柠檬水，可以治癌。"), "喝柠檬水可以治癌")

    def test_to_datetime(self):
        self.assertEqual(to_datetime("2026-11-20").date().isoformat(), "2026-11-20")
        self.assertIsNotNone(to_datetime("2026-11-20T10:00:00Z").tzinfo)
        self.assertIsNone(to_datetime("不是日期"))


@unittest.skipUnless(kernel_available(KG_PATH), "未找到 knowledge_graph 内核")
class TestKnowledgeBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.kb = KnowledgeBase(KG_PATH, root / "kb.json", root / "audit.jsonl")
        self.article = {"id": "a1", "source": "test", "published_at": "2026-11-19"}

    def tearDown(self):
        self.tmp.cleanup()

    def test_same_claim_is_deduplicated(self):
        item = KnowledgeItem(kind="news", title="标题", claim="同一句话", tags=[])
        first = self.kb.add(item, self.article)
        second = self.kb.add(item, self.article)
        self.assertEqual(first.status, "added")
        self.assertEqual(second.status, "duplicate")

    def test_find_fake_by_near_text(self):
        fake = KnowledgeItem(kind="misinformation", title="柠檬水治癌",
                             claim="喝柠檬水可以治癌", tags=[])
        self.kb.add(fake, self.article)
        found = self.kb.find_fake_by_text("喝柠檬水可以治疗癌症")
        self.assertIsNotNone(found)

    def test_unrelated_text_not_matched(self):
        fake = KnowledgeItem(kind="misinformation", title="柠檬水治癌",
                             claim="喝柠檬水可以治癌", tags=[])
        self.kb.add(fake, self.article)
        self.assertIsNone(self.kb.find_fake_by_text("今天股市大涨"))

    def test_correction_creates_chain(self):
        fake = KnowledgeItem(kind="misinformation", title="假", claim="错误主张", tags=[])
        fake_id = self.kb.add(fake, self.article).item_id
        sup = KnowledgeItem(kind="correction", title="真", claim="正确主张", tags=[])
        self.kb.add(sup, self.article, corrects=fake_id)

        item = self.kb.engine.get(fake_id)
        self.assertEqual(item.status.value, "deprecated")
        self.assertIsNotNone(item.superseded_by)
        self.assertTrue(all(not v for v in self.kb.integrity().values()))


if __name__ == "__main__":
    unittest.main()
