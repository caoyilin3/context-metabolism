# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

import tempfile
import unittest
from pathlib import Path

from _support import FIXTURES, kernel_available, make_config, KG_PATH

from kgm.lock import RunLock, RunLockedError
from kgm.pipeline import run



class TestRunLock(unittest.TestCase):
    def test_second_acquire_fails_until_released(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".run.lock"
            with RunLock(path):
                with self.assertRaises(RunLockedError):
                    with RunLock(path):
                        pass
            # 释放后可以再次获取
            with RunLock(path):
                pass

    def test_lock_file_removed_after_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".run.lock"
            with RunLock(path):
                self.assertTrue(path.exists())
            self.assertFalse(path.exists())


@unittest.skipUnless(kernel_available(KG_PATH), "未找到 knowledge_graph 内核")
class TestPipelineLock(unittest.TestCase):
    def test_run_skips_when_lock_held(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = make_config(root, KG_PATH)
            source = root / "a.jsonl"
            source.write_text(
                '{"id":"a","title":"某公司发布新模型","content":"发布","published_at":"2026-11-24"}\n',
                encoding="utf-8",
            )
            with RunLock(config.data_dir / ".run.lock"):
                with self.assertRaises(RunLockedError):
                    run(config, source, offline=True, fixtures=FIXTURES)
            # 锁释放后可正常运行
            result = run(config, source, offline=True, fixtures=FIXTURES)
            self.assertEqual(result.articles, 1)


if __name__ == "__main__":
    unittest.main()
