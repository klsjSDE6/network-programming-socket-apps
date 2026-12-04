# -*- coding: utf-8 -*-
"""窗口截图工具：用 Win32 PrintWindow 抓取指定 Tk 窗口（即使被其他窗口遮挡也能截到）。

用法（供自动化截图脚本调用）：

    from shot import capture_window
    capture_window(root, "screenshots/01.png")

也可以单独测试：

    python tools/shot.py
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageGrab

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

GA_ROOT = 2
PW_RENDERFULLCONTENT = 0x00000002


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


def _hwnd_of(widget) -> int:
    """Tk 顶层窗口的 Win32 句柄。"""
    return int(user32.GetAncestor(widget.winfo_id(), GA_ROOT))


def _capture_printwindow(hwnd: int) -> Image.Image | None:
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    w, h = rect.right - rect.left, rect.bottom - rect.top
    if w <= 0 or h <= 0:
        return None

    hdc = user32.GetWindowDC(hwnd)
    mem_dc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mem_dc, bmp)
    try:
        if not user32.PrintWindow(hwnd, mem_dc, PW_RENDERFULLCONTENT):
            return None

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h          # 负数表示自上而下
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0       # BI_RGB

        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(mem_dc, bmp, 0, h, buf, ctypes.byref(bmi), 0)
        img = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1).copy()

        # GetWindowRect 含不可见的阴影边框，用 DWM 的扩展边框裁掉黑边
        ext = wintypes.RECT()
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(
                hwnd, 9, ctypes.byref(ext), ctypes.sizeof(ext)) == 0:
            box = (ext.left - rect.left, ext.top - rect.top,
                   ext.right - rect.left, ext.bottom - rect.top)
            if box[2] > box[0] and box[3] > box[1]:
                img = img.crop(box)
        return img
    finally:
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(hwnd, hdc)


def _capture_screen(widget) -> Image.Image:
    """兜底方案：按窗口在屏幕上的位置直接抓屏。"""
    widget.update_idletasks()
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    w, h = widget.winfo_width(), widget.winfo_height()
    return ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)


def capture_window(widget, path: str | Path) -> Path:
    """把 Tk 窗口保存成 PNG，返回文件路径。"""
    widget.update_idletasks()
    widget.update()
    img = _capture_printwindow(_hwnd_of(widget))
    if img is None or not img.getextrema()[0][1] > 0:
        img = _capture_screen(widget)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path


if __name__ == "__main__":
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("截图工具测试")
    root.geometry("460x240+200+150")
    ttk.Label(root, text="PrintWindow 截图测试", font=("Microsoft YaHei UI", 16)).pack(pady=30)
    ttk.Button(root, text="按钮").pack()
    root.update()
    out = capture_window(root, Path(__file__).with_name("_shot_test.png"))
    print("saved", out)
    root.destroy()