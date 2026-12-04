# 网络程序开发大作业：基于 TCP 流式套接字的两个图形界面系统

石家庄铁道大学 · 网络程序开发课程大作业

| 系统 | 入口 | 说明 |
| --- | --- | --- |
| 单文件传输系统 | `file_transfer/server_gui.py`、`file_transfer/client_gui.py` | 服务端监听端口，客户端选择本地文件发送；服务端接收文件名、大小和内容并保存校验 |
| 两人点对点聊天 | `chat/chat_gui.py` | 一方监听、一方连接，连接建立后双方互发文本消息 |

完整的系统文档（工具/技术、功能实现、操作手册、界面截图）见 [`docs/系统文档.md`](docs/系统文档.md)。

代码仓库：<https://github.com/klsjSDE6/network-programming-socket-apps>

---

## 一、环境

- Windows 10 / 11
- Python 3.12（只用标准库 `socket`、`threading`、`tkinter`、`queue`，**不需要安装任何第三方包**）
- 跨机测试时，两台电脑需在同一局域网，且防火墙放行对应端口

## 二、快速开始

```bat
cd 06_socket_gui

:: 1) 文件传输
python file_transfer\server_gui.py --port 9000
python file_transfer\client_gui.py --port 9000        :: 另开一个窗口

:: 2) 点对点聊天
python chat\chat_gui.py --nick 张三 --port 9001
python chat\chat_gui.py --nick 李四 --port 9001        :: 另开一个窗口，切到“连接模式”
```

## 三、目录结构

```
06_socket_gui/
├─ common.py                 公共工具：JSON 行协议、LineReader、文件名处理、大小格式化
├─ ui.py                     tkinter/ttk 主题、DPI 适配、日志控件
├─ file_transfer/
│  ├─ core.py                文件传输核心（协议、分块收发、校验、重名处理）
│  ├─ server_gui.py          服务端界面
│  ├─ client_gui.py          客户端界面
│  └─ received/              服务端接收目录（运行后生成）
├─ chat/
│  ├─ core.py                聊天核心（监听、连接、收发、断开检测）
│  └─ chat_gui.py            聊天界面（监听/连接双模式）
├─ tests/
│  ├─ test_file_transfer.py  文件传输自动化测试（7 项）
│  └─ test_chat.py           聊天自动化测试（7 项）
├─ tools/
│  ├─ shot.py                Win32 PrintWindow 窗口截图工具（生成文档插图用）
│  └─ make_screenshots.py    自动操作界面并截图
├─ screenshots/              文档用界面截图 12 张
├─ docs/
│  ├─ 系统文档.md
│  └─ 系统文档.docx
└─ README.md
```

## 四、运行测试

```bat
python -m unittest discover -s tests -t . -v
```

当前结果：**14 个用例全部通过**（大文件分块、同名重命名、路径穿越、中途断开、空文件、端口占用、空消息、超长消息、双向收发、断开通知等）。

## 五、协议速览

文件传输（TCP 长连接，可连续发送多个文件）：

```
客户端 → 服务端   {"type":"file","name":"报告.docx","size":123456}\n
服务端 → 客户端   {"type":"ready"}\n
客户端 → 服务端   文件原始字节（正好 size 字节，64 KB 一块）
服务端 → 客户端   {"type":"result","ok":true,"saved":"报告(1).docx","size":123456}\n
```

聊天（TCP，双方对等）：

```
{"type":"hello","nick":"张三"}
{"type":"msg","nick":"张三","text":"你好","time":"16:30:01"}
{"type":"bye"}
```

## 六、说明

- 服务端收到同名文件自动改名为 `a(1).txt`、`a(2).txt`……；先写 `.part` 临时文件，大小校验通过后才改成正式文件名，中途断开不会留下损坏文件。
- 客户端的文件名会去掉路径部分，防止 `../../evil.txt` 这类路径穿越写到接收目录之外。
- 界面所有耗时操作（连接、接收、发送）都在子线程执行，通过 `queue` 回到主线程刷新界面，避免窗口卡死。