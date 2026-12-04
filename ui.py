# -*- coding: utf-8 -*-
"""界面公共部分：DPI 适配、ttk 主题与配色。

两个系统都用 tkinter + ttk 实现，这里统一外观，避免界面风格不一致。
"""

from __future__ import annotations

import ctypes
import tkinter as tk
from tkinter import ttk

# 配色（浅色系 + 蓝色主色）
ACCENT = "#2563eb"
ACCENT_DARK = "#1d4ed8"
BG = "#f5f7fb"
CARD = "#ffffff"
TEXT = "#1f2937"
MUTED = "#6b7280"
OK = "#16a34a"
WARN = "#d97706"
ERR = "#dc2626"

FONT = "Microsoft YaHei UI"


def enable_dpi_awareness() -> None:
    """让界面在高分屏上不发虚（必须在创建 Tk 之前调用）。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)      # 每显示器 DPI 感知
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def setup_style(root: tk.Tk) -> ttk.Style:
    """统一主题、字体和控件样式。"""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    root.configure(bg=BG)
    root.option_add("*Font", (FONT, 10))
    root.option_add("*TCombobox*Listbox.font", (FONT, 10))

    style.configure(".", font=(FONT, 10), background=BG, foreground=TEXT)
    style.configure("TFrame", background=BG)
    style.configure("Card.TFrame", background=CARD)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Muted.TLabel", background=BG, foreground=MUTED)
    style.configure("Card.TLabel", background=CARD, foreground=TEXT)
    style.configure("Title.TLabel", background=BG, foreground=TEXT,
                    font=(FONT, 18, "bold"))
    style.configure("Subtitle.TLabel", background=BG, foreground=MUTED,
                    font=(FONT, 9))
    style.configure("Section.TLabel", background=BG, foreground="#334155",
                    font=(FONT, 10, "bold"))

    style.configure("TButton", font=(FONT, 10), padding=(12, 6))
    style.configure("Accent.TButton", font=(FONT, 10, "bold"),
                    padding=(14, 7), foreground="#ffffff", background=ACCENT,
                    borderwidth=0, focusthickness=0)
    style.map("Accent.TButton",
              background=[("disabled", "#9db8f0"), ("active", ACCENT_DARK)],
              foreground=[("disabled", "#f1f5f9")])
    style.configure("Ghost.TButton", padding=(12, 6))

    style.configure("TEntry", padding=5, fieldbackground="#ffffff")
    style.configure("TSpinbox", padding=4)

    style.configure("TLabelframe", background=BG, bordercolor="#dbe3ef",
                    relief="solid", borderwidth=1)
    style.configure("TLabelframe.Label", background=BG, foreground="#334155",
                    font=(FONT, 10, "bold"))

    style.configure("TCheckbutton", background=BG, foreground=TEXT)
    style.configure("TRadiobutton", background=BG, foreground=TEXT,
                    font=(FONT, 10))

    style.configure("Accent.Horizontal.TProgressbar",
                    troughcolor="#e5e9f2", background=ACCENT,
                    bordercolor="#e5e9f2", lightcolor=ACCENT, darkcolor=ACCENT)

    style.configure("Status.TLabel", background=CARD, foreground=MUTED,
                    padding=(8, 4))
    return style


def make_log(widget_parent, height=12, width=60):
    """只读日志区（带时间戳用的等宽感）。"""
    import tkinter.scrolledtext as scrolledtext
    box = scrolledtext.ScrolledText(
        widget_parent, height=height, width=width, wrap="word", state="disabled",
        font=(FONT, 9), bg="#0f172a", fg="#e2e8f0", insertbackground="#e2e8f0",
        relief="flat", padx=10, pady=8,
    )
    box.tag_configure("time", foreground="#94a3b8")
    box.tag_configure("info", foreground="#e2e8f0")
    box.tag_configure("ok", foreground="#4ade80")
    box.tag_configure("err", foreground="#f87171")
    box.tag_configure("warn", foreground="#fbbf24")
    return box


def log_append(box, text: str, tag: str = "info") -> None:
    """向只读日志框追加一行，自动滚动到底部。"""
    from datetime import datetime
    box.configure(state="normal")
    box.insert("end", datetime.now().strftime("%H:%M:%S "), "time")
    box.insert("end", text + "\n", tag)
    box.configure(state="disabled")
    box.see("end")