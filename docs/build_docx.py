# -*- coding: utf-8 -*-
"""生成《系统文档.docx》——网络程序开发大作业。

运行（使用工程内置 Python）：
    python docs/build_docx.py
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "screenshots"
OUT = ROOT / "docs" / "系统文档.docx"

DARK = RGBColor(0x1F, 0x29, 0x37)
BLUE = RGBColor(0x1D, 0x4E, 0xD8)
GRAY = RGBColor(0x6B, 0x72, 0x80)

BODY_FONT = "宋体"
HEAD_FONT = "微软雅黑"


# ----------------------------------------------------------------------
# 字体与排版小工具
# ----------------------------------------------------------------------
def set_run_font(run, name: str, size: float | None = None,
                 bold: bool | None = None, color: RGBColor | None = None) -> None:
    run.font.name = name
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), name)
    rfonts.set(qn("w:ascii"), name)
    rfonts.set(qn("w:hAnsi"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = color


def style_document(doc: Document) -> None:
    normal = doc.styles["Normal"]
    normal.font.name = BODY_FONT
    normal.font.size = Pt(10.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(3)

    for name, size, color in (("Heading 1", 18, BLUE), ("Heading 2", 14, DARK),
                              ("Heading 3", 12, DARK)):
        st = doc.styles[name]
        st.font.name = HEAD_FONT
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = color
        st.element.rPr.rFonts.set(qn("w:eastAsia"), HEAD_FONT)
        st.paragraph_format.space_before = Pt(12 if name != "Heading 1" else 18)
        st.paragraph_format.space_after = Pt(6)


def para(doc: Document, text: str = "", size: float = 10.5, bold: bool = False,
         color: RGBColor | None = None, align=None, indent: float = 0,
         space_after: float = 3) -> None:
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    p.paragraph_format.first_line_indent = Cm(indent)
    p.paragraph_format.space_after = Pt(space_after)
    run = p.add_run(text)
    set_run_font(run, BODY_FONT, size, bold, color)


def bullet(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.line_spacing = 1.4
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run(text)
    set_run_font(run, BODY_FONT, 10.5)


def shade(cell, color: str = "DCE6F2") -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tc_pr.append(shd)


def table(doc: Document, headers: list[str], rows: list[list[str]],
          widths: list[float] | None = None, size: float = 9) -> None:
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    # 表头跨页重复，行内不拆页
    tr_pr = t.rows[0]._tr.get_or_add_trPr()
    header_flag = OxmlElement("w:tblHeader")
    header_flag.set(qn("w:val"), "true")
    tr_pr.append(header_flag)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False

    for i, head in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = cell.paragraphs[0].add_run(head)
        set_run_font(run, HEAD_FONT, size, True, DARK)
        shade(cell)

    for row in rows:
        cells = t.add_row().cells
        for i, value in enumerate(row):
            cells[i].paragraphs[0].alignment = (
                WD_ALIGN_PARAGRAPH.CENTER if i == 0 and len(str(value)) <= 4
                else WD_ALIGN_PARAGRAPH.LEFT)
            run = cells[i].paragraphs[0].add_run(str(value))
            set_run_font(run, BODY_FONT, size)

    if widths:
        for i, w in enumerate(widths):
            for row in t.rows:
                row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def figure(doc: Document, name: str, caption: str, width: float = 12.0) -> None:
    path = SHOTS / name
    if not path.exists():
        raise FileNotFoundError(path)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True     # 图和图注不能被分页拆开
    p.add_run().add_picture(str(path), width=Cm(width))

    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(8)
    run = cap.add_run(caption)
    set_run_font(run, BODY_FONT, 9, False, GRAY)


def add_page_number(section) -> None:
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_end)
    set_run_font(run, BODY_FONT, 9, False, GRAY)


def add_header(section, text: str) -> None:
    p = section.header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = p.add_run(text)
    set_run_font(run, BODY_FONT, 8.5, False, GRAY)


# ----------------------------------------------------------------------
# 文档内容
# ----------------------------------------------------------------------
def build() -> Path:
    doc = Document()
    style_document(doc)

    section = doc.sections[0]
    section.page_height = Cm(29.7)
    section.page_width = Cm(21.0)
    section.top_margin = Cm(2.4)
    section.bottom_margin = Cm(2.2)
    section.left_margin = Cm(2.4)
    section.right_margin = Cm(2.0)
    add_header(section, "网络程序开发大作业 · 系统文档")
    add_page_number(section)

    # ---------------- 封面 ----------------
    for _ in range(3):
        doc.add_paragraph()
    para(doc, "网络程序开发", 16, True, GRAY, WD_ALIGN_PARAGRAPH.CENTER, space_after=6)
    para(doc, "大作业 · 系统文档", 15, False, GRAY, WD_ALIGN_PARAGRAPH.CENTER, space_after=24)
    para(doc, "基于 TCP 流式套接字的", 22, True, DARK, WD_ALIGN_PARAGRAPH.CENTER, space_after=6)
    para(doc, "单文件传输系统 与 两人点对点聊天系统", 20, True, DARK,
         WD_ALIGN_PARAGRAPH.CENTER, space_after=10)
    para(doc, "—— 图形用户界面实现 ——", 13, False, BLUE, WD_ALIGN_PARAGRAPH.CENTER,
         space_after=60)

    info = doc.add_table(rows=4, cols=2)
    info.alignment = WD_TABLE_ALIGNMENT.CENTER
    labels = ["课程名称", "姓名", "学号", "提交日期"]
    values = ["网络程序开发", "孔祥烁", "20243948", "2026 年 12 月"]
    for i, (k, v) in enumerate(zip(labels, values)):
        left, right = info.rows[i].cells
        left.width = Cm(4.0)
        right.width = Cm(8.0)
        for cell, text, bold in ((left, k + "：", True), (right, v, False)):
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if bold else WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(text)
            set_run_font(run, BODY_FONT, 11, bold)

    for _ in range(3):
        doc.add_paragraph()
    para(doc, "石家庄铁道大学", 12, False, GRAY, WD_ALIGN_PARAGRAPH.CENTER, space_after=2)

    doc.add_page_break()

    # ---------------- 一、项目概述 ----------------
    doc.add_heading("一、项目概述", level=1)
    para(doc, "本作业实现了两个基于 TCP 流式套接字（SOCK_STREAM）的图形界面程序，全部使用 "
              "Python 标准库完成，不依赖任何第三方包，拿到源码即可运行：", indent=0.74)
    bullet(doc, "单文件传输系统：服务端监听指定端口，客户端连接后选择本地文件发送；服务端接收"
                "文件名、文件大小和文件内容，保存到 received/ 目录，并对文件大小做校验。")
    bullet(doc, "两人点对点聊天系统：程序可在「监听模式」与「连接模式」之间切换，监听方等待连接、"
                "连接方主动连接，连接建立后双方可以互发文本消息。")

    doc.add_heading("1.1 运行环境", level=2)
    table(doc, ["项目", "配置"], [
        ["操作系统", "Windows 10 / 11（开发测试环境：Windows 11 24H2）"],
        ["运行环境", "Python 3.12.5（3.9 及以上均可）"],
        ["界面库", "tkinter / ttk（Python 标准库，Tk 8.6）"],
        ["第三方依赖", "无（截图工具用到 Pillow，不属于系统功能）"],
        ["测试", "unittest，14 个用例"],
    ], widths=[4.0, 11.6])

    doc.add_heading("1.2 代码仓库", level=2)
    para(doc, "https://github.com/klsjSDE6/network-programming-socket-apps", 10.5, True, BLUE,
         indent=0.74)
    para(doc, "仓库包含全部源代码、自动化测试、界面截图和本文档。首次推送可执行：", indent=0.74)
    para(doc, "git init && git add . && git commit -m \"网络程序开发大作业\"", 10, False, GRAY,
         indent=1.2)
    para(doc, "git remote add origin https://github.com/klsjSDE6/network-programming-socket-apps.git",
         10, False, GRAY, indent=1.2)
    para(doc, "git push -u origin master", 10, False, GRAY, indent=1.2)

    # ---------------- 二、开发工具与技术 ----------------
    doc.add_heading("二、开发工具与技术", level=1)
    doc.add_heading("2.1 开发工具", level=2)
    table(doc, ["工具", "用途"], [
        ["Python 3.12.5", "开发语言与运行环境"],
        ["VS Code / PyCharm", "代码编辑与调试"],
        ["Windows 命令提示符", "运行程序、执行自动化测试"],
        ["Git + Gitee", "版本管理与代码托管"],
        ["unittest", "编写并运行自动化测试"],
        ["Windows 截图工具 / 自写截图脚本", "截取界面图，写入本文档"],
    ], widths=[6.0, 9.6])

    doc.add_heading("2.2 用到的技术", level=2)
    table(doc, ["技术", "说明", "使用位置"], [
        ["socket", "TCP 流式套接字：bind / listen / accept / connect / sendall / recv",
         "两个系统"],
        ["threading", "监听、接收、发送在子线程执行，界面不卡顿", "两个系统"],
        ["queue.Queue", "子线程投递事件，主线程定时取出刷新界面", "两个系统"],
        ["tkinter / ttk", "窗口、输入框、按钮、进度条、日志区、状态栏", "两个系统"],
        ["json", "应用层协议头序列化（一行一个 JSON）", "两个系统"],
        ["unittest", "14 个自动化测试用例", "tests/"],
    ], widths=[3.4, 9.2, 3.0])

    doc.add_heading("2.3 为什么选择 TCP", level=2)
    para(doc, "TCP 面向连接、可靠、有序、不丢包，文件传输必须保证字节顺序和完整性；聊天消息虽然"
              "短小，但也要求可靠到达。两个系统都使用 socket.SOCK_STREAM，并自行设计应用层协议解决 "
              "TCP 的「粘包 / 拆包」问题——协议头用一行 JSON，文件内容按定长紧跟其后。", indent=0.74)

    # ---------------- 三、系统设计 ----------------
    doc.add_heading("三、系统设计", level=1)
    doc.add_heading("3.1 代码结构", level=2)
    para(doc, "界面层只负责收集输入和显示状态，真正的收发逻辑放在 core.py 中，既方便用 unittest "
              "脱离界面做自动化测试，也方便以后替换界面。", indent=0.74)
    table(doc, ["文件", "职责"], [
        ["common.py", "协议读写工具（LineReader、send_json）、文件名安全处理、大小格式化"],
        ["ui.py", "界面主题、DPI 适配、日志控件"],
        ["file_transfer/core.py", "FileServerCore / FileClientCore：协议、分块收发、校验、重名处理"],
        ["file_transfer/server_gui.py", "服务端窗口"],
        ["file_transfer/client_gui.py", "客户端窗口"],
        ["chat/core.py", "ChatListener / ChatPeer：监听、连接、收发、断开检测"],
        ["chat/chat_gui.py", "聊天窗口（监听 / 连接双模式）"],
        ["tests/", "14 个自动化测试"],
        ["tools/", "窗口截图工具（生成文档插图）"],
    ], widths=[6.2, 9.4])

    doc.add_heading("3.2 单文件传输系统", level=2)
    para(doc, "通信流程如下（客户端先发协议头，服务端确认后客户端再分块发送文件内容）：", indent=0.74)
    para(doc, "① connect(ip, port)  →  ② 发送 {\"type\":\"file\",\"name\":...,\"size\":...}\\n  →  "
              "③ 服务端回 {\"type\":\"ready\"}  →  ④ 客户端按 64 KB 分块发送文件内容  →  "
              "⑤ 服务端校验大小后回 {\"type\":\"result\",\"ok\":true,\"saved\":...,\"size\":...}",
         9.5, False, GRAY, indent=1.2)

    doc.add_heading("协议字段", level=3)
    table(doc, ["方向", "报文", "字段说明"], [
        ["C→S", "请求头", "type=file、name（文件名）、size（字节数）"],
        ["S→C", "就绪", "type=ready"],
        ["S→C", "结果", "type=result、ok、saved（实际保存名）、size、message（失败原因）"],
    ], widths=[2.2, 3.0, 10.4])

    doc.add_heading("关键处理", level=3)
    bullet(doc, "粘包处理：LineReader 内部维护缓冲区，按换行切出协议头；读头之后缓冲区里可能已经带了"
                "文件内容的开头，所以文件数据要先从缓冲区取，再继续 recv，否则会丢字节。")
    bullet(doc, "分块传输：文件按 64 KB 一块发送，不需要一次性读入内存，上 GB 的文件也只占几十 KB 内存。")
    bullet(doc, "同名重命名：a.txt 已存在时保存为 a(1).txt，再传一次是 a(2).txt。")
    bullet(doc, "大小校验：服务端统计实收字节数并与请求头中的 size 比较，一致才回 ok=true，客户端据此"
                "显示「校验成功 / 失败」。")
    bullet(doc, "断点安全：先写 xxx.part，校验通过后 os.replace 改成正式文件名；中途断开时删除临时文件，"
                "接收目录里不会出现半截文件。")
    bullet(doc, "路径安全：客户端传来的文件名先经 basename 和正则清洗，../../evil.txt 只会保存成 evil.txt。")
    bullet(doc, "端口占用检测：Windows 下 SO_REUSEADDR 允许重复绑定同一端口，程序改用 "
                "SO_EXCLUSIVEADDRUSE，端口被占用时立即报错并提示。")

    doc.add_heading("3.3 点对点聊天系统", level=2)
    para(doc, "监听模式：bind(0.0.0.0, 端口) → listen(1) → accept()，收到连接后创建 ChatPeer；"
              "连接模式：connect(对方 IP, 端口)，成功后同样创建 ChatPeer。两种模式下双方完全对等，"
              "都能收发消息，没有「服务器 / 客户端」之分。", indent=0.74)
    table(doc, ["报文", "说明"], [
        ["{\"type\":\"hello\",\"nick\":\"张三\"}", "连接建立后双方各发一条，交换昵称"],
        ["{\"type\":\"msg\",\"nick\":...,\"text\":...,\"time\":...}", "一条聊天消息"],
        ["{\"type\":\"bye\"}", "主动断开前的道别，对方据此提示「对方已断开连接」"],
    ], widths=[9.6, 6.0])

    para(doc, "界面状态机：idle →（开始监听）→ listening →（对方连接）→ connected；"
              "connected →（对方断开 / 自己断开）→ idle。空消息、超过 1000 字的消息不发送；"
              "对方直接关窗口（没有发 bye）时 recv 返回空字节，同样提示「对方已断开连接」。", indent=0.74)

    doc.add_heading("3.4 界面与线程模型", level=2)
    para(doc, "网络操作全部放在子线程，子线程只往 queue.Queue 里放事件（日志、进度、连接状态），"
              "主线程每 80 ms 取出刷新控件。这样传输大文件时界面不卡、进度条正常走动，也避免在子线程"
              "直接操作 tkinter 控件导致崩溃（tkinter 不是线程安全的）。", indent=0.74)

    # ---------------- 四、功能实现对照 ----------------
    doc.add_heading("四、功能实现对照", level=1)
    doc.add_heading("4.1 单文件传输系统（作业要求 1–9）", level=2)
    table(doc, ["编号", "要求", "实现情况"], [
        ["(1)", "服务端输入端口、开始监听、显示状态和日志", "端口输入框 + 开始/停止监听 + 状态 + 日志区"],
        ["(2)", "客户端输入 IP、端口、连接", "IP/端口输入框 + 连接/断开按钮"],
        ["(3)", "选择文件后显示文件名和大小", "选择文件按钮 + 文件名（加粗）+ 大小（含字节数）"],
        ["(4)", "先发文件名和大小，再分块发内容", "JSON 头 + 64 KB 分块 sendall"],
        ["(5)", "保存到 received/，同名自动重命名", "a.txt → a(1).txt → a(2).txt"],
        ["(6)", "客户端进度、服务端日志显示文件名和大小", "进度条 + 百分比；日志「接收完成：xxx（1.4 MB）」"],
        ["(7)", "完成后大小校验，显示成功/失败", "服务端比对字节数，客户端弹窗提示"],
        ["(8)", "异常提示（文件不存在、连接失败、端口占用、对方断开、保存失败）", "均有弹窗或状态栏提示"],
        ["(9)", "界面要素齐全", "IP/端口、连接/监听、选择文件、文件信息、进度条、日志、发送按钮"],
    ], widths=[1.4, 7.4, 6.8], size=8.5)

    doc.add_heading("4.2 点对点聊天系统（作业要求 1–10）", level=2)
    table(doc, ["编号", "要求", "实现情况"], [
        ["(1)", "可选择监听模式或连接模式", "单选按钮切换，按钮文字随之变化"],
        ["(2)", "监听模式输入端口并开始监听", "监听线程 bind/listen/accept"],
        ["(3)", "连接模式输入 IP、端口并连接", "connect + 超时/拒绝提示"],
        ["(4)", "输入昵称，连接成功后显示在状态栏", "状态栏显示地址与对端昵称"],
        ["(5)", "消息区显示双方消息，格式 [时间] 昵称：内容", "时间灰色、对方蓝色、自己绿色"],
        ["(6)", "输入框 + 发送按钮，回车发送", "Enter 发送，Shift+Enter 换行"],
        ["(7)", "对方能收到并显示", "JSON 行消息双向收发"],
        ["(8)", "空消息不能发送，超长限制 1000 字", "状态栏提示；超过自动截断"],
        ["(9)", "连接成功/失败、对方断开、发送失败有提示", "状态栏 + 系统消息 + 失败弹窗"],
        ["(10)", "界面要素齐全", "模式、IP/端口、昵称、监听/连接、消息区、输入框、发送、状态栏"],
    ], widths=[1.4, 7.4, 6.8], size=8.5)

    # ---------------- 五、操作手册 ----------------
    doc.add_heading("五、用户操作手册", level=1)
    doc.add_heading("5.1 启动程序", level=2)
    para(doc, "打开两个命令行窗口，进入项目目录（D:\\网络程序开发\\06_socket_gui）：", indent=0.74)
    for line in (
        "python file_transfer\\server_gui.py --port 9000      :: 文件传输服务端",
        "python file_transfer\\client_gui.py --port 9000      :: 文件传输客户端",
        "python chat\\chat_gui.py --nick 张三 --port 9001      :: 聊天（监听方）",
        "python chat\\chat_gui.py --nick 李四 --port 9001      :: 聊天（连接方）",
    ):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.8)
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(line)
        set_run_font(run, "Consolas", 9.5, False, RGBColor(0x33, 0x41, 0x55))

    doc.add_heading("运行前检查", level=3)
    bullet(doc, "执行 python --version，确认是 Python 3.9 及以上版本（本项目在 3.12.5 上开发）。")
    bullet(doc, r"命令提示符里先 cd /d D:\网络程序开发\06_socket_gui 进入项目目录，再执行上面的命令。")
    bullet(doc, "首次运行时 Windows 会弹出防火墙提示，勾选「专用网络」并点击「允许访问」，"
                "否则别的电脑连不进来。")
    bullet(doc, "跨机测试前，在监听方执行 ipconfig 查看「IPv4 地址」，确认两台电脑在同一网段。")
    bullet(doc, "9000 / 9001 被占用时，换一个端口即可，例如 --port 9002，两端保持一致。")

    doc.add_page_break()
    doc.add_heading("5.2 文件传输：把文件从客户端发到服务端", level=2)
    para(doc, "第 1 步：启动服务端，在「监听端口」填 9000，点击「开始监听」。状态变为绿色"
              "「● 监听中 0.0.0.0:9000」，日志显示服务已启动。", indent=0.74)
    figure(doc, "01_文件传输_服务端_监听中.png", "图 1  服务端开始监听")

    para(doc, "第 2 步：启动客户端，填写服务器 IP（本机测试用 127.0.0.1）和端口 9000，点击「连接」，"
              "状态显示「● 已连接」。再点击「选择文件」，界面显示文件名和大小。", indent=0.74)
    figure(doc, "02_文件传输_客户端_已选择文件.png", "图 2  客户端连接成功并选择文件")

    para(doc, "第 3 步：点击「发送」，进度条实时走动。发送完成后弹出「发送成功」对话框，状态显示"
              "「发送完成，校验成功」，日志记录服务端保存的文件名。", indent=0.74)
    figure(doc, "03_文件传输_客户端_发送完成.png", "图 3  客户端发送完成并通过校验")
    figure(doc, "05_文件传输_校验成功对话框.png", "图 4  校验成功提示框", width=8.0)

    para(doc, "第 4 步：查看服务端日志，可以看到「开始接收」「接收完成……校验成功」。再发一次同名文件，"
              "服务端自动保存为「示例文档(1).txt」，日志中两条记录的保存名不同。点击「打开目录」可"
              "直接查看 received/ 中的文件。", indent=0.74)
    figure(doc, "04_文件传输_服务端_接收完成.png", "图 5  服务端接收完成（含同名自动重命名）")

    doc.add_heading("5.3 点对点聊天", level=2)
    para(doc, "第 1 步：张三的窗口保持「监听模式」，端口 9001，昵称「张三」，点击「开始监听」。", indent=0.74)
    para(doc, "第 2 步：李四的窗口选择「连接模式」，对方 IP 填 127.0.0.1，端口 9001，昵称「李四」，"
              "点击「连接」。", indent=0.74)
    para(doc, "第 3 步：连接成功后双方状态栏都显示「已连接」，聊天区提示「×× 已加入聊天」。在输入框"
              "输入文字，按 Enter 或点「发送」；消息以 [时间] 昵称：内容 的格式显示。", indent=0.74)
    figure(doc, "08_聊天_双方联调.png", "图 6  聊天双方联调（左：监听方张三；右：连接方李四）", width=15.0)

    para(doc, "第 4 步：任意一方点击「断开」，另一方聊天区出现「对方已断开连接」，状态栏变红提示，"
              "发送功能自动禁用。", indent=0.74)
    figure(doc, "10_聊天_对方断开.png", "图 7  对方断开连接后的提示", width=10.0)

    doc.add_heading("5.4 异常提示", level=2)
    table(doc, ["场景", "提示方式"], [
        ["空消息", "状态栏橙色提示「消息不能为空」，消息不发送"],
        ["消息超过 1000 字", "状态栏提示，输入框自动截断到 1000 字"],
        ["连接失败（对方未监听）", "弹窗「连接失败：连接被拒绝……」"],
        ["端口被占用", "弹窗「端口 9010 已被占用，无法监听」"],
        ["传输中对方断开", "客户端弹窗「发送失败：对方已断开连接」，服务端日志记录失败"],
        ["文件不存在", "弹窗「文件不存在」"],
    ], widths=[7.0, 8.6])

    figure(doc, "09_聊天_空消息提示.png", "图 8  发送空消息时的状态栏提示", width=10.5)
    figure(doc, "11_连接失败提示.png", "图 9  连接失败提示框", width=8.0)
    figure(doc, "12_端口占用提示.png", "图 10  端口被占用提示框", width=9.5)

    # ---------------- 六、测试 ----------------
    doc.add_heading("六、测试与验证", level=1)
    doc.add_heading("6.1 自动化测试", level=2)
    para(doc, "运行 python -m unittest discover -s tests -t . -v，14 个用例全部通过：", indent=0.74)
    table(doc, ["用例", "验证内容"], [
        ["test_send_and_verify", "2 MB 文件跨多个 64 KB 分块传输，内容逐字节一致，校验成功"],
        ["test_duplicate_name_renamed", "同一连接连续发两次，第二次保存为 a(1).txt"],
        ["test_path_traversal_name_is_sanitized", "../../evil.txt 被清洗成 evil.txt，不会写到目录外"],
        ["test_peer_disconnect_midway", "只发一半就断开：记录失败，不留下 .part 和半截文件"],
        ["test_empty_file", "0 字节文件也能正常收发"],
        ["test_missing_file_raises", "文件不存在时抛出 FileNotFoundError"],
        ["test_port_in_use", "端口被占用时 bind 抛 OSError"],
        ["test_hello_exchange", "双方交换昵称，均收到 joined 事件"],
        ["test_messages_both_ways", "双向收发文本，昵称、内容、时间都正确"],
        ["test_empty_message_rejected", "空字符串、纯空格、纯换行都被拒绝"],
        ["test_too_long_message_rejected", "1001 字被拒绝，正好 1000 字可以发送"],
        ["test_peer_disconnect_notified", "对方发 bye 后，本端收到「对方已断开连接」"],
        ["test_abnormal_disconnect_notified", "对方直接关闭 socket（无 bye）也能检测到断开"],
        ["test_connect_refused", "连接未监听的端口抛异常"],
    ], widths=[6.6, 9.0], size=8.5)

    doc.add_heading("6.2 手工验收", level=2)
    table(doc, ["验收步骤", "预期结果", "实际"], [
        ["服务端监听 9000 后再监听一次", "提示端口被占用", "符合"],
        ["客户端发送 1.4 MB 文本", "进度条到 100%，弹窗校验成功", "符合"],
        ["连续发送同名文件两次", "保存为 示例文档.txt 与 示例文档(1).txt", "符合"],
        ["传输过程中关闭服务端", "客户端提示发送失败，状态复位", "符合"],
        ["聊天发送空消息", "不发送，状态栏提示", "符合"],
        ["聊天发送 1001 字", "截断到 1000 字并提示", "符合"],
        ["聊天中关闭对方窗口", "另一端立即提示对方断开", "符合"],
        ["两台电脑在同一局域网联调", "用对方 IP 可正常传输与聊天", "符合"],
    ], widths=[6.6, 6.6, 2.4], size=8.5)

    # ---------------- 七、常见问题 ----------------
    doc.add_heading("七、常见问题", level=1)
    faq = [
        ("客户端连接被拒绝怎么办？",
         "检查服务端是否已点击「开始监听」、IP 和端口是否一致；跨机时确认两台电脑在同一网段，"
         "且 Windows 防火墙允许 Python 通信（首次运行会弹防火墙提示，勾选「专用网络」）。"),
        ("本机能连，跨机连不上？",
         "用 ipconfig 确认真实内网 IP（监听方界面标题下方也显示本机 IP）；关闭或放行防火墙；"
         "部分校园网 / 公司网络做了端口隔离，需要换网络环境测试。"),
        ("中文文件名会乱码吗？",
         "不会。协议头统一用 UTF-8，json.dumps(ensure_ascii=False) 编码后发送，接收端按 UTF-8 解码。"),
        ("发送大文件会卡死吗？",
         "不会。文件按 64 KB 分块发送，界面在子线程收发、主线程刷新，实测 2 MB 文件不到 0.1 秒。"),
        ("端口被占用怎么办？",
         "换一个端口（如 9002、9011），或先关闭占用该端口的程序；程序会弹出「端口已被占用」提示。"),
    ]
    for q, a in faq:
        para(doc, "Q：" + q, 10.5, True, DARK, indent=0)
        para(doc, "A：" + a, 10.5, False, None, indent=0.74)

    # ---------------- 八、提交说明 ----------------
    doc.add_heading("八、提交说明", level=1)
    bullet(doc, "源代码：06_socket_gui/ 整个目录（不含 __pycache__）")
    bullet(doc, "系统文档：docs/系统文档.md 与 docs/系统文档.docx")
    bullet(doc, "界面截图：screenshots/ 共 12 张")
    bullet(doc, "压缩包：网络程序开发大作业_文件传输与聊天.zip")
    para(doc, "代码仓库：https://github.com/klsjSDE6/network-programming-socket-apps", 10.5, True,
         BLUE, indent=0.74)

    doc.core_properties.title = "网络程序开发大作业 系统文档"
    doc.core_properties.subject = "基于 TCP 流式套接字的文件传输与点对点聊天系统"
    doc.core_properties.author = "孔祥烁"
    doc.save(OUT)
    return OUT


if __name__ == "__main__":
    path = build()
    print("saved", path, path.stat().st_size, "bytes")