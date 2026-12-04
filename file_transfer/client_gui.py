# -*- coding: utf-8 -*-
"""单文件传输系统 —— 客户端界面。

运行：
    python file_transfer/client_gui.py
    python file_transfer/client_gui.py --host 127.0.0.1 --port 9000
"""

from __future__ import annotations

import argparse
import queue
import socket
import sys
import threading
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

HERE = Path(__file__).resolve().parent
ROOT_DIR = HERE.parent
sys.path.insert(0, str(ROOT_DIR))

from common import human_size                                  # noqa: E402
from file_transfer.core import FileClientCore                  # noqa: E402
from ui import (BG, ERR, FONT, OK, WARN, enable_dpi_awareness,  # noqa: E402
                log_append, make_log, setup_style)


class ClientApp:
    def __init__(self, root: tk.Tk, host: str = "127.0.0.1", port: int = 9000):
        self.root = root
        self.root.title("文件传输系统 · 客户端")
        self.root.geometry("860x640")
        self.root.minsize(780, 560)

        self.queue: queue.Queue = queue.Queue()
        self.core = FileClientCore(self._emit)
        self.file_path: Path | None = None
        self.sending = False

        self._build(host, port)
        self.root.update_idletasks()
        self.root.geometry(f"{self.root.winfo_reqwidth()}x{self.root.winfo_reqheight()}")
        self.root.minsize(self.root.winfo_reqwidth(), 520)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(80, self._drain)

    # ------------------------------------------------------------------
    # 界面
    # ------------------------------------------------------------------
    def _build(self, host: str, port: int) -> None:
        outer = ttk.Frame(self.root, padding=(18, 14, 18, 14))
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="文件传输系统 · 客户端", style="Title.TLabel").pack(anchor="w")
        ttk.Label(outer, text="选择本地文件，通过 TCP 发送给服务端并做大小校验",
                  style="Subtitle.TLabel").pack(anchor="w", pady=(2, 12))

        # ---- 连接设置 ----
        box = ttk.LabelFrame(outer, text=" 连接设置 ", padding=12)
        box.pack(fill="x")

        ttk.Label(box, text="服务器 IP").grid(row=0, column=0, sticky="w")
        self.host_var = tk.StringVar(value=host)
        self.entry_host = ttk.Entry(box, textvariable=self.host_var, width=16)
        self.entry_host.grid(row=0, column=1, padx=(8, 16))

        ttk.Label(box, text="端口").grid(row=0, column=2, sticky="w")
        self.port_var = tk.StringVar(value=str(port))
        self.entry_port = ttk.Entry(box, textvariable=self.port_var, width=8)
        self.entry_port.grid(row=0, column=3, padx=(8, 16))

        self.btn_connect = ttk.Button(box, text="连接", style="Accent.TButton",
                                      command=self.connect)
        self.btn_connect.grid(row=0, column=4, padx=(0, 8))
        self.btn_disconnect = ttk.Button(box, text="断开", command=self.disconnect,
                                         state="disabled")
        self.btn_disconnect.grid(row=0, column=5)

        self.status_var = tk.StringVar(value="● 未连接")
        self.status = tk.Label(box, textvariable=self.status_var, bg=BG, fg="#6b7280",
                               font=(FONT, 10, "bold"))
        self.status.grid(row=1, column=0, columnspan=6, sticky="w", pady=(10, 0))

        # ---- 文件 ----
        box2 = ttk.LabelFrame(outer, text=" 待发送文件 ", padding=12)
        box2.pack(fill="x", pady=(12, 0))
        ttk.Button(box2, text="选择文件", command=self.choose_file).grid(
            row=0, column=0, rowspan=2, padx=(0, 14), sticky="n")
        self.file_name_var = tk.StringVar(value="未选择文件")
        self.file_size_var = tk.StringVar(value="大小：—")
        ttk.Label(box2, textvariable=self.file_name_var,
                  font=(FONT, 11, "bold")).grid(row=0, column=1, sticky="w")
        ttk.Label(box2, textvariable=self.file_size_var, style="Muted.TLabel").grid(
            row=1, column=1, sticky="w", pady=(4, 0))
        box2.columnconfigure(1, weight=1)

        # ---- 发送 ----
        box3 = ttk.LabelFrame(outer, text=" 发送进度 ", padding=12)
        box3.pack(fill="x", pady=(12, 0))
        self.progress_var = tk.StringVar(value="选择一个文件后点击「发送」")
        ttk.Label(box3, textvariable=self.progress_var).pack(anchor="w")
        row = ttk.Frame(box3)
        row.pack(fill="x", pady=(8, 0))
        self.bar = ttk.Progressbar(row, style="Accent.Horizontal.TProgressbar",
                                   maximum=100, value=0)
        self.bar.pack(side="left", fill="x", expand=True)
        self.btn_send = ttk.Button(row, text="发送", style="Accent.TButton",
                                   command=self.send_file, state="disabled")
        self.btn_send.pack(side="left", padx=(12, 0))

        # ---- 日志 ----
        box4 = ttk.LabelFrame(outer, text=" 运行日志 ", padding=8)
        box4.pack(fill="both", expand=True, pady=(12, 0))
        self.log = make_log(box4, height=9)
        self.log.pack(fill="both", expand=True)

        self.log_line("客户端已就绪，请先连接服务端", "info")

    def log_line(self, text: str, level: str = "info") -> None:
        log_append(self.log, text, level)

    # ------------------------------------------------------------------
    # 连接
    # ------------------------------------------------------------------
    def connect(self) -> None:
        if self.core.connected:
            return
        host = self.host_var.get().strip()
        try:
            port = int(self.port_var.get().strip())
        except ValueError:
            messagebox.showerror("端口错误", "端口必须是 1-65535 之间的整数。")
            return
        if not host:
            messagebox.showerror("地址错误", "请填写服务器 IP 地址。")
            return

        self.btn_connect.state(["disabled"])
        self.log_line(f"正在连接 {host}:{port} …")

        def worker() -> None:
            try:
                self.core.connect(host, port)
                self.queue.put({"type": "connected"})
            except ConnectionRefusedError:
                self.queue.put({"type": "connect_failed",
                                "message": "连接被拒绝：目标端口没有程序在监听"})
            except socket.timeout:
                self.queue.put({"type": "connect_failed", "message": "连接超时"})
            except OSError as exc:
                self.queue.put({"type": "connect_failed", "message": str(exc)})

        threading.Thread(target=worker, daemon=True).start()

    def disconnect(self) -> None:
        self.core.close()
        self._set_disconnected("● 未连接")

    def _set_disconnected(self, text: str) -> None:
        self.btn_connect.state(["!disabled"])
        self.btn_disconnect.state(["disabled"])
        self.btn_send.state(["disabled"])
        self.status.configure(fg="#6b7280")
        self.status_var.set(text)

    # ------------------------------------------------------------------
    # 文件与发送
    # ------------------------------------------------------------------
    def choose_file(self) -> None:
        path = filedialog.askopenfilename(
            title="选择要发送的文件",
            initialdir=str(Path.home()),
        )
        if not path:
            return
        self.set_file(path)

    def set_file(self, path: str | Path) -> None:
        p = Path(path)
        self.file_path = p
        if not p.is_file():
            self.file_name_var.set("文件不存在：" + p.name)
            self.file_size_var.set("大小：—")
            self.btn_send.state(["disabled"])
            return
        size = p.stat().st_size
        self.file_name_var.set(p.name)
        self.file_size_var.set(f"大小：{human_size(size)}（{size:,} 字节）")
        self.bar["value"] = 0
        self.progress_var.set("文件已选择，可以发送")
        self.log_line(f"已选择文件 {p.name}（{human_size(size)}）", "info")
        if self.core.connected and not self.sending:
            self.btn_send.state(["!disabled"])

    def send_file(self) -> None:
        if not self.core.connected:
            messagebox.showwarning("未连接", "请先连接服务端。")
            return
        if self.file_path is None:
            messagebox.showwarning("未选择文件", "请先点击「选择文件」。")
            return
        if not self.file_path.is_file():
            messagebox.showerror("文件不存在", f"文件已不存在：{self.file_path}")
            return
        if self.sending:
            return

        self.sending = True
        self.btn_send.state(["disabled"])
        self.bar["value"] = 0
        path = self.file_path

        def worker() -> None:
            try:
                result = self.core.send_file(path)
                self.queue.put({"type": "send_done", "result": result})
            except Exception as exc:              # noqa: BLE001 - 交给界面提示
                self.queue.put({"type": "send_failed", "message": str(exc)})
            finally:
                self.queue.put({"type": "send_finished"})

        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------------
    # 事件循环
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
        if kind == "log":
            self.log_line(ev["text"], ev.get("level", "info"))
        elif kind == "connected":
            self.status.configure(fg=OK)
            self.status_var.set(f"● 已连接 {self.core.server}")
            self.btn_disconnect.state(["!disabled"])
            self.btn_connect.state(["disabled"])
            self.entry_host.state(["disabled"])
            self.entry_port.state(["disabled"])
            if self.file_path:
                self.btn_send.state(["!disabled"])
        elif kind == "connect_failed":
            self.btn_connect.state(["!disabled"])
            self.log_line("连接失败：" + ev["message"], "err")
            messagebox.showerror("连接失败", ev["message"] + "\n\n请检查服务端是否已开始监听、IP 和端口是否正确。")
        elif kind == "progress":
            got, total = ev["got"], ev["total"]
            pct = 100 if total == 0 else int(got * 100 / total)
            self.bar["value"] = pct
            self.progress_var.set(
                f"正在发送：{human_size(got)} / {human_size(total)}（{pct}%）")
        elif kind == "send_done":
            result = ev["result"]
            self.bar["value"] = 100
            if result.get("ok"):
                self.progress_var.set(
                    f"发送完成，校验成功（{human_size(result.get('sent', 0))}）")
                messagebox.showinfo(
                    "发送成功",
                    f"文件已发送并校验成功。\n\n服务端保存为：{result.get('saved')}\n"
                    f"大小：{human_size(result.get('sent', 0))}",
                )
            else:
                self.progress_var.set("发送完成，但校验失败")
                self.log_line("校验失败：" + str(result.get("message", "大小不一致")), "err")
                messagebox.showerror("校验失败", "服务端收到的大小与本地不一致。")
        elif kind == "send_failed":
            self.bar["value"] = 0
            self.progress_var.set("发送失败：" + ev["message"])
            self.log_line("发送失败：" + ev["message"], "err")
            messagebox.showerror("发送失败", ev["message"])
            if "断开" in ev["message"] or "连接" in ev["message"]:
                self.core.close()
                self._set_disconnected("● 连接已断开")
        elif kind == "send_finished":
            self.sending = False
            if self.core.connected and self.file_path:
                self.btn_send.state(["!disabled"])

    def _on_close(self) -> None:
        self.core.close()
        self.root.destroy()


def main() -> None:
    parser = argparse.ArgumentParser(description="文件传输客户端")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9000)
    args = parser.parse_args()

    enable_dpi_awareness()
    root = tk.Tk()
    setup_style(root)
    ClientApp(root, host=args.host, port=args.port)
    root.mainloop()


if __name__ == "__main__":
    main()