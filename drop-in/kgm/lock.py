# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 曹译霖

"""跨进程运行锁：防止定时任务重叠时两个进程同时写同一个库。

Windows 用 msvcrt 文件字节锁，POSIX 用 fcntl.flock；非阻塞，抢不到直接抛
RunLockedError，由调用方决定跳过本轮。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import IO, Optional


class RunLockedError(RuntimeError):
    """上一轮还没跑完。"""


class RunLock:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._handle: Optional[IO] = None

    def __enter__(self) -> "RunLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(self.path, "a+", encoding="utf-8")
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            handle.close()
            raise RunLockedError(
                f"另一个运行实例正在持有锁：{self.path}\n"
                "本轮跳过（等上一轮结束，或删除该锁文件）"
            ) from exc

        handle.seek(0)
        handle.truncate()
        handle.write(str(os.getpid()))
        handle.flush()
        self._handle = handle
        return self

    def __exit__(self, *exc_info) -> None:
        if self._handle is None:
            return
        try:
            if os.name == "nt":
                import msvcrt

                self._handle.seek(0)
                msvcrt.locking(self._handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._handle, fcntl.LOCK_UN)
        finally:
            self._handle.close()
            self._handle = None
            try:
                self.path.unlink()
            except OSError:
                pass
