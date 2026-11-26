# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

import unittest

from _support import PROJECT_ROOT  # noqa: F401

from kgm.rules import build_rule_item, classify_by_rules


def article(title, content=""):
    return {"id": "a", "title": title, "content": content}


class TestRules(unittest.TestCase):
    def test_misinformation_keywords(self):
        self.assertEqual(classify_by_rules(article("网传A公司破产")), "misinformation")
        self.assertEqual(classify_by_rules(article("据说某地停水")), "misinformation")
        self.assertEqual(classify_by_rules(article("辟谣：这是谣言")), "correction")

    def test_correction_wins_over_misinformation(self):
        # 辟谣文里通常同时出现“网传”，必须优先判 correction
        self.assertEqual(
            classify_by_rules(article("辟谣：网传A公司破产", "公司声明：运营正常")),
            "correction",
        )

    def test_plain_news_not_matched(self):
        self.assertIsNone(classify_by_rules(article("某公司发布新模型")))

    def test_build_misinformation_item(self):
        item = build_rule_item(article("网传A公司破产", "资金链断裂"), "misinformation")
        self.assertEqual(item.kind, "misinformation")
        self.assertEqual(item.claim, "A公司破产")
        self.assertEqual(item.tags, ["谣言"])
        self.assertIsNone(item.corrects_hint)

    def test_build_correction_item(self):
        item = build_rule_item(
            article("辟谣：A公司运营正常", "公司声明：A公司运营正常，现金流充足。"),
            "correction",
        )
        self.assertEqual(item.kind, "correction")
        self.assertEqual(item.claim, "A公司运营正常")
        self.assertIn("A公司运营正常", item.corrects_hint)


if __name__ == "__main__":
    unittest.main()
