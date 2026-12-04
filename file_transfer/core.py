# -*- coding: utf-8 -*-
"""文件传输系统的核心逻辑（与界面无关，方便单独测试）。

协议（TCP 流式套接字）：
    客户端 -> 服务端    {"type": "file", "name": "报告.docx", "size": 123456}\n
    服务端 -> 客户端    {"type": "ready"}\n                       # 已准备好接收
    客户端 -> 服务端    文件的原始字节（正好 size 个字节，分块发送）
    服务端 -> 客户端    {"type": "result", "ok": true, "saved": "报告(1).docx", "size": 123456}\n

    出错时服务端回 {"type": "result", "ok": false, "message": "..."}。
"""

from __future__ import annotations

import socket
import threading
from pathlib import Path

from common import (CHUNK, LineReader, PeerDisconnected, human_size,
                    safe_filename, send_json, unique_path)


# ======================================================================
# 服务端
# ======================================================================
class FileServerCore:
    """监听端口、接收文件并保存到指定目录。"""

    def __init__(self, save_dir: str | Path, emit):
        self.save_dir = Path(save_dir)
        self.emit = emit                     # 回调：把事件丢给界面
        self.port = 0
        self._srv: socket.socket | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ---------------- 启停 ----------------
    def start(self, port: int) -> None:
        """绑定并开始监听。端口被占用时抛 OSError。"""
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            # Windows 下 SO_REUSEADDR 允许"抢占"已被监听的端口，必须用独占模式才能发现占用
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            srv.bind(("0.0.0.0", int(port)))
        except OSError:
            srv.close()
            raise
        srv.listen(5)
        srv.settimeout(0.5)
        self._srv = srv
        self.port = srv.getsockname()[1]
        self._stop.clear()
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()
        self.emit({"type": "log", "level": "ok",
                   "text": f"服务已启动，正在监听端口 {self.port}"})

    def stop(self) -> None:
        self._stop.set()
        if self._srv is not None:
            try:
                self._srv.close()
            except OSError:
                pass
            self._srv = None
        self.emit({"type": "log", "level": "info", "text": "服务已停止"})

    @property
    def running(self) -> bool:
        return self._srv is not None and not self._stop.is_set()

    # ---------------- 接受连接 ----------------
    def _accept_loop(self) -> None:
        while not self._stop.is_set():
            try:
                conn, addr = self._srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            self.emit({"type": "log", "level": "info",
                       "text": f"客户端 {addr[0]}:{addr[1]} 已连接"})
            threading.Thread(target=self._handle, args=(conn, addr),
                             daemon=True).start()

    # ---------------- 处理连接上的若干次传输 ----------------
    def _handle(self, conn: socket.socket, addr) -> None:
        peer = f"{addr[0]}:{addr[1]}"
        reader = LineReader(conn)
        try:
            while not self._stop.is_set():
                try:
                    head = reader.read_json()
                except PeerDisconnected:
                    self.emit({"type": "log", "level": "info",
                               "text": f"客户端 {peer} 已断开"})
                    break
                if not self._receive_one(conn, reader, head, peer):
                    break                      # 出错就结束这个连接
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def _receive_one(self, conn: socket.socket, reader: LineReader,
                     head: dict, peer: str) -> bool:
        """接收一个文件；返回 True 表示可以继续在同一连接上收下一个。"""
        tmp_path = None
        try:
            if head.get("type") != "file":
                raise ValueError("协议错误：不是文件传输请求")

            name = safe_filename(head.get("name", ""))
            size = int(head.get("size", -1))
            if size < 0:
                raise ValueError("文件大小无效")

            self.save_dir.mkdir(parents=True, exist_ok=True)
            dest = unique_path(self.save_dir, name)
            tmp_path = dest.with_name(dest.name + ".part")

            self.emit({"type": "recv_start", "name": name,
                       "size": size, "peer": peer})
            send_json(conn, {"type": "ready"})

            last_pct = [-1]

            def progress(got: int, total: int) -> None:
                pct = 100 if total == 0 else int(got * 100 / total)
                if pct != last_pct[0]:
                    last_pct[0] = pct
                    self.emit({"type": "progress", "got": got,
                               "total": total, "name": name})

            with open(tmp_path, "wb") as fp:
                got = reader.read_into(fp, size, progress)

            if got != size:
                raise IOError(f"接收不完整：应为 {size} 字节，实际 {got} 字节")

            tmp_path.replace(dest)                   # 校验通过后才改成正式文件名
            tmp_path = None

            send_json(conn, {"type": "result", "ok": True,
                             "saved": dest.name, "size": got})
            self.emit({"type": "log", "level": "ok",
                       "text": f"接收完成：{dest.name}（{human_size(got)}），"
                               f"来自 {peer}，校验成功"})
            self.emit({"type": "recv_done", "name": dest.name,
                       "size": got, "peer": peer})
            return True
        except Exception as exc:                      # noqa: BLE001 - 统一汇报给界面
            try:
                send_json(conn, {"type": "result", "ok": False,
                                 "message": str(exc)})
            except Exception:
                pass
            self.emit({"type": "log", "level": "err",
                       "text": f"接收失败（{peer}）：{exc}"})
            self.emit({"type": "recv_fail", "message": str(exc)})
            return False
        finally:
            if tmp_path is not None and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass


# ======================================================================
# 客户端
# ======================================================================
class FileClientCore:
    """连接服务端并发送单个文件。"""

    def __init__(self, emit):
        self.emit = emit
        self.sock: socket.socket | None = None
        self.server = ""
        self._reader: LineReader | None = None

    @property
    def connected(self) -> bool:
        return self.sock is not None

    def connect(self, host: str, port: int, timeout: float = 5.0) -> None:
        self.sock = socket.create_connection((host, int(port)), timeout=timeout)
        self.sock.settimeout(None)
        self._reader = LineReader(self.sock)      # 同一条连接上可以连续发多个文件
        self.server = f"{host}:{port}"
        self.emit({"type": "log", "level": "ok",
                   "text": f"已连接服务端 {self.server}"})

    def close(self) -> None:
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
            self._reader = None
            self.emit({"type": "log", "level": "info", "text": "已断开连接"})

    def send_file(self, path: str | Path) -> dict:
        """发送一个文件，返回服务端的校验结果。"""
        if self.sock is None:
            raise ConnectionError("尚未连接服务端")
        path = Path(path)
        if not path.is_file():
            raise FileNotFoundError(f"文件不存在：{path}")

        size = path.stat().st_size
        self.emit({"type": "log", "level": "info",
                   "text": f"开始发送 {path.name}（{human_size(size)}）"})

        send_json(self.sock, {"type": "file", "name": path.name, "size": size})
        reader = self._reader
        resp = reader.read_json()
        if resp.get("type") != "ready":
            raise IOError(resp.get("message") or "服务端拒绝接收")

        sent = 0
        last_pct = [-1]

        def progress(done: int) -> None:
            pct = 100 if size == 0 else int(done * 100 / size)
            if pct != last_pct[0]:
                last_pct[0] = pct
                self.emit({"type": "progress", "got": done, "total": size})

        with open(path, "rb") as fp:
            while True:
                chunk = fp.read(CHUNK)
                if not chunk:
                    break
                try:
                    self.sock.sendall(chunk)
                except (BrokenPipeError, ConnectionResetError) as exc:
                    raise ConnectionError("发送失败，对方已断开连接") from exc
                sent += len(chunk)
                progress(sent)

        result = reader.read_json()
        ok = bool(result.get("ok")) and int(result.get("size", -1)) == sent
        result["ok"] = ok
        result["sent"] = sent
        if ok:
            self.emit({"type": "log", "level": "ok",
                       "text": f"发送完成，校验成功：{result.get('saved')}"
                               f"（{human_size(sent)}）"})
        else:
            self.emit({"type": "log", "level": "err",
                       "text": f"校验失败：服务端报告 {result.get('message', '大小不一致')}"})
        return result