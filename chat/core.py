# -*- coding: utf-8 -*-
"""两人点对点聊天的核心逻辑（TCP，与界面无关）。

协议：连接建立后双方各自先发一条 hello，之后每行一条 JSON：
    {"type": "hello", "nick": "张三"}
    {"type": "msg", "nick": "张三", "text": "你好", "time": "12:00:00"}
    {"type": "bye"}                     # 主动道别，对方据此提示「对方已断开」

采用「谁先监听、谁后连接」的对等结构：监听端 accept 到连接后同样是一个 ChatPeer，
两边权利义务完全一样，都能收发消息。
"""

from __future__ import annotations

import socket
import threading

from common import (MAX_MSG, LineReader, PeerDisconnected, now_str,
                    send_json)


class ChatListener:
    """监听模式：绑定端口、等待一个连接。"""

    def __init__(self, port: int, on_accept, emit):
        self.port = int(port)
        self.on_accept = on_accept      # 回调：拿到 (conn, addr) 后由界面创建 ChatPeer
        self.emit = emit
        self._srv: socket.socket | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            # Windows 下用独占绑定，端口被占用时能立刻发现
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            srv.bind(("0.0.0.0", self.port))
        except OSError:
            srv.close()
            raise
        srv.listen(1)
        srv.settimeout(0.5)
        self._srv = srv
        self.port = srv.getsockname()[1]
        self._stop.clear()
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()
        self.emit({"type": "listening", "port": self.port})

    def _accept_loop(self) -> None:
        while not self._stop.is_set():
            try:
                conn, addr = self._srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            self.emit({"type": "accepted", "addr": f"{addr[0]}:{addr[1]}"})
            self.on_accept(conn, f"{addr[0]}:{addr[1]}")
            return                     # 两方聊天，接一个就够了

    def stop(self) -> None:
        self._stop.set()
        if self._srv is not None:
            try:
                self._srv.close()
            except OSError:
                pass
            self._srv = None

    @property
    def running(self) -> bool:
        return self._srv is not None and not self._stop.is_set()


class ChatPeer:
    """一条已建立的聊天连接：负责收发消息。"""

    def __init__(self, sock: socket.socket, nick: str, emit,
                 addr: str = "", on_close=None):
        self.sock = sock
        self.nick = nick or "我"
        self.emit = emit
        self.addr = addr
        self.on_close = on_close
        self.peer_nick = ""
        self.alive = True
        self._reader = LineReader(sock)

    # ---------------- 启动 ----------------
    def start(self) -> None:
        send_json(self.sock, {"type": "hello", "nick": self.nick})
        threading.Thread(target=self._recv_loop, daemon=True).start()

    # ---------------- 收 ----------------
    def _recv_loop(self) -> None:
        try:
            while self.alive:
                msg = self._reader.read_json()
                kind = msg.get("type")
                if kind == "hello":
                    self.peer_nick = str(msg.get("nick") or "对方")
                    self.emit({"type": "joined", "nick": self.peer_nick})
                elif kind == "msg":
                    nick = str(msg.get("nick") or self.peer_nick or "对方")
                    text = str(msg.get("text") or "")
                    ts = str(msg.get("time") or now_str())
                    self.emit({"type": "message", "nick": nick,
                               "text": text, "time": ts})
                elif kind == "bye":
                    self.emit({"type": "closed", "reason": "对方已断开连接"})
                    break
        except PeerDisconnected:
            self.emit({"type": "closed", "reason": "对方已断开连接"})
        except (ValueError, OSError) as exc:
            self.emit({"type": "closed", "reason": f"连接异常：{exc}"})
        finally:
            self.alive = False
            try:
                self.sock.close()
            except OSError:
                pass
            if self.on_close:
                self.on_close()

    # ---------------- 发 ----------------
    def send_text(self, text: str) -> str:
        text = (text or "").strip()
        if not text:
            raise ValueError("不能发送空消息")
        if len(text) > MAX_MSG:
            raise ValueError(f"消息不能超过 {MAX_MSG} 个字符")
        ts = now_str()
        send_json(self.sock, {"type": "msg", "nick": self.nick,
                              "text": text, "time": ts})
        return ts

    def close(self, notify: bool = True) -> None:
        if self.alive:
            self.alive = False
            if notify:
                try:
                    send_json(self.sock, {"type": "bye"})
                except OSError:
                    pass
            try:
                self.sock.close()
            except OSError:
                pass


def connect_peer(host: str, port: int, nick: str, emit,
                 timeout: float = 5.0) -> tuple[socket.socket, str]:
    """连接模式：建立 socket，返回 (socket, 对端地址)。"""
    sock = socket.create_connection((host, int(port)), timeout=timeout)
    sock.settimeout(None)
    return sock, f"{host}:{port}"