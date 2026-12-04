# -*- coding: utf-8 -*-
"""文件传输核心逻辑的自动化测试（不启动图形界面）。

运行：
    python -m unittest tests.test_file_transfer -v
"""

from __future__ import annotations

import os
import shutil
import socket
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common import send_json                                   # noqa: E402
from file_transfer.core import FileClientCore, FileServerCore  # noqa: E402

WORK = ROOT / "tests" / "_work"


def wait_until(predicate, timeout: float = 5.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if predicate():
            return True
        time.sleep(0.02)
    return False


class FileTransferTest(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        self.recv_dir = WORK / "received"
        self.recv_dir.mkdir(parents=True)
        self.events: list[dict] = []
        self.server = FileServerCore(self.recv_dir, self.events.append)
        self.server.start(0)                     # 0 = 让系统分配空闲端口
        self.client = FileClientCore(self.events.append)

    def tearDown(self) -> None:
        self.client.close()
        self.server.stop()
        shutil.rmtree(WORK, ignore_errors=True)

    def test_send_and_verify(self) -> None:
        src = WORK / "大文件.bin"
        payload = os.urandom(2 * 1024 * 1024 + 123)     # 2 MB 多，跨多个 64KB 分块
        src.write_bytes(payload)

        self.client.connect("127.0.0.1", self.server.port)
        result = self.client.send_file(src)

        self.assertTrue(result["ok"], result)
        self.assertEqual(result["sent"], len(payload))
        saved = self.recv_dir / "大文件.bin"
        self.assertTrue(saved.exists())
        self.assertEqual(saved.read_bytes(), payload)

    def test_duplicate_name_renamed(self) -> None:
        src = WORK / "a.txt"
        src.write_text("hello", encoding="utf-8")
        self.client.connect("127.0.0.1", self.server.port)

        first = self.client.send_file(src)
        second = self.client.send_file(src)

        self.assertEqual(first["saved"], "a.txt")
        self.assertEqual(second["saved"], "a(1).txt")
        self.assertEqual((self.recv_dir / "a(1).txt").read_text(encoding="utf-8"), "hello")

    def test_path_traversal_name_is_sanitized(self) -> None:
        sock = socket.create_connection(("127.0.0.1", self.server.port), timeout=5)
        payload = b"x" * 10
        send_json(sock, {"type": "file", "name": "../../evil.txt", "size": len(payload)})
        sock.recv(1024)                          # 读到 ready 即可
        sock.sendall(payload)
        sock.recv(1024)
        sock.close()

        self.assertTrue(wait_until(lambda: (self.recv_dir / "evil.txt").exists()))
        self.assertFalse((WORK / "evil.txt").exists())

    def test_peer_disconnect_midway(self) -> None:
        sock = socket.create_connection(("127.0.0.1", self.server.port), timeout=5)
        send_json(sock, {"type": "file", "name": "half.bin", "size": 100000})
        sock.recv(1024)
        sock.sendall(b"z" * 1000)                # 只发 1000 字节就断开
        sock.close()

        ok = wait_until(lambda: any(e.get("type") == "recv_fail" for e in self.events))
        self.assertTrue(ok, "服务端应当记录接收失败")
        self.assertFalse((self.recv_dir / "half.bin").exists(), "不完整的文件不应留下")
        leftovers = list(self.recv_dir.glob("*.part"))
        self.assertEqual(leftovers, [], "临时文件应当被清理")

    def test_empty_file(self) -> None:
        src = WORK / "empty.txt"
        src.write_bytes(b"")
        self.client.connect("127.0.0.1", self.server.port)
        result = self.client.send_file(src)
        self.assertTrue(result["ok"], result)
        self.assertEqual((self.recv_dir / "empty.txt").stat().st_size, 0)

    def test_missing_file_raises(self) -> None:
        self.client.connect("127.0.0.1", self.server.port)
        with self.assertRaises(FileNotFoundError):
            self.client.send_file(WORK / "not-exists.txt")

    def test_port_in_use(self) -> None:
        second = FileServerCore(self.recv_dir, self.events.append)
        with self.assertRaises(OSError):
            second.start(self.server.port)


if __name__ == "__main__":
    unittest.main(verbosity=2)