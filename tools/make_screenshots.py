# -*- coding: utf-8 -*-
"""自动操作两个系统的图形界面并截图（生成文档用图）。

做法：在一个 Tk 解释器里开多个 Toplevel，直接调用界面上的方法（等价于点按钮），
用 tools/shot.py 的 PrintWindow 抓每个窗口；弹出的模态对话框由后台线程捕获后关闭。

运行：
    python tools/make_screenshots.py
"""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

import tkinter as tk
from PIL import Image, ImageGrab

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from chat.chat_gui import ChatApp                     # noqa: E402
from file_transfer.client_gui import ClientApp       # noqa: E402
from file_transfer.server_gui import ServerApp       # noqa: E402
from shot import capture_window                      # noqa: E402
from ui import enable_dpi_awareness, setup_style     # noqa: E402

OUT = ROOT / "screenshots"
DEMO = OUT / "_demo"
user32 = ctypes.windll.user32
WM_CLOSE = 0x0010


# ----------------------------------------------------------------------
# 工具
# ----------------------------------------------------------------------
def pump(root: tk.Tk, seconds: float = 0.3) -> None:
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def wait_for(root: tk.Tk, predicate, timeout: float = 10.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        root.update()
        if predicate():
            return True
        time.sleep(0.02)
    return False


class DialogCatcher(threading.Thread):
    """等待某个标题的模态对话框出现：可选截图，然后自动关闭。"""

    def __init__(self, title: str, path: Path | None = None, timeout: float = 15.0):
        super().__init__(daemon=True)
        self.title = title
        self.path = path
        self.timeout = timeout
        self.caught = False

    def run(self) -> None:
        end = time.time() + self.timeout
        hwnd = 0
        while time.time() < end:
            hwnd = user32.FindWindowW(None, self.title)
            if hwnd:
                break
            time.sleep(0.05)
        if not hwnd:
            return
        time.sleep(0.35)                         # 等对话框画完
        if self.path is not None:
            rect = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            box = (rect.left, rect.top, rect.right, rect.bottom)
            ext = wintypes.RECT()
            try:
                if ctypes.windll.dwmapi.DwmGetWindowAttribute(
                        hwnd, 9, ctypes.byref(ext), ctypes.sizeof(ext)) == 0:
                    box = (ext.left, ext.top, ext.right, ext.bottom)
            except Exception:
                pass
            img = ImageGrab.grab(bbox=box, all_screens=True)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            img.save(self.path)
        self.caught = True
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)


def make_demo_file() -> Path:
    DEMO.mkdir(parents=True, exist_ok=True)
    path = DEMO / "示例文档.txt"
    paragraph = (
        "石家庄铁道大学网络程序开发课程实验：基于 TCP 流式套接字的单文件传输系统。\n"
        "客户端先发送文件名和文件大小，服务端确认后分块接收文件内容，"
        "接收完成后比对大小并给出校验结果。\n"
    )
    with open(path, "w", encoding="utf-8") as fp:
        fp.write("《网络程序开发》单文件传输测试文档\n\n")
        for _ in range(6000):
            fp.write(paragraph)
    return path


# ----------------------------------------------------------------------
# 一、文件传输
# ----------------------------------------------------------------------
def shoot_file_transfer(root: tk.Tk) -> None:
    print("== 文件传输系统 ==")
    demo = make_demo_file()

    srv_win = tk.Toplevel(root)
    server = ServerApp(srv_win, port=9000)
    srv_win.geometry("+60+60")

    cli_win = tk.Toplevel(root)
    client = ClientApp(cli_win, host="127.0.0.1", port=9000)
    cli_win.geometry("+900+60")
    pump(root, 0.6)

    # 1) 服务端开始监听
    server.start_listen()
    pump(root, 0.8)
    capture_window(srv_win, OUT / "01_文件传输_服务端_监听中.png")
    print("  ✓ 01 服务端监听")

    # 2) 客户端连接 + 选择文件
    client.connect()
    wait_for(root, lambda: client.core.connected, 5)
    pump(root, 0.4)
    client.set_file(demo)
    pump(root, 0.5)
    capture_window(cli_win, OUT / "02_文件传输_客户端_已选择文件.png")
    print("  ✓ 02 客户端已选择文件")

    # 3) 发送（捕获“发送成功”对话框）
    catcher = DialogCatcher("发送成功", OUT / "05_文件传输_校验成功对话框.png")
    catcher.start()
    client.send_file()
    wait_for(root, lambda: (not client.sending) and catcher.caught, 30)
    pump(root, 0.6)
    capture_window(cli_win, OUT / "03_文件传输_客户端_发送完成.png")
    print("  ✓ 03 客户端发送完成 / 05 校验成功对话框")

    # 4) 再发一次同名文件，演示自动重命名
    catcher2 = DialogCatcher("发送成功", None)
    catcher2.start()
    client.send_file()
    wait_for(root, lambda: (not client.sending) and catcher2.caught, 30)
    pump(root, 0.6)
    capture_window(srv_win, OUT / "04_文件传输_服务端_接收完成.png")
    print("  ✓ 04 服务端接收完成（含同名重命名）")

    client._on_close()
    server._on_close()
    pump(root, 0.3)


# ----------------------------------------------------------------------
# 二、聊天
# ----------------------------------------------------------------------
def show_text(app: ChatApp, text: str) -> None:
    app.input.configure(state="normal")
    app.input.delete("1.0", "end")
    app.input.insert("1.0", text)
    app._update_counter()


def shoot_chat(root: tk.Tk) -> None:
    print("== 点对点聊天 ==")
    win_a = tk.Toplevel(root)
    chat_a = ChatApp(win_a, nick="张三", port=9001)
    win_a.geometry("+60+200")

    win_b = tk.Toplevel(root)
    chat_b = ChatApp(win_b, nick="李四", port=9001)
    win_b.geometry("+900+200")
    chat_b.mode.set("connect")
    chat_b.on_mode_change()
    chat_b.ip_var.set("127.0.0.1")
    pump(root, 0.6)

    # 监听 → 连接
    chat_a.on_main()
    wait_for(root, lambda: chat_a.state == "listening", 5)
    pump(root, 0.4)
    chat_b.on_main()
    ok = wait_for(root, lambda: chat_a.state == "connected" and chat_b.state == "connected", 10)
    assert ok, "聊天连接没有建立"
    wait_for(root, lambda: bool(chat_a.peer_nick) and bool(chat_b.peer_nick), 5)
    pump(root, 0.6)

    # 互发消息
    for app, text in (
        (chat_b, "张老师您好，我是李四，测试一下点对点聊天。"),
        (chat_a, "收到，李四你好，消息能正常收发。"),
        (chat_b, "界面、时间戳、昵称显示都正常，可以交付了。"),
        (chat_a, "好的，验收通过。"),
    ):
        show_text(app, text)
        app.on_send()
        pump(root, 0.5)

    capture_window(win_a, OUT / "06_聊天_监听方_张三.png")
    capture_window(win_b, OUT / "07_聊天_连接方_李四.png")

    a = Image.open(OUT / "06_聊天_监听方_张三.png")
    b = Image.open(OUT / "07_聊天_连接方_李四.png")
    gap, pad = 24, 24
    canvas = Image.new("RGB", (a.width + b.width + gap + pad * 2,
                               max(a.height, b.height) + pad * 2), "#f5f7fb")
    canvas.paste(a, (pad, pad))
    canvas.paste(b, (pad + a.width + gap, pad))
    canvas.save(OUT / "08_聊天_双方联调.png")
    print("  ✓ 06/07/08 聊天界面")

    # 空消息提示
    chat_a.input.configure(state="normal")
    chat_a.input.delete("1.0", "end")
    chat_a.on_send()
    pump(root, 0.4)
    capture_window(win_a, OUT / "09_聊天_空消息提示.png")
    print("  ✓ 09 空消息提示")

    # 对方断开
    chat_b.on_disconnect()
    wait_for(root, lambda: chat_a.state == "idle", 8)
    pump(root, 0.6)
    capture_window(win_a, OUT / "10_聊天_对方断开.png")
    print("  ✓ 10 对方断开提示")

    chat_a.on_disconnect()
    chat_a._on_close()
    chat_b._on_close()
    pump(root, 0.3)


# ----------------------------------------------------------------------
# 三、异常提示
# ----------------------------------------------------------------------
def shoot_errors(root: tk.Tk) -> None:
    print("== 异常提示 ==")
    win = tk.Toplevel(root)
    app = ClientApp(win, host="127.0.0.1", port=65500)
    win.geometry("+60+320")
    pump(root, 0.5)

    catcher = DialogCatcher("连接失败", OUT / "11_连接失败提示.png")
    catcher.start()
    app.connect()
    wait_for(root, lambda: catcher.caught, 20)
    pump(root, 0.4)
    app._on_close()
    print("  ✓ 11 连接失败提示")

    # 端口占用
    import socket
    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    blocker.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    blocker.bind(("0.0.0.0", 9010))
    blocker.listen(1)
    try:
        win2 = tk.Toplevel(root)
        srv = ServerApp(win2, port=9010)
        win2.geometry("+60+320")
        pump(root, 0.4)
        catcher2 = DialogCatcher("启动失败", OUT / "12_端口占用提示.png")
        catcher2.start()
        srv.start_listen()
        wait_for(root, lambda: catcher2.caught, 15)
        pump(root, 0.3)
        srv._on_close()
        print("  ✓ 12 端口占用提示")
    finally:
        blocker.close()


def main() -> None:
    enable_dpi_awareness()
    root = tk.Tk()
    root.withdraw()
    setup_style(root)

    # 每次截图前清空接收目录，保证“同名重命名”演示从 a.txt / a(1).txt 开始
    import shutil
    shutil.rmtree(ROOT / "file_transfer" / "received", ignore_errors=True)

    shoot_file_transfer(root)
    shoot_chat(root)
    shoot_errors(root)

    root.destroy()
    print("全部截图完成 ->", OUT)


if __name__ == "__main__":
    main()