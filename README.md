# Windows 已安装程序检测工具

扫描本机所有已安装程序，自动分类并提供卸载建议。纯 Python 标准库，零额外依赖即可运行核心功能。

## 功能

- **注册表扫描** — 读取 `HKLM` / `HKCU` 的 Uninstall 注册表键，枚举所有已安装程序
- **自动分类** — 将程序归入浏览器、办公、开发工具、设计、影音、压缩、输入法、云存储、游戏、驱动、系统工具等 16 个类别
- **卸载建议** — 四级建议体系：🟢可卸载 / 🟡谨慎 / 🔴系统组件 / ⛔流氓软件（含 495 条中文知识库）
- **多格式报告** — 控制台、CSV、JSON、HTML 可视化报告
- **GUI 面板** — Tkinter 图形界面，支持搜索、分类筛选、排序、右键卸载
- **LLM 增强**（可选） — 调用 DeepSeek / OpenAI / Claude / 千问为未知程序生成描述

## 环境要求

- Windows 操作系统
- Python 3.8+

## 快速开始

```bash
# 命令行扫描
python run.py

# 启动 GUI 图形面板（纯标准库，无需安装任何依赖）
python run.py --gui

# 生成 HTML 报告
python run.py --html

# 列出未识别的程序
python run.py --list-unknown
```

## LLM 增强（可选）

```bash
pip install openai

# 用 DeepSeek 为未知程序生成描述
python run.py --llm-key sk-xxx --llm-provider deepseek --merge-db
```

支持的 LLM 提供商：`deepseek`（推荐）、`openai`、`anthropic`、`qwen`

## 打包

```bash
python dabao.py
```

产物在 `dist/软件检测.exe`（~12MB，双击即用）。

## 文件结构

```
├── run.py                 # CLI 入口
├── gui.py                 # GUI 面板 (Tkinter)
├── software_detector.py   # 核心引擎（扫描/分类/报告）
├── software_db.json       # 软件描述知识库（~495 条）
├── dabao.py               # PyInstaller 打包脚本
├── requirements.txt       # 依赖（仅 LLM 功能需要）
├── prompts.md             # LLM 提示词参考
├── LICENSE                # MIT License
└── README.md              # 本文件
```

## 许可证

MIT License — 详见 [LICENSE](LICENSE)
