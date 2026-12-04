# -*- coding: utf-8 -*-
"""聊天核心逻辑的自动化测试（不启动图形界面）。

运行：
    python -m unittest tests.test_chat -v
"""

from __future__ import annotations

import socket
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from chat.core import ChatListener, ChatPeer, connect_peer   # noqa: E402
from common import MAX_MSG, send_json                        # noqa: E402


def wait_until(predicate, timeout: float = 5.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if predicate():
            return True
        time.sleep(0.02)
    return False


class ChatTest(unittest.TestCase):
    def setUp(self) -> None:
        self.events_a: list[dict] = []
        self.events_b: list[dict] = []
        self.peer_a: ChatPeer | None = None
        self.peer_b: ChatPeer | None = None

        self.listener = ChatListener(0, self._on_accept, self.events_a.append)
        self.listener.start()

    def _on_accept(self, conn: socket.socket, addr: str) -> None:
        self.peer_a = ChatPeer(conn, "张三", self.events_a.append, addr)
        self.peer_a.start()

    def tearDown(self) -> None:
        if self.peer_a:
            self.peer_a.close(notify=False)
        if self.peer_b:
            self.peer_b.close(notify=False)
        self.listener.stop()

    def _connect_b(self, nick: str = "李四") -> None:
        sock, addr = connect_peer("127.0.0.1", self.listener.port, nick, self.events_b.append)
        self.peer_b = ChatPeer(sock, nick, self.events_b.append, addr)
        self.peer_b.start()
        self.assertTrue(wait_until(lambda: self.peer_a is not None))
        self.assertTrue(wait_until(lambda: bool(self.peer_a and self.peer_a.peer_nick)))

    def test_hello_exchange(self) -> None:
        self._connect_b()
        self.assertTrue(wait_until(
            lambda: any(e.get("type") == "joined" for e in self.events_a)))
        self.assertTrue(wait_until(
            lambda: any(e.get("type") == "joined" for e in self.events_b)))
        joined_a = next(e for e in self.events_a if e["type"] == "joined")
        joined_b = next(e for e in self.events_b if e["type"] == "joined")
        self.assertEqual(joined_a["nick"], "李四")
        self.assertEqual(joined_b["nick"], "张三")

    def test_messages_both_ways(self) -> None:
        self._connect_b()
        self.assertTrue(wait_until(
            lambda: bool(self.peer_a and self.peer_a.peer_nick)))

        self.peer_b.send_text("你好，我是李四")
        self.assertTrue(wait_until(
            lambda: any(e.get("type") == "message" for e in self.events_a)))
        got = next(e for e in self.events_a if e["type"] == "message")
        self.assertEqual(got["text"], "你好，我是李四")
        self.assertEqual(got["nick"], "李四")

        self.peer_a.send_text("收到，我是张三")
        self.assertTrue(wait_until(
            lambda: any(e.get("type") == "message" for e in self.events_b)))
        got = next(e for e in self.events_b if e["type"] == "message")
        self.assertEqual(got["text"], "收到，我是张三")
        self.assertEqual(got["nick"], "张三")

    def test_empty_message_rejected(self) -> None:
        self._connect_b()
        self.assertTrue(wait_until(lambda: bool(self.peer_b)))
        for text in ("", "   ", "\n\t "):
            with self.assertRaises(ValueError):
                self.peer_b.send_text(text)

    def test_too_long_message_rejected(self) -> None:
        self._connect_b()
        with self.assertRaises(ValueError):
            self.peer_b.send_text("啊" * (MAX_MSG + 1))
        # 正好 1000 字应当允许
        ts = self.peer_b.send_text("啊" * MAX_MSG)
        self.assertIsInstance(ts, str)

    def test_peer_disconnect_notified(self) -> None:
        self._connect_b()
        self.assertTrue(wait_until(lambda: bool(self.peer_a and self.peer_a.peer_nick)))

        self.peer_b.close(notify=True)           # 正常道别
        self.assertTrue(wait_until(
            lambda: any(e.get("type") == "closed" for e in self.events_a)))
        reason = next(e for e in self.events_a if e["type"] == "closed")["reason"]
        self.assertIn("断开", reason)

    def test_abnormal_disconnect_notified(self) -> None:
        self._connect_b()
        self.assertTrue(wait_until(lambda: bool(self.peer_a and self.peer_a.peer_nick)))
        self.peer_b.sock.close()                 # 直接拔线，不发 bye
        self.assertTrue(wait_until(
            lambda: any(e.get("type") == "closed" for e in self.events_a)))

    def test_connect_refused(self) -> None:
        with self.assertRaises(OSError):
            connect_peer("127.0.0.1", 1, "测试", lambda e: None, timeout=1)


if __name__ == "__main__":
    unittest.main(verbosity=2)