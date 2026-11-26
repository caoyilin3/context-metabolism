# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

import unittest

from _support import PROJECT_ROOT  # noqa: F401

from kgm.extractor import triples_to_extraction


class TestTriples(unittest.TestCase):
    def test_object_form(self):
        payload = {"triples": [{"subject": "A公司", "relation": "发布", "object": "X模型"}]}
        extraction = triples_to_extraction(payload, {"title": "A公司发布 X 模型"}, "a1")
        self.assertEqual(len(extraction.items), 1)
        self.assertEqual(extraction.items[0].claim, "A公司发布X模型")
        self.assertEqual(extraction.items[0].title, "A公司发布 X 模型")

    def test_list_form(self):
        payload = {"triples": [["睡眠不足", "导致", "记忆下降"]]}
        extraction = triples_to_extraction(payload, {"title": "研究"}, "a1")
        self.assertEqual(extraction.items[0].claim, "睡眠不足导致记忆下降")

    def test_incomplete_triples_skipped(self):
        payload = {"triples": [{"subject": "A"}, ["x", "y"], {"subject": "s", "relation": "r",
                                                           "object": "o"}]}
        extraction = triples_to_extraction(payload, {"title": "t"}, "a1")
        self.assertEqual(len(extraction.items), 1)

    def test_empty(self):
        self.assertEqual(triples_to_extraction({"triples": []}, {"title": "t"}, "a1").items, [])


if __name__ == "__main__":
    unittest.main()
