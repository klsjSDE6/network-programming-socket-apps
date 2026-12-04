# -*- coding: utf-8 -*-
"""点对点聊天（TCP，图形界面）。

运行：
    python chat/chat_gui.py
    python chat/chat_gui.py --nick 张三
"""

from __future__ import annotations

import argparse
import queue
import socket
import sys
import threading
from pathlib import Path

import tkinter as tk
import tkinter.scrolledtext as scrolledtext
from tkinter import messagebox, ttk

HERE = Path(__file__).resolve().parent
ROOT_DIR = HERE.parent
sys.path.insert(0, str(ROOT_DIR))

from chat.core import ChatListener, ChatPeer, connect_peer       # noqa: E402
from common import MAX_MSG, local_ip                            # noqa: E402
from ui import (ACCENT, BG, CARD, ERR, FONT, MUTED, OK, TEXT, WARN,  # noqa: E402
                enable_dpi_awareness, setup_style)


class ChatApp:
    def __init__(self, root: tk.Tk, nick: str = "张三", port: int = 9001):
        self.root = root
        self.root.title("点对点聊天 · TCP")
        self.root.geometry("900x720")
        self.root.minsize(820, 600)

        self.queue: queue.Queue = queue.Queue()
        self.listener: ChatListener | None = None
        self.peer: ChatPeer | None = None
        self.state = "idle"          # idle / listening / connected
        self.peer_nick = ""
        self.nick = nick

        self._build(nick, port)
        self.root.update_idletasks()
        self.root.geometry(f"{self.root.winfo_reqwidth()}x{self.root.winfo_reqheight()}")
        self.root.minsize(820, 620)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(80, self._drain)

    # ------------------------------------------------------------------
    # 界面
    # ------------------------------------------------------------------
    def _build(self, nick: str, port: int) -> None:
        # 状态栏先 pack，保证它永远贴底显示，不会被上面的内容挤出窗口
        bar = tk.Frame(self.root, bg="#e8edf6", height=28)
        bar.pack(fill="x", side="bottom")
        self.status_var = tk.StringVar(value="就绪：选择模式后开始监听或连接")
        self.status = tk.Label(bar, textvariable=self.status_var, bg="#e8edf6",
                               fg=MUTED, font=(FONT, 9), anchor="w", padx=14)
        self.status.pack(fill="x", pady=4)

        outer = ttk.Frame(self.root, padding=(18, 14, 18, 8))
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="点对点聊天 · TCP", style="Title.TLabel").pack(anchor="w")
        ttk.Label(outer, text="一方「开始监听」，另一方「连接」，连接建立后可互发消息",
                  style="Subtitle.TLabel").pack(anchor="w", pady=(2, 12))

        # ---- 连接设置 ----
        box = ttk.LabelFrame(outer, text=" 连接设置 ", padding=12)
        box.pack(fill="x")

        row0 = ttk.Frame(box)
        row0.pack(fill="x")
        ttk.Label(row0, text="模式").pack(side="left")
        self.mode = tk.StringVar(value="listen")
        self.rb_listen = ttk.Radiobutton(row0, text="监听模式", value="listen",
                                         variable=self.mode, command=self.on_mode_change)
        self.rb_listen.pack(side="left", padx=(8, 6))
        self.rb_connect = ttk.Radiobutton(row0, text="连接模式", value="connect",
                                          variable=self.mode, command=self.on_mode_change)
        self.rb_connect.pack(side="left", padx=(0, 26))

        ttk.Label(row0, text="昵称").pack(side="left")
        self.nick_var = tk.StringVar(value=nick)
        self.entry_nick = ttk.Entry(row0, textvariable=self.nick_var, width=14)
        self.entry_nick.pack(side="left", padx=(8, 0))

        row1 = ttk.Frame(box)
        row1.pack(fill="x", pady=(10, 0))
        ttk.Label(row1, text="对方 IP").pack(side="left")
        self.ip_var = tk.StringVar(value=local_ip())
        self.entry_ip = ttk.Entry(row1, textvariable=self.ip_var, width=16)
        self.entry_ip.pack(side="left", padx=(8, 18))

        ttk.Label(row1, text="端口").pack(side="left")
        self.port_var = tk.StringVar(value=str(port))
        self.entry_port = ttk.Entry(row1, textvariable=self.port_var, width=8)
        self.entry_port.pack(side="left", padx=(8, 0))

        self.btn_disconnect = ttk.Button(row1, text="断开", command=self.on_disconnect,
                                         state="disabled")
        self.btn_disconnect.pack(side="right")
        self.btn_main = ttk.Button(row1, text="开始监听", style="Accent.TButton",
                                   command=self.on_main)
        self.btn_main.pack(side="right", padx=(0, 8))

        # ---- 聊天记录 ----
        box2 = ttk.LabelFrame(outer, text=" 聊天记录 ", padding=8)
        box2.pack(fill="both", expand=True, pady=(12, 0))
        self.chat = scrolledtext.ScrolledText(
            box2, height=12, width=60, wrap="word", state="disabled",
            font=(FONT, 10), bg="#ffffff", fg=TEXT, relief="flat",
            padx=10, pady=8, spacing3=4,
        )
        self.chat.pack(fill="both", expand=True)
        self.chat.tag_configure("time", foreground="#94a3b8")
        self.chat.tag_configure("nick_other", foreground=ACCENT,
                                font=(FONT, 10, "bold"))
        self.chat.tag_configure("nick_self", foreground="#16a34a",
                                font=(FONT, 10, "bold"))
        self.chat.tag_configure("msg", foreground=TEXT)
        self.chat.tag_configure("system", foreground=WARN,
                                font=(FONT, 9, "italic"))

        # ---- 发送区 ----
        box3 = ttk.LabelFrame(outer, text=" 发送消息 ", padding=10)
        box3.pack(fill="x", pady=(12, 0))
        row = ttk.Frame(box3)
        row.pack(fill="x")
        self.input = tk.Text(row, height=3, width=50, wrap="word", font=(FONT, 10),
                             relief="solid", bd=1, highlightthickness=0,
                             padx=8, pady=6, state="disabled")
        self.input.pack(side="left", fill="both", expand=True)
        side = ttk.Frame(row)
        side.pack(side="left", padx=(10, 0), fill="y")
        self.btn_send = ttk.Button(side, text="发送", style="Accent.TButton",
                                   command=self.on_send, state="disabled", width=8)
        self.btn_send.pack(fill="x")
        self.counter = ttk.Label(side, text=f"0 / {MAX_MSG}", style="Muted.TLabel")
        self.counter.pack(pady=(8, 0))

        hint = ttk.Label(box3, text="Enter 发送，Shift+Enter 换行；单条消息最多 1000 字",
                         style="Muted.TLabel")
        hint.pack(anchor="w", pady=(6, 0))

        self.input.bind("<Return>", self.on_send)
        self.input.bind("<Shift-Return>", self._newline)
        self.input.bind("<KeyRelease>", self._update_counter)

        self.on_mode_change()
        self.append_system("输入昵称，选择「监听模式」或「连接模式」，然后点击右侧按钮。")

    # ------------------------------------------------------------------
    # 小工具
    # ------------------------------------------------------------------
    def append_system(self, text: str) -> None:
        self.chat.configure(state="normal")
        self.chat.insert("end", f"· {text}\n", "system")
        self.chat.configure(state="disabled")
        self.chat.see("end")

    def append_message(self, nick: str, text: str, ts: str, mine: bool) -> None:
        self.chat.configure(state="normal")
        self.chat.insert("end", f"[{ts}] ", "time")
        self.chat.insert("end", f"{nick}：", "nick_self" if mine else "nick_other")
        self.chat.insert("end", f"{text}\n", "msg")
        self.chat.configure(state="disabled")
        self.chat.see("end")

    def _set_status(self, text: str, color: str = MUTED) -> None:
        self.status_var.set(text)
        self.status.configure(fg=color)

    def _newline(self, _event=None):
        return None

    def _update_counter(self, _event=None) -> None:
        text = self.input.get("1.0", "end-1c")
        if len(text) > MAX_MSG:
            self.input.delete(f"1.0 + {MAX_MSG} chars", "end")
            text = text[:MAX_MSG]
            self._set_status(f"单条消息最多 {MAX_MSG} 个字符，超出部分已截断", WARN)
        self.counter.configure(text=f"{len(text)} / {MAX_MSG}")

    # ------------------------------------------------------------------
    # 模式切换
    # ------------------------------------------------------------------
    def on_mode_change(self) -> None:
        if self.state != "idle":
            return
        if self.mode.get() == "listen":
            self.ip_var.set(local_ip())
            self.entry_ip.state(["disabled"])
            self.btn_main.configure(text="开始监听")
        else:
            self.ip_var.set("127.0.0.1")
            self.entry_ip.state(["!disabled"])
            self.btn_main.configure(text="连接")

    # ------------------------------------------------------------------
    # 监听 / 连接
    # ------------------------------------------------------------------
    def on_main(self) -> None:
        try:
            port = int(self.port_var.get().strip())
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            messagebox.showerror("端口错误", "端口必须是 1-65535 之间的整数。")
            return

        if self.mode.get() == "listen":
            self.start_listen(port)
        else:
            self.start_connect(port)

    def start_listen(self, port: int) -> None:
        self.nick = self.nick_var.get().strip() or "我"
        self.listener = ChatListener(port, self._on_accept, self._emit)
        try:
            self.listener.start()
        except OSError as exc:
            self.listener = None
            self._set_status(f"端口 {port} 监听失败", ERR)
            messagebox.showerror("监听失败",
                                 f"端口 {port} 无法监听：{exc}\n可能已被占用。")
            return
        self._enter_listening(port)

    def _enter_listening(self, port: int) -> None:
        self.state = "listening"
        self.btn_main.state(["disabled"])
        self.btn_disconnect.state(["!disabled"])
        self._lock_controls(True)
        self._set_status(f"监听中：0.0.0.0:{port}，等待对方连接…", ACCENT)
        self.append_system(f"已开始监听端口 {port}，等待对方连接…")

    def start_connect(self, port: int) -> None:
        host = self.ip_var.get().strip()
        nick = self.nick_var.get().strip() or "我"
        self.nick = nick
        if not host:
            messagebox.showerror("地址错误", "请填写对方 IP 地址。")
            return
        self._set_status(f"正在连接 {host}:{port} …", ACCENT)
        self.btn_main.state(["disabled"])

        def worker() -> None:
            try:
                sock, addr = connect_peer(host, port, nick, self._emit)
                self.peer = ChatPeer(sock, nick, self._emit, addr,
                                     on_close=self._on_peer_close)
                self.peer.start()
                self.queue.put({"type": "connected", "addr": addr})
            except ConnectionRefusedError:
                self.queue.put({"type": "connect_failed",
                                "message": "连接被拒绝：对方没有在监听这个端口"})
            except socket.timeout:
                self.queue.put({"type": "connect_failed", "message": "连接超时"})
            except OSError as exc:
                self.queue.put({"type": "connect_failed", "message": str(exc)})

        threading.Thread(target=worker, daemon=True).start()

    def _on_accept(self, conn: socket.socket, addr: str) -> None:
        """监听端接到连接后，同样创建一个 ChatPeer。

        注意：这个方法运行在监听线程里，不能访问任何 Tk 变量，
        所以昵称在开始监听时就已经取好，存在 self.nick 里。
        """
        self.peer = ChatPeer(conn, self.nick, self._emit, addr,
                             on_close=self._on_peer_close)
        self.peer.start()
        self.queue.put({"type": "connected", "addr": addr})

    def _enter_connected(self, addr: str) -> None:
        self.state = "connected"
        self.btn_main.state(["disabled"])
        self.btn_disconnect.state(["!disabled"])
        self._lock_controls(True)
        self.input.configure(state="normal")
        self.btn_send.state(["!disabled"])
        self.input.focus_set()
        self._set_status(f"已连接：{addr}", OK)
        self.append_system(f"已连接 {addr}")

    def _lock_controls(self, locked: bool) -> None:
        # 连接期间锁定昵称和端口；模式单选框保持可用（on_mode_change 在非空闲时会直接忽略）
        for w in (self.entry_nick, self.entry_port):
            w.state(["disabled"] if locked else ["!disabled"])

    # ------------------------------------------------------------------
    # 发送
    # ------------------------------------------------------------------
    def on_send(self, _event=None):
        if self.state != "connected" or self.peer is None or not self.peer.alive:
            self._set_status("尚未连接，无法发送", ERR)
            return "break"
        text = self.input.get("1.0", "end-1c").strip()
        if not text:
            self._set_status("消息不能为空", WARN)
            return "break"
        if len(text) > MAX_MSG:
            self._set_status(f"消息不能超过 {MAX_MSG} 个字符", WARN)
            return "break"
        try:
            ts = self.peer.send_text(text)
        except ValueError as exc:
            self._set_status(str(exc), WARN)
            return "break"
        except OSError as exc:
            self._set_status(f"发送失败：{exc}", ERR)
            return "break"

        self.append_message(self.peer.nick, text, ts, mine=True)
        self.input.delete("1.0", "end")
        self._update_counter()
        self._set_status("已发送", OK)
        return "break"

    # ------------------------------------------------------------------
    # 事件
    # ------------------------------------------------------------------
    def _emit(self, event: dict) -> None:
        self.queue.put(event)

    def _drain(self) -> None:
        try:
            while True:
                self._handle_event(self.queue.get_nowait())
        except queue.Empty:
            pass
        self.root.after(80, self._drain)

    def _handle_event(self, ev: dict) -> None:
        kind = ev.get("type")
        if kind == "listening":
            pass
        elif kind == "accepted":
            self._set_status(f"对方 {ev['addr']} 正在连接…", ACCENT)
            self.append_system(f"对方 {ev['addr']} 已连接")
        elif kind == "connected":
            self._enter_connected(ev["addr"])
        elif kind == "joined":
            self.peer_nick = ev["nick"]
            self.append_system(f"{ev['nick']} 已加入聊天")
            if self.peer:
                self._set_status(f"已连接：{self.peer.addr} · 对端昵称 {ev['nick']}", OK)
        elif kind == "message":
            self.append_message(ev["nick"], ev["text"], ev["time"], mine=False)
            self._set_status(f"收到来自 {ev['nick']} 的消息", MUTED)
        elif kind == "closed":
            self._after_close(ev.get("reason", "对方已断开连接"))
        elif kind == "connect_failed":
            self.btn_main.state(["!disabled"])
            self._set_status("连接失败：" + ev["message"], ERR)
            messagebox.showerror("连接失败", ev["message"] + "\n请确认对方已开始监听。")

    def _after_close(self, reason: str) -> None:
        if self.state == "idle":
            return
        self.state = "idle"
        self.peer = None
        self.btn_main.state(["!disabled"])
        self.btn_disconnect.state(["disabled"])
        self._lock_controls(False)
        self.input.configure(state="disabled")
        self.btn_send.state(["disabled"])
        self._set_status(reason, ERR)
        self.append_system(reason)
        if self.mode.get() == "listen":
            self.ip_var.set(local_ip())
            self.entry_ip.state(["disabled"])
            self.btn_main.configure(text="开始监听")
        else:
            self.entry_ip.state(["!disabled"])
            self.btn_main.configure(text="连接")

    def _on_peer_close(self) -> None:
        """ChatPeer 收线程结束时回调（可能已由 closed 事件处理过）。"""
        pass

    # ------------------------------------------------------------------
    def on_disconnect(self) -> None:
        if self.listener:
            self.listener.stop()
            self.listener = None
        if self.peer:
            self.peer.close()
            self.peer = None
        self._after_close("已断开连接")
        if self.mode.get() == "listen":
            self.entry_ip.state(["disabled"])
            self.btn_main.configure(text="开始监听")

    def _on_close(self) -> None:
        if self.peer:
            self.peer.close()
        if self.listener:
            self.listener.stop()
        self.root.destroy()


def main() -> None:
    parser = argparse.ArgumentParser(description="点对点聊天")
    parser.add_argument("--nick", default="张三")
    parser.add_argument("--port", type=int, default=9001)
    args = parser.parse_args()

    enable_dpi_awareness()
    root = tk.Tk()
    setup_style(root)
    ChatApp(root, nick=args.nick, port=args.port)
    root.mainloop()


if __name__ == "__main__":
    main()