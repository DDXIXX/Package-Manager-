r"""
Windows 安装程序检测引擎
=======================
扫描 Windows 注册表，获取所有已安装程序的详细信息。
纯标准库实现，无需额外依赖。

数据来源：
  - HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall
  - HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall  (32位程序)
  - HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall  (当前用户)
"""

import winreg
import json
import csv
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path


# ============================================================
# 注册表扫描
# ============================================================

# 注册表扫描路径配置
REGISTRY_PATHS = [
    # (Hive, 路径, 架构标识)
    (winreg.HKEY_LOCAL_MACHINE,
     r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
     "64-bit"),
    (winreg.HKEY_LOCAL_MACHINE,
     r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
     "32-bit"),
    (winreg.HKEY_CURRENT_USER,
     r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
     "User"),
]

# 需要提取的字段
VALUE_NAMES = [
    "DisplayName",
    "DisplayVersion",
    "Publisher",
    "InstallDate",
    "InstallLocation",
    "UninstallString",
    "Comments",
    "HelpLink",
    "URLInfoAbout",
    "EstimatedSize",
    "DisplayIcon",
    "Readme",
    "Contact",
    "ModifyPath",
    "NoModify",
    "NoRepair",
    "SystemComponent",
    "WindowsInstaller",
    "ParentKeyName",
]


def safe_get_value(key, value_name):
    """安全读取注册表值，失败返回 None"""
    try:
        value, _ = winreg.QueryValueEx(key, value_name)
        return value
    except FileNotFoundError:
        return None


def scan_registry():
    """
    扫描注册表获取所有已安装程序。

    Returns:
        list[dict]: 程序信息列表，每个字典包含名称、版本、发行商等字段
    """
    programs = []
    seen = set()  # 用于去重（同一程序可能出现在多个注册表路径）

    for hive, path, arch in REGISTRY_PATHS:
        try:
            with winreg.OpenKey(hive, path) as parent_key:
                subkey_count = winreg.QueryInfoKey(parent_key)[0]

                for i in range(subkey_count):
                    try:
                        subkey_name = winreg.EnumKey(parent_key, i)
                        with winreg.OpenKey(parent_key, subkey_name) as product_key:
                            info = {"RegistryPath": f"{path}\\{subkey_name}",
                                     "Architecture": arch}

                            for val in VALUE_NAMES:
                                info[val] = safe_get_value(product_key, val)

                            # 只保留有显示名称的程序
                            display_name = info.get("DisplayName")
                            if not display_name or not display_name.strip():
                                continue

                            # 过滤掉系统组件
                            if info.get("SystemComponent") == 1:
                                continue

                            # 过滤掉 Windows 更新包
                            parent_name = info.get("ParentKeyName") or ""
                            if "KB" in str(parent_name) or "Update for" in str(display_name):
                                if "Microsoft" in str(info.get("Publisher", "")):
                                    continue

                            # 去重：同一 DisplayName 只保留第一个
                            key = (display_name.lower().strip(),
                                   info.get("DisplayVersion", ""),
                                   info.get("Publisher", ""))
                            if key in seen:
                                continue
                            seen.add(key)

                            programs.append(info)

                    except (FileNotFoundError, PermissionError, OSError):
                        continue

        except (FileNotFoundError, PermissionError, OSError):
            continue

    return programs


# ============================================================
# 程序分类
# ============================================================

# 基于名称关键词的分类规则
CATEGORY_RULES = [
    ("安全防护", ["杀毒", "安全", "防护", "防火墙", "病毒", "360", "火绒",
                   "卡巴斯基", "Kaspersky", "Antivirus", "Defender",
                   "Malwarebytes", "Norton", "McAfee", "ESET", "Bitdefender"]),
    ("浏览器", ["浏览器", "Browser", "Chrome", "Firefox", "Edge", "Opera",
                 "Brave", "Vivaldi", "Safari", "Chromium"]),
    ("办公套件", ["Office", "WPS", "LibreOffice", "OpenOffice", "永中",
                   "Excel", "Word", "PowerPoint", "PDF", "金山"]),
    ("即时通讯", ["微信", "QQ", "钉钉", "飞书", "Telegram", "Slack",
                   "Discord", "Skype", "WhatsApp", "Signal", "Line",
                   "Teams", "Zoom", "会议", "WeChat"]),
    ("开发工具", ["Visual Studio", "VS Code", "IntelliJ", "PyCharm",
                   "WebStorm", "Eclipse", "Android Studio", "Git",
                   "Python", "Node.js", "JDK", "Java", "GCC", "Goland",
                   "PhpStorm", "CLion", "Rider", "DataGrip", "Sublime",
                   "Notepad++", "Vim", "Emacs", "Cursor", "Windsurf",
                   "Code", "Terminal", "PowerShell", "Cmder", "MSYS",
                   "MinGW", "Cygwin", "Docker", "Kubernetes", "Postman"]),
    ("设计创作", ["Photoshop", "Illustrator", "InDesign", "Premiere",
                   "After Effects", "Figma", "Sketch", "CorelDRAW",
                   "AutoCAD", "Blender", "Maya", "3ds Max", "SolidWorks",
                   "DaVinci", "剪映", "必剪", "快影", "Lightroom", "Capture One"]),
    ("影音播放", ["播放器", "Player", "VLC", "PotPlayer", "迅雷",
                   "QQ音乐", "网易云", "酷狗", "酷我", "Spotify",
                   "foobar2000", "iTunes", "Bilibili", "抖音", "快手",
                   "Media Player", "Kodi", "Plex", "MPC"]),
    ("压缩工具", ["压缩", "解压", "WinRAR", "7-Zip", "WinZip", "Bandizip",
                   "PeaZip", "RAR", "ZIP"]),
    ("输入法", ["输入法", "搜狗", "讯飞", "百度输入", "微软拼音",
                   "Google 拼音", "手心", "小狼毫", "Rime"]),
    ("网盘存储", ["网盘", "云盘", "百度云", "阿里云盘", "OneDrive",
                   "Dropbox", "Google Drive", "坚果云", "微云", "115",
                   "夸克", "迅雷云盘", "天翼云盘"]),
    ("游戏平台", ["Steam", "Epic Games", "Origin", "Uplay", "Battle.net",
                   "GOG", "WeGame", "游戏", "Game", "Riot", "原神",
                   "崩坏", "王者荣耀", "和平精英", "永劫无间"]),
    ("驱动程序", ["Driver", "驱动", "NVIDIA", "AMD", "Intel", "Realtek",
                   "Chipset", "Audio", "Graphics", "Bluetooth", "WiFi"]),
    ("系统工具", ["Everything", "Listary", "Ditto", "AutoHotkey",
                   "PowerToys", "Rainmeter", "Wallpaper Engine",
                   "CCleaner", "Glary", "Total Commander", "Directory Opus",
                   "Fences", "Start11", "StartAllBack", "TranslucentTB"]),
    ("数据库", ["MySQL", "PostgreSQL", "MongoDB", "Redis", "SQLite",
                   "SQL Server", "Oracle", "MariaDB", "Navicat", "DBeaver"]),
    ("虚拟化", ["VirtualBox", "VMware", "Hyper-V", "WSL", "Parallels",
                   "QEMU", "Sandboxie"]),
    ("教育学习", ["词典", "翻译", "欧路", "有道", "Anki", "Notion",
                   "Obsidian", "Typora", "Xmind", "MindManager"]),
]


def classify_program(name, publisher=""):
    """
    根据程序名称和发行商进行分类。

    Args:
        name: 程序显示名称
        publisher: 发行商名称

    Returns:
        str: 分类标签
    """
    if not name:
        return "其他"

    search_text = f"{name} {publisher}".lower()

    for category, keywords in CATEGORY_RULES:
        for kw in keywords:
            if kw.lower() in search_text:
                return category

    return "其他"


# ============================================================
# 卸载建议分级
# ============================================================

# 建议级别常量
ADVICE_DANGER = "danger"    # ⛔ 建议立即卸载：流氓软件、广告软件、捆绑软件、安全风险
ADVICE_KEEP = "keep"        # 🔴 不建议卸载：系统组件、驱动、运行库
ADVICE_CAUTION = "caution"  # 🟡 谨慎卸载：厂商工具、系统辅助
ADVICE_SAFE = "safe"        # 🟢 可随意卸载：普通应用程序

# 硬件厂商关键词（其工具软件标记为"谨慎卸载"）
HARDWARE_VENDORS = [
    "ASUS", "ASUSTeK", "NVIDIA", "AMD", "Intel", "Realtek",
    "Dell", "HP", "Hewlett-Packard", "Lenovo", "Acer",
    "MSI", "GIGABYTE", "Logitech", "Razer", "Corsair",
    "Seiko Epson", "Epson", "Canon", "HP Inc",
    "Western Digital", "Seagate", "Samsung Electronics",
    "ASRock", "BIOSTAR", "Colorful", "Toshiba", "Sony",
]

# "不建议卸载" 的关键词（名称中包含 -> 系统组件）
KEEP_KEYWORDS = [
    "Driver", "驱动", "Runtime", "Redistributable",
    ".NET Framework", ".NET SDK", ".NET Runtime",
    "Windows SDK", "Windows Driver",
    "Service Pack", "Security Update", "Hotfix",
]

# "不建议卸载" 的发行商 + 名称组合
KEEP_PUBLISHER_PATTERNS = [
    ("Microsoft", ["Runtime", "Redistributable", "Framework",
                    "SDK", "Visual C++", ".NET", "DirectX",
                    "Edge WebView", "Windows Desktop Runtime"]),
]


def get_uninstall_advice(program, db_override=None):
    """
    判断程序的卸载建议级别。

    优先级：数据库显式标记 > 自动规则 > 默认可卸载

    Args:
        program: 程序信息字典
        db_override: 数据库中的建议值（可选），优先级最高

    Returns:
        (advice_level, reason) 元组
        - advice_level: "keep" / "caution" / "safe"
        - reason: 中文原因说明
    """
    name = program.get("DisplayName") or ""
    publisher = program.get("Publisher") or ""
    category = program.get("_category", "")
    is_system = program.get("SystemComponent")
    install_location = (program.get("InstallLocation") or "").lower()

    # === 第1层：数据库显式标记（最高优先级）===
    if db_override:
        if db_override == "danger":
            return ADVICE_DANGER, "⚠ 已知流氓软件/广告软件/捆绑软件，强烈建议立即卸载！"
        elif db_override == "keep":
            return ADVICE_KEEP, "系统关键组件，卸载可能导致系统或部分软件无法正常运行"
        elif db_override == "caution":
            return ADVICE_CAUTION, "系统辅助工具，卸载不影响系统但会失去相关功能"
        elif db_override == "safe":
            return ADVICE_SAFE, "普通应用程序，可随时卸载不影响系统"

    name_lower = name.lower()
    publisher_lower = publisher.lower()

    # === 第2层：自动规则 ===

    # 🔴 不建议卸载
    # 系统组件标记
    if is_system == 1:
        return ADVICE_KEEP, "Windows 系统组件，卸载可能导致系统不稳定"

    # 驱动程序
    if category == "驱动程序":
        return ADVICE_KEEP, "硬件驱动程序，卸载后对应硬件可能无法正常工作"

    # 名称含系统关键词
    for kw in KEEP_KEYWORDS:
        if kw.lower() in name_lower:
            return ADVICE_KEEP, f"系统运行库/驱动类组件，是其他程序运行的基础依赖"

    # 发行商 + 名称组合判断
    for pub, patterns in KEEP_PUBLISHER_PATTERNS:
        if pub.lower() in publisher_lower:
            for pat in patterns:
                if pat.lower() in name_lower:
                    return ADVICE_KEEP, "系统运行库，许多程序依赖此组件运行"

    # 实际安装位置在 Windows 系统目录下
    if install_location and (
            install_location.startswith("c:\\windows\\") or
            install_location.startswith("c:\\windows\\system32\\") or
            "\\winsxs\\" in install_location):
        return ADVICE_KEEP, "位于系统目录，属于 Windows 系统组件"

    # 🟡 谨慎卸载
    # 安全防护软件
    if category == "安全防护":
        return ADVICE_CAUTION, "安全防护软件，卸载后系统将失去该软件提供的安全保护"

    # 输入法
    if category == "输入法":
        return ADVICE_CAUTION, "输入法，卸载后无法使用该输入方式"

    # 系统工具
    if category == "系统工具":
        return ADVICE_CAUTION, "系统增强工具，卸载后失去对应的便捷功能"

    # 硬件厂商软件
    for vendor in HARDWARE_VENDORS:
        if vendor.lower() in publisher_lower:
            return ADVICE_CAUTION, f"硬件厂商配套软件，用于管理{vendor}设备的驱动和功能设置"

    # 名称含服务/框架类关键词
    caution_keywords = ["Service", "Framework", "Controller", "Plugin",
                        "Add-in", "AddOn", "Extension", "Launcher"]
    for kw in caution_keywords:
        if kw.lower() in name_lower:
            # 排除明显的应用程序
            skip_words = ["Steam", "Epic", "Battle.net", "WeGame"]
            if not any(s.lower() in name_lower for s in skip_words):
                return ADVICE_CAUTION, "辅助服务或插件，卸载可能导致对应的主程序部分功能失效"

    # 🟢 默认可卸载
    return ADVICE_SAFE, "普通应用程序，可随时通过控制面板卸载，不影响系统运行"


# 建议级别的显示信息
# 注意：icon 使用纯文本（不用 emoji），确保 Windows Tkinter 正确渲染颜色
ADVICE_INFO = {
    ADVICE_DANGER: {
        "label": "建议立即卸载",
        "icon": "!!",
        "color": "#c0392b",
        "bg": "#fde0e0",
        "description": "⚠ 这是已知的流氓软件/广告软件/捆绑软件，或已停止维护存在安全风险。强烈建议立即卸载！",
    },
    ADVICE_KEEP: {
        "label": "不建议卸载",
        "icon": "系统",
        "color": "#e74c3c",
        "bg": "#fdeaea",
        "description": "这是系统关键组件或硬件驱动，卸载可能导致系统不稳定、硬件异常或其他软件无法运行。",
    },
    ADVICE_CAUTION: {
        "label": "谨慎卸载",
        "icon": "谨慎",
        "color": "#f39c12",
        "bg": "#fef9e7",
        "description": "这是系统辅助工具或厂商配套软件，卸载不影响系统但会失去相应功能，请确认不再需要后再卸载。",
    },
    ADVICE_SAFE: {
        "label": "可随意卸载",
        "icon": "安全",
        "color": "#27ae60",
        "bg": "#eafaf1",
        "description": "这是普通应用程序，可以随时通过控制面板卸载，不会影响系统正常运行。如果不再使用，建议卸载以释放磁盘空间。",
    },
}


# ============================================================
# 格式化输出
# ============================================================

def format_size(size_kb):
    """格式化文件大小"""
    if not size_kb:
        return ""
    try:
        size_kb = int(size_kb)
    except (ValueError, TypeError):
        return str(size_kb)

    if size_kb < 1024:
        return f"{size_kb} KB"
    elif size_kb < 1024 * 1024:
        return f"{size_kb / 1024:.1f} MB"
    else:
        return f"{size_kb / (1024 * 1024):.2f} GB"


def format_date(date_str):
    """格式化安装日期 YYYYMMDD -> YYYY-MM-DD"""
    if not date_str:
        return ""
    date_str = str(date_str).strip()
    if len(date_str) == 8 and date_str.isdigit():
        return f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}"
    return date_str


# ============================================================
# 报告生成
# ============================================================

def generate_console_report(programs, db=None):
    """
    生成控制台格式的报告。

    Args:
        programs: 程序列表
        db: 软件描述数据库 (可选)

    Returns:
        str: 格式化文本
    """
    lines = []
    lines.append("=" * 90)
    lines.append(f"{'Windows 已安装程序报告':^80}")
    lines.append("=" * 90)
    lines.append(f"扫描时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"程序总数: {len(programs)}")
    lines.append("=" * 90)
    lines.append("")

    # 按分类分组
    categories = {}
    for prog in programs:
        name = prog.get("DisplayName", "未知")
        publisher = prog.get("Publisher", "")
        cat = classify_program(name, publisher)
        categories.setdefault(cat, []).append(prog)

    for cat in sorted(categories.keys()):
        items = categories[cat]
        lines.append(f"\n{'─' * 80}")
        lines.append(f"  【{cat}】({len(items)} 个程序)")
        lines.append(f"{'─' * 80}")

        for prog in sorted(items, key=lambda x: x.get("DisplayName", "")):
            name = prog.get("DisplayName", "未知")
            version = prog.get("DisplayVersion", "")
            publisher = prog.get("Publisher", "")
            install_date = format_date(prog.get("InstallDate", ""))
            size = format_size(prog.get("EstimatedSize"))
            arch = prog.get("Architecture", "")

            # 基本信息行
            info_parts = [name]
            if version:
                info_parts.append(f"v{version}")
            if arch:
                info_parts.append(f"[{arch}]")
            lines.append(f"\n  * {' '.join(info_parts)}")
            if publisher:
                lines.append(f"    发行商: {publisher}")
            details = []
            if install_date:
                details.append(f"安装日期: {install_date}")
            if size:
                details.append(f"大小: {size}")
            if details:
                lines.append(f"    {' | '.join(details)}")

            # 描述
            if db and name in db:
                desc = db[name]
                if isinstance(desc, dict):
                    desc = desc.get("description", "")
                if desc:
                    lines.append(f"    说明: {desc}")

    lines.append(f"\n{'=' * 90}")
    return "\n".join(lines)


def generate_csv_report(programs, filepath):
    """生成 CSV 报告"""
    fieldnames = [
        "DisplayName", "DisplayVersion", "Publisher", "InstallDate",
        "Architecture", "EstimatedSize", "Category", "Description",
        "InstallLocation", "UninstallString", "Comments",
        "HelpLink", "RegistryPath"
    ]

    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for prog in programs:
            row = {
                "DisplayName": prog.get("DisplayName", ""),
                "DisplayVersion": prog.get("DisplayVersion", ""),
                "Publisher": prog.get("Publisher", ""),
                "InstallDate": format_date(prog.get("InstallDate", "")),
                "Architecture": prog.get("Architecture", ""),
                "EstimatedSize": format_size(prog.get("EstimatedSize")),
                "Category": classify_program(
                    prog.get("DisplayName", ""),
                    prog.get("Publisher", "")),
                "Description": prog.get("_description", ""),
                "InstallLocation": prog.get("InstallLocation", ""),
                "UninstallString": prog.get("UninstallString", ""),
                "Comments": prog.get("Comments", ""),
                "HelpLink": prog.get("HelpLink", ""),
                "RegistryPath": prog.get("RegistryPath", ""),
            }
            writer.writerow(row)


def generate_json_report(programs, filepath):
    """生成 JSON 报告"""
    output = {
        "scan_time": datetime.now().isoformat(),
        "total_count": len(programs),
        "programs": []
    }
    for prog in programs:
        output["programs"].append({
            "name": prog.get("DisplayName", ""),
            "version": prog.get("DisplayVersion", ""),
            "publisher": prog.get("Publisher", ""),
            "install_date": format_date(prog.get("InstallDate", "")),
            "architecture": prog.get("Architecture", ""),
            "estimated_size": format_size(prog.get("EstimatedSize")),
            "install_location": prog.get("InstallLocation", ""),
            "category": classify_program(
                prog.get("DisplayName", ""),
                prog.get("Publisher", "")),
            "description": prog.get("_description", ""),
            "comments": prog.get("Comments", ""),
            "help_link": prog.get("HelpLink", ""),
            "uninstall_string": prog.get("UninstallString", ""),
        })

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)


def generate_html_report(programs, filepath):
    """生成 HTML 格式的可视化报告"""
    categories = {}
    for prog in programs:
        name = prog.get("DisplayName", "未知")
        publisher = prog.get("Publisher", "")
        cat = classify_program(name, publisher)
        categories.setdefault(cat, []).append(prog)

    # 统计
    total = len(programs)
    cat_counts = {k: len(v) for k, v in sorted(categories.items())}

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Windows 已安装程序报告</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: "Microsoft YaHei", "PingFang SC", sans-serif;
               background: #f0f2f5; color: #333; line-height: 1.6; }}
        .container {{ max-width: 1200px; margin: 0 auto; padding: 20px; }}
        .header {{ background: linear-gradient(135deg, #667eea, #764ba2);
                  color: white; padding: 40px; border-radius: 16px;
                  margin-bottom: 24px; }}
        .header h1 {{ font-size: 28px; margin-bottom: 8px; }}
        .header p {{ opacity: 0.9; font-size: 14px; }}
        .stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
                 gap: 16px; margin-bottom: 24px; }}
        .stat-card {{ background: white; padding: 20px; border-radius: 12px;
                     text-align: center; box-shadow: 0 2px 8px rgba(0,0,0,0.08); }}
        .stat-card .num {{ font-size: 36px; font-weight: 700; color: #667eea; }}
        .stat-card .label {{ font-size: 13px; color: #888; margin-top: 4px; }}
        .category {{ background: white; border-radius: 12px; margin-bottom: 16px;
                    box-shadow: 0 2px 8px rgba(0,0,0,0.08); overflow: hidden; }}
        .cat-header {{ background: #f8f9fc; padding: 16px 24px; border-bottom: 1px solid #eee;
                      display: flex; justify-content: space-between; align-items: center;
                      cursor: pointer; user-select: none; }}
        .cat-header:hover {{ background: #eef0f7; }}
        .cat-header h2 {{ font-size: 18px; color: #444; }}
        .cat-header .count {{ font-size: 14px; color: #667eea; font-weight: 600; }}
        .cat-body {{ padding: 0 24px; }}
        .program {{ padding: 16px 0; border-bottom: 1px solid #f0f0f0; }}
        .program:last-child {{ border-bottom: none; }}
        .program .name {{ font-size: 16px; font-weight: 600; color: #333; }}
        .program .meta {{ font-size: 13px; color: #888; margin-top: 4px; }}
        .program .meta span {{ margin-right: 16px; }}
        .program .desc {{ font-size: 14px; color: #555; margin-top: 6px;
                         background: #f8f9fc; padding: 8px 12px; border-radius: 6px;
                         border-left: 3px solid #667eea; }}
        .footer {{ text-align: center; padding: 40px; color: #aaa; font-size: 13px; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🖥️ Windows 已安装程序报告</h1>
            <p>扫描时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} |
               总计 {total} 个程序 | {len(categories)} 个分类</p>
        </div>

        <div class="stats">
            <div class="stat-card">
                <div class="num">{total}</div>
                <div class="label">已安装程序</div>
            </div>
            <div class="stat-card">
                <div class="num">{len(categories)}</div>
                <div class="label">分类</div>
            </div>
"""

    html += "</div>\n"

    for cat, items in sorted(categories.items()):
        html += f"""
        <div class="category">
            <div class="cat-header" onclick="this.nextElementSibling.style.display=
                this.nextElementSibling.style.display==='none'?'block':'none'">
                <h2>📁 {cat}</h2>
                <span class="count">{len(items)} 个</span>
            </div>
            <div class="cat-body">"""
        for prog in sorted(items, key=lambda x: x.get("DisplayName", "")):
            name = prog.get("DisplayName", "未知")
            version = prog.get("DisplayVersion", "")
            publisher = prog.get("Publisher", "")
            install_date = format_date(prog.get("InstallDate", ""))
            size = format_size(prog.get("EstimatedSize"))
            desc = prog.get("_description", "")
            arch = prog.get("Architecture", "")

            meta = []
            if version:
                meta.append(f"版本: {version}")
            if publisher:
                meta.append(f"发行商: {publisher}")
            if install_date:
                meta.append(f"安装日期: {install_date}")
            if size:
                meta.append(f"大小: {size}")
            if arch:
                meta.append(f"架构: {arch}")

            html += f"""
                <div class="program">
                    <div class="name">{name}</div>
                    <div class="meta">{' | '.join(meta) if meta else ''}</div>
                    {f'<div class="desc">{desc}</div>' if desc else ''}
                </div>"""
        html += """
            </div>
        </div>"""

    html += f"""
        <div class="footer">
            由 Windows Software Detector 生成 · {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
        </div>
    </div>

    <script>
        // 默认折叠所有分类
        document.querySelectorAll('.cat-body').forEach(el => {{
            el.style.display = 'none';
        }});
    </script>
</body>
</html>"""

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(html)


# ============================================================
# 主功能函数
# ============================================================

def run_scan(db_path=None, output_dir=None, output_formats=None):
    """
    执行完整扫描流程。

    Args:
        db_path: 软件描述数据库 JSON 文件路径
        output_dir: 报告输出目录
        output_formats: 输出格式列表 ['console', 'csv', 'json', 'html']

    Returns:
        list[dict]: 程序列表（已附加描述信息）
    """
    if output_formats is None:
        output_formats = ["console"]

    # 1. 扫描注册表
    print("[1/4] 正在扫描注册表...")
    programs = scan_registry()
    print(f"      发现 {len(programs)} 个已安装程序")

    # 2. 加载软件描述数据库
    db = {}          # {name: description_string}
    db_advice = {}   # {name: advice_string}  -- explicit advice overrides
    if db_path:
        db_path = Path(db_path)
        if db_path.exists():
            print(f"[2/4] 正在加载软件描述数据库...")
            with open(db_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            for k, v in raw.items():
                if isinstance(v, str):
                    db[k] = v
                elif isinstance(v, dict):
                    db[k] = v.get("description", str(v))
                    if "advice" in v:
                        db_advice[k] = v["advice"]
            print(f"      已加载 {len(db)} 条软件描述 (含 {len(db_advice)} 条卸载建议)")
        else:
            print(f"[2/4] 未找到软件描述数据库: {db_path}")

    # 3. 匹配描述
    print(f"[3/4] 正在进行分类和描述匹配...")
    matched = 0
    unmatched = []
    for prog in programs:
        name = prog.get("DisplayName", "")
        publisher = prog.get("Publisher", "")
        prog["_category"] = classify_program(name, publisher)

        # 尝试精确匹配
        if name in db:
            prog["_description"] = db[name]
            matched += 1
        else:
            # 尝试模糊匹配：关键词包含
            found = False
            name_lower = name.lower()
            for db_name, db_desc in db.items():
                # 用较长的数据库名字去匹配
                if len(db_name) >= 3 and db_name.lower() in name_lower:
                    prog["_description"] = db_desc
                    matched += 1
                    found = True
                    break
                # 或反过来
                if len(name) >= 5 and name_lower in db_name.lower():
                    prog["_description"] = db_desc
                    matched += 1
                    found = True
                    break
            if not found:
                unmatched.append(name)

    print(f"      描述匹配: {matched} 个 | 未匹配: {len(unmatched)} 个")

    # 3.5 计算卸载建议
    for prog in programs:
        name = prog.get("DisplayName", "")
        # 查数据库显式建议
        override = db_advice.get(name)
        if not override:
            # 模糊匹配数据库建议
            name_lower = name.lower()
            for db_name, adv in db_advice.items():
                if len(db_name) >= 3 and db_name.lower() in name_lower:
                    override = adv
                    break
        advice, reason = get_uninstall_advice(prog, db_override=override)
        prog["_advice"] = advice
        prog["_advice_reason"] = reason

    # 4. 生成报告
    print(f"[4/4] 正在生成报告...")
    if output_dir:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

    if "console" in output_formats:
        report = generate_console_report(programs, db)
        print("\n" + report)

    if output_dir:
        if "csv" in output_formats:
            csv_path = output_dir / "installed_software.csv"
            generate_csv_report(programs, csv_path)
            print(f"      CSV 报告已保存: {csv_path}")

        if "json" in output_formats:
            json_path = output_dir / "installed_software.json"
            generate_json_report(programs, json_path)
            print(f"      JSON 报告已保存: {json_path}")

        if "html" in output_formats:
            html_path = output_dir / "installed_software.html"
            generate_html_report(programs, html_path)
            print(f"      HTML 报告已保存: {html_path}")

    # 返回未匹配列表，方便后续 LLM 处理
    return programs, unmatched


# ============================================================
# 卸载操作
# ============================================================

def open_install_dir(program):
    """
    打开程序的安装目录。

    Args:
        program: 程序信息字典

    Returns:
        (success: bool, message: str)
    """
    location = program.get("InstallLocation") or ""
    if not location:
        # 尝试从 DisplayIcon 推断
        icon = program.get("DisplayIcon") or ""
        if icon:
            location = os.path.dirname(icon.strip('"'))

    if not location:
        return False, "未找到安装位置信息"

    location = os.path.normpath(location.strip('"'))
    if not os.path.exists(location):
        return False, f"安装目录不存在:\n{location}"

    os.startfile(location)
    return True, f"已打开: {location}"


def execute_uninstall(program):
    """
    执行程序的卸载命令。
    解析 UninstallString 或 QuietUninstallString 并启动卸载进程。

    Args:
        program: 程序信息字典

    Returns:
        (success: bool, message: str)
    """
    name = program.get("DisplayName", "未知程序")
    uninstall_str = (program.get("UninstallString") or
                     program.get("QuietUninstallString") or "")

    if not uninstall_str:
        # 尝试从注册表重新读取
        reg_path = program.get("RegistryPath", "")
        if reg_path:
            try:
                hive_map = {
                    "HKEY_LOCAL_MACHINE": winreg.HKEY_LOCAL_MACHINE,
                    "HKEY_CURRENT_USER": winreg.HKEY_CURRENT_USER,
                }
                parts = reg_path.split("\\", 1)
                if len(parts) == 2 and parts[0] in hive_map:
                    hive = hive_map[parts[0]]
                    with winreg.OpenKey(hive, parts[1]) as key:
                        uninstall_str = safe_get_value(key, "UninstallString") or ""
            except Exception:
                pass

    if not uninstall_str:
        # MSI 产品：尝试用产品代码卸载
        parent_key = program.get("ParentKeyName") or ""
        if parent_key and parent_key.startswith("{"):
            uninstall_str = f'MsiExec.exe /X{parent_key}'

    if not uninstall_str:
        return False, (
            f"无法获取 {name} 的卸载命令。\n\n"
            f"请通过控制面板 → 程序和功能 手动卸载。"
        )

    # 清理命令字符串
    cmd = uninstall_str.strip().strip('"').strip()

    # 处理 MSI 安装命令转卸载
    # MsiExec.exe /I{GUID} → MsiExec.exe /X{GUID}
    cmd_lower = cmd.lower()
    if "msiexec.exe" in cmd_lower and " /i{" in cmd_lower:
        cmd = cmd.replace(" /I{", " /X{").replace(" /i{", " /X{")

    try:
        # 不等待，不阻塞 GUI
        subprocess.Popen(cmd, shell=True,
                         stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        return True, f"已启动卸载程序: {name}"
    except Exception as e:
        return False, f"启动卸载失败: {e}"


def uninstall_via_control_panel(program):
    """
    通过控制面板"程序和功能"卸载（适用于无 UninstallString 的程序）。
    打开 appwiz.cpl。
    """
    subprocess.Popen("control appwiz.cpl", shell=True)
    return True, "已打开控制面板 → 程序和功能，请在列表中找到该程序手动卸载。"


if __name__ == "__main__":
    # 直接运行此文件时的测试
    print("正在扫描 Windows 已安装程序...\n")
    progs, unmatched = run_scan(
        db_path=Path(__file__).parent / "software_db.json",
        output_dir=Path(__file__).parent / "output",
        output_formats=["console", "csv", "json", "html"]
    )

    if unmatched:
        print(f"\n未匹配描述的程序 ({len(unmatched)} 个):")
        for name in unmatched[:20]:
            print(f"  - {name}")
        if len(unmatched) > 20:
            print(f"  ... 及其他 {len(unmatched) - 20} 个")
