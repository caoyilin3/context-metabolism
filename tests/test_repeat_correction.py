# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

"""重复纠错：同一个谣言第二次被纠错时，不报错、不二次取代。"""

import json
import tempfile
import unittest
from pathlib import Path

from _support import FIXTURES, kernel_available, make_config, KG_PATH

from kgm.pipeline import run



@unittest.skipUnless(kernel_available(KG_PATH), "未找到 knowledge_graph 内核")
class TestRepeatCorrection(unittest.TestCase):
    def test_second_correction_kept_without_relink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = make_config(root, KG_PATH)
            first = root / "first.jsonl"
            first.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in [
                {"id": "c1", "title": "网传A公司破产", "content": "资金链断裂",
                 "published_at": "2026-11-24"},
                {"id": "c2", "title": "辟谣：A公司运营正常", "content": "公司声明：运营正常",
                 "published_at": "2026-11-24"},
            ]) + "\n", encoding="utf-8")
            run(config, first, offline=True, fixtures=FIXTURES)

            second = root / "second.jsonl"
            second.write_text(json.dumps(
                {"id": "c3", "title": "更正：A公司经营正常", "content": "再次说明：网传A公司破产不实，A公司经营正常",
                 "published_at": "2026-11-24"}, ensure_ascii=False) + "\n",
                encoding="utf-8")
            result = run(config, second, offline=True, fixtures=FIXTURES)

            self.assertEqual(result.add_errors, [])
            self.assertEqual(result.added, 1)
            self.assertTrue(any("已被" in warning for warning in result.warnings))
            self.assertEqual(result.snapshot["deprecated_misinformation"], 1)


if __name__ == "__main__":
    unittest.main()
