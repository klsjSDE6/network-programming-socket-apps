# -*- coding: utf-8 -*-
"""两个系统共用的底层工具。

设计要点：
    * 协议头统一用「一行 UTF-8 JSON + \\n」，收发都简单，也方便调试时直接看明文；
    * 文件内容紧跟在协议头之后按块（64 KB）传输，不用把整个文件读进内存；
    * LineReader 自带缓冲区，读完协议头后缓冲区里可能已经多收了文件内容的开头，
      所以真正的文件数据必须从 LineReader 里取，而不能直接 sock.recv。
"""

from __future__ import annotations

import json
import os
import re
import socket
from pathlib import Path

MAX_HEAD = 64 * 1024          # 协议头最大长度，防止对端乱发数据把内存撑爆
CHUNK = 64 * 1024             # 文件分块大小：64 KB
MAX_MSG = 1000                # 聊天单条消息最大字符数


class PeerDisconnected(ConnectionError):
    """对方主动断开 / 网络中断。"""


class LineReader:
    """带缓冲的「按行读取 + 按字节读取」工具。"""

    def __init__(self, sock: socket.socket, max_head: int = MAX_HEAD):
        self.sock = sock
        self.buf = b""
        self.max_head = max_head

    # ---------- 协议头 ----------
    def readline(self) -> str:
        while b"\n" not in self.buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise PeerDisconnected("对方已断开连接")
            self.buf += chunk
            if len(self.buf) > self.max_head:
                raise ValueError("协议头过长，对方可能不是本程序")
        line, self.buf = self.buf.split(b"\n", 1)
        return line.decode("utf-8", errors="replace")

    def read_json(self) -> dict:
        data = json.loads(self.readline())
        if not isinstance(data, dict):
            raise ValueError("协议数据格式错误")
        return data

    # ---------- 文件内容 ----------
    def read_into(self, fp, total: int, progress=None) -> int:
        """把 total 字节写入文件对象 fp，返回实际写入的字节数。"""
        got = 0
        if self.buf:                                   # 先消费缓冲区里多读到的内容
            part = self.buf[:total]
            fp.write(part)
            self.buf = self.buf[len(part):]
            got += len(part)
            if progress:
                progress(got, total)

        while got < total:
            data = self.sock.recv(min(CHUNK, total - got))
            if not data:
                raise PeerDisconnected("传输途中对方断开连接")
            fp.write(data)
            got += len(data)
            if progress:
                progress(got, total)
        return got


def send_json(sock: socket.socket, obj: dict) -> None:
    """发送一行 JSON。"""
    sock.sendall(json.dumps(obj, ensure_ascii=False).encode("utf-8") + b"\n")


def human_size(n: int) -> str:
    """字节数转成 1.2 MB 这样的可读形式。"""
    value = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{int(value)} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{n} B"


def safe_filename(name: str) -> str:
    """只取文件名部分，去掉路径和 Windows 非法字符，避免写到别的目录。"""
    name = str(name or "").replace("\\", "/")
    name = os.path.basename(name)
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return name or "unnamed"


def unique_path(directory: Path, name: str) -> Path:
    """同名文件自动改名：a.txt -> a(1).txt -> a(2).txt ..."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    candidate = directory / name
    if not candidate.exists():
        return candidate
    stem, suffix = candidate.stem, candidate.suffix
    for i in range(1, 10000):
        candidate = directory / f"{stem}({i}){suffix}"
        if not candidate.exists():
            return candidate
    raise FileExistsError("同名文件过多，请清理接收目录")


def local_ip() -> str:
    """取本机在局域网里的 IP，仅用于界面提示。"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def now_str() -> str:
    from datetime import datetime
    return datetime.now().strftime("%H:%M:%S")