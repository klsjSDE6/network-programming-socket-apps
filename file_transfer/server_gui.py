# -*- coding: utf-8 -*-
"""单文件传输系统 —— 服务端界面。

运行：
    python file_transfer/server_gui.py
    python file_transfer/server_gui.py --port 9000 --dir received
"""

from __future__ import annotations

import argparse
import os
import queue
import socket
import sys
from pathlib import Path

import tkinter as tk
from tkinter import messagebox, ttk

HERE = Path(__file__).resolve().parent
ROOT_DIR = HERE.parent
sys.path.insert(0, str(ROOT_DIR))

from common import human_size, local_ip                      # noqa: E402
from file_transfer.core import FileServerCore                # noqa: E402
from ui import (BG, ERR, FONT, OK, TEXT, WARN, enable_dpi_awareness,  # noqa: E402
                log_append, make_log, setup_style)


class ServerApp:
    def __init__(self, root: tk.Tk, port: int = 9000, save_dir: str | None = None):
        self.root = root
        self.root.title("文件传输系统 · 服务端")
        self.root.geometry("860x640")
        self.root.minsize(780, 560)

        self.queue: queue.Queue = queue.Queue()
        self.core: FileServerCore | None = None
        self.save_dir = Path(save_dir) if save_dir else (HERE / "received")

        self._build(port)
        self.root.update_idletasks()
        self.root.geometry(f"{self.root.winfo_reqwidth()}x{self.root.winfo_reqheight()}")
        self.root.minsize(self.root.winfo_reqwidth(), 520)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(80, self._drain)

    # ------------------------------------------------------------------
    # 界面
    # ------------------------------------------------------------------
    def _build(self, port: int) -> None:
        outer = ttk.Frame(self.root, padding=(18, 14, 18, 14))
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="文件传输系统 · 服务端", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text=f"TCP 流式套接字 · 本机 IP {local_ip()} · 接收的文件保存到 received/ 目录",
            style="Subtitle.TLabel",
        ).pack(anchor="w", pady=(2, 12))

        # ---- 监听设置 ----
        box = ttk.LabelFrame(outer, text=" 监听设置 ", padding=12)
        box.pack(fill="x")

        ttk.Label(box, text="监听端口").grid(row=0, column=0, sticky="w")
        self.port_var = tk.StringVar(value=str(port))
        self.entry_port = ttk.Entry(box, textvariable=self.port_var, width=10)
        self.entry_port.grid(row=0, column=1, padx=(8, 16), sticky="w")

        self.btn_start = ttk.Button(box, text="开始监听", style="Accent.TButton",
                                    command=self.start_listen)
        self.btn_start.grid(row=0, column=2, padx=(0, 8))
        self.btn_stop = ttk.Button(box, text="停止监听", command=self.stop_listen,
                                   state="disabled")
        self.btn_stop.grid(row=0, column=3)

        self.status_var = tk.StringVar(value="● 未监听")
        self.status = tk.Label(box, textvariable=self.status_var, bg=BG, fg="#6b7280",
                               font=(FONT, 10, "bold"))
        self.status.grid(row=1, column=0, columnspan=5, sticky="w", pady=(10, 0))

        # ---- 保存位置 ----
        box2 = ttk.LabelFrame(outer, text=" 保存位置 ", padding=12)
        box2.pack(fill="x", pady=(12, 0))
        self.dir_var = tk.StringVar(value=str(self.save_dir))
        ttk.Label(box2, text="接收目录").pack(side="left")
        ttk.Label(box2, textvariable=self.dir_var, style="Muted.TLabel").pack(
            side="left", padx=(8, 12), fill="x", expand=True)
        ttk.Button(box2, text="打开目录", command=self.open_dir).pack(side="right")

        # ---- 接收进度 ----
        box3 = ttk.LabelFrame(outer, text=" 接收进度 ", padding=12)
        box3.pack(fill="x", pady=(12, 0))
        self.progress_var = tk.StringVar(value="等待客户端发送文件…")
        ttk.Label(box3, textvariable=self.progress_var).pack(anchor="w")
        self.bar = ttk.Progressbar(box3, style="Accent.Horizontal.TProgressbar",
                                   maximum=100, value=0)
        self.bar.pack(fill="x", pady=(8, 0))

        # ---- 日志 ----
        box4 = ttk.LabelFrame(outer, text=" 运行日志 ", padding=8)
        box4.pack(fill="both", expand=True, pady=(12, 0))
        self.log = make_log(box4, height=10)
        self.log.pack(fill="both", expand=True)

        self.log_line("服务端已就绪，请输入端口后点击「开始监听」", "info")

    def log_line(self, text: str, level: str = "info") -> None:
        log_append(self.log, text, level)

    # ------------------------------------------------------------------
    # 事件
    # ------------------------------------------------------------------
    def start_listen(self) -> None:
        if self.core and self.core.running:
            return
        try:
            port = int(self.port_var.get().strip())
        except ValueError:
            messagebox.showerror("端口错误", "端口必须是 1-65535 之间的整数。")
            return
        if not 1 <= port <= 65535:
            messagebox.showerror("端口错误", "端口必须是 1-65535 之间的整数。")
            return

        self.save_dir.mkdir(parents=True, exist_ok=True)
        try:
            self.core = FileServerCore(self.save_dir, self._emit)
            self.core.start(port)
        except OSError as exc:
            self.log_line(f"端口 {port} 监听失败：{exc}", "err")
            messagebox.showerror(
                "启动失败",
                f"端口 {port} 已被占用，无法监听。\n\n详细信息：{exc}\n\n请换一个端口后重试。",
            )
            return

        self.entry_port.state(["disabled"])
        self.btn_start.state(["disabled"])
        self.btn_stop.state(["!disabled"])
        self.status.configure(fg=OK)
        self.status_var.set(f"● 监听中  0.0.0.0:{self.core.port}")
        self.log_line(f"开始监听端口 {self.core.port}，等待客户端连接…", "ok")
        self.dir_var.set(str(self.save_dir))

    def stop_listen(self) -> None:
        if self.core:
            self.core.stop()
        self.btn_stop.state(["disabled"])
        self.btn_start.state(["!disabled"])
        self.entry_port.state(["!disabled"])
        self.status.configure(fg="#6b7280")
        self.status_var.set("● 已停止")

    def open_dir(self) -> None:
        self.save_dir.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(self.save_dir)          # noqa: S606 - 打开资源管理器
        else:
            os.system(f'xdg-open "{self.save_dir}"')

    def _emit(self, event: dict) -> None:
        """核心层回调（在子线程里）→ 放进队列，由主线程更新界面。"""
        self.queue.put(event)

    def _drain(self) -> None:
        try:
            while True:
                ev = self.queue.get_nowait()
                self._handle_event(ev)
        except queue.Empty:
            pass
        self.root.after(80, self._drain)

    def _handle_event(self, ev: dict) -> None:
        kind = ev.get("type")
        if kind == "log":
            self.log_line(ev["text"], ev.get("level", "info"))
        elif kind == "recv_start":
            name, size, peer = ev["name"], ev["size"], ev["peer"]
            self.progress_var.set(f"正在接收 {name}（{human_size(size)}）来自 {peer}")
            self.bar["value"] = 0
            self.log_line(f"开始接收 {name}（{human_size(size)}）← {peer}")
        elif kind == "progress":
            got, total = ev["got"], ev["total"]
            pct = 100 if total == 0 else int(got * 100 / total)
            self.bar["value"] = pct
            self.progress_var.set(
                f"正在接收 {ev['name']}：{human_size(got)} / {human_size(total)}（{pct}%）")
        elif kind == "recv_done":
            self.bar["value"] = 100
            self.progress_var.set(
                f"接收完成：{ev['name']}（{human_size(ev['size'])}），文件大小校验通过")
        elif kind == "recv_fail":
            self.bar["value"] = 0
            self.progress_var.set("接收失败：" + ev.get("message", ""))

    def _on_close(self) -> None:
        if self.core:
            self.core.stop()
        self.root.destroy()


def main() -> None:
    parser = argparse.ArgumentParser(description="文件传输服务端")
    parser.add_argument("--port", type=int, default=9000)
    parser.add_argument("--dir", default=None, help="接收目录，默认 received/")
    args = parser.parse_args()

    enable_dpi_awareness()
    root = tk.Tk()
    setup_style(root)
    ServerApp(root, port=args.port, save_dir=args.dir)
    root.mainloop()


if __name__ == "__main__":
    main()