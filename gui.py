"""
Windows 已安装程序检测 — GUI 面板
==============================
基于 Tkinter 的图形界面，纯标准库，零额外依赖。

用法:
    python gui.py              # 直接启动
    python run.py --gui        # 通过 run.py 启动
"""

import sys
import os
import io
import json
import csv
import threading
import time
from pathlib import Path

# 修复 Windows 控制台编码（保护：避免重复包裹或非控制台环境出错）
if sys.platform == "win32":
    try:
        if hasattr(sys.stdout, 'buffer') and not isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        if hasattr(sys.stderr, 'buffer') and not isinstance(sys.stderr, io.TextIOWrapper):
            sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
    except Exception:
        pass

# 确保能找到同目录模块
sys.path.insert(0, str(Path(__file__).parent))

# PyInstaller 打包后的资源路径
if getattr(sys, 'frozen', False):
    _BASE_DIR = Path(sys._MEIPASS)
else:
    _BASE_DIR = Path(__file__).parent

import tkinter as tk
from tkinter import ttk, messagebox
from software_detector import (
    scan_registry, classify_program, format_size, format_date,
    generate_csv_report, generate_json_report, generate_html_report,
    get_uninstall_advice, ADVICE_INFO,
    ADVICE_DANGER, ADVICE_KEEP, ADVICE_CAUTION, ADVICE_SAFE,
    execute_uninstall, open_install_dir, uninstall_via_control_panel,
)


class SoftwareDetectorGUI:
    """主 GUI 应用"""

    def __init__(self, root):
        self.root = root
        self.root.title("Windows 已安装程序检测")
        self.root.geometry("1400x900")
        self.root.minsize(1100, 700)

        # 数据
        self.programs = []          # 全部程序
        self.filtered = []          # 过滤后的程序
        self.db = {}                # 描述数据库
        self.selected_program = None

        # 加载描述数据库
        self._load_db()

        # 设置图标（如果有的话）
        self._setup_icon()

        # 构建界面
        self._build_ui()

        # 绑定事件
        self._bind_events()

        # 异步扫描
        self.root.after(200, self._start_scan)

    # ============================================================
    # 数据加载
    # ============================================================

    def _load_db(self):
        """加载软件描述数据库"""
        self.db_advice = {}
        db_path = _BASE_DIR / "software_db.json"
        if db_path.exists():
            try:
                with open(db_path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                for k, v in raw.items():
                    if isinstance(v, str):
                        self.db[k] = v
                    elif isinstance(v, dict):
                        self.db[k] = v.get("description", str(v))
                        if "advice" in v:
                            self.db_advice[k] = v["advice"]
            except Exception:
                pass

    def _setup_icon(self):
        """设置窗口图标"""
        try:
            # 尝试设置应用 ID（Windows 任务栏）
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "zijian.software.detector")
        except Exception:
            pass

    # ============================================================
    # UI 构建
    # ============================================================

    def _build_ui(self):
        """构建完整界面"""
        self.root.configure(bg="#f0f2f5")

        # 顶部标题栏
        self._build_titlebar()

        # 统计信息栏
        self._build_stats_bar()

        # 工具栏（搜索 + 筛选）
        self._build_toolbar()

        # 主内容区（左右分栏）
        self._build_main_area()

        # 底部操作栏
        self._build_bottombar()

        # 状态栏
        self._build_statusbar()

    def _build_titlebar(self):
        """顶部标题栏"""
        title_frame = tk.Frame(self.root, bg="#667eea", height=64)
        title_frame.pack(fill=tk.X)
        title_frame.pack_propagate(False)

        inner = tk.Frame(title_frame, bg="#667eea")
        inner.pack(fill=tk.BOTH, expand=True, padx=20)

        tk.Label(
            inner, text="🖥", font=("Segoe UI", 28),
            bg="#667eea", fg="white"
        ).pack(side=tk.LEFT, padx=(0, 12))

        tk.Label(
            inner, text="Windows 已安装程序检测",
            font=("Microsoft YaHei", 22, "bold"),
            bg="#667eea", fg="white"
        ).pack(side=tk.LEFT)

        tk.Label(
            inner, text="V0.2", font=("Microsoft YaHei", 14),
            bg="#667eea", fg="#c0c8ff"
        ).pack(side=tk.LEFT, padx=(10, 0))

        self.scan_indicator = tk.Label(
            inner, text="● 扫描中...", font=("Microsoft YaHei", 13),
            bg="#667eea", fg="#a0ffa0"
        )
        self.scan_indicator.pack(side=tk.RIGHT)

    def _build_stats_bar(self):
        """统计栏"""
        self.stats_frame = tk.Frame(self.root, bg="white", height=46)
        self.stats_frame.pack(fill=tk.X, padx=0, pady=(0, 0))
        self.stats_frame.pack_propagate(False)

        inner = tk.Frame(self.stats_frame, bg="white")
        inner.pack(fill=tk.BOTH, expand=True, padx=20, pady=4)

        self.lbl_total = tk.Label(
            inner, text="共 0 个程序", font=("Microsoft YaHei", 14),
            bg="white", fg="#333"
        )
        self.lbl_total.pack(side=tk.LEFT, padx=(0, 16))

        ttk.Separator(inner, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=4, pady=2)

        self.lbl_danger = tk.Label(
            inner, text="● 流氓软件: 0", font=("Microsoft YaHei", 14, "bold"),
            bg="white", fg="#c0392b"
        )
        self.lbl_danger.pack(side=tk.LEFT, padx=(10, 14))

        self.lbl_safe = tk.Label(
            inner, text="● 可卸载: 0", font=("Microsoft YaHei", 14, "bold"),
            bg="white", fg="#27ae60"
        )
        self.lbl_safe.pack(side=tk.LEFT, padx=(0, 14))

        self.lbl_caution = tk.Label(
            inner, text="● 谨慎: 0", font=("Microsoft YaHei", 14),
            bg="white", fg="#f39c12"
        )
        self.lbl_caution.pack(side=tk.LEFT, padx=(0, 14))

        self.lbl_keep = tk.Label(
            inner, text="● 系统组件: 0", font=("Microsoft YaHei", 14),
            bg="white", fg="#e74c3c"
        )
        self.lbl_keep.pack(side=tk.LEFT, padx=(0, 14))

        self.lbl_size = tk.Label(
            inner, text="", font=("Microsoft YaHei", 10),
            bg="white", fg="#888"
        )
        self.lbl_size.pack(side=tk.RIGHT)

    def _build_toolbar(self):
        """搜索和筛选工具栏"""
        toolbar = tk.Frame(self.root, bg="white")
        toolbar.pack(fill=tk.X, padx=0, pady=(1, 0))

        inner = tk.Frame(toolbar, bg="white")
        inner.pack(fill=tk.X, padx=20, pady=12)

        # === 左侧：分类 + 建议筛选 ===
        left_group = tk.Frame(inner, bg="white")
        left_group.pack(side=tk.LEFT)

        tk.Label(left_group, text="分类", font=("Microsoft YaHei", 20),
                 bg="white", fg="#333").pack(side=tk.LEFT, padx=(0, 6))
        self.category_var = tk.StringVar(value="全部")
        self.category_combo = ttk.Combobox(
            left_group, textvariable=self.category_var,
            values=["全部"], state="readonly",
            font=("Microsoft YaHei", 20), width=12,
        )
        self.category_combo.pack(side=tk.LEFT, padx=(0, 20))
        self.category_combo.bind("<<ComboboxSelected>>", lambda e: self._on_search())

        tk.Label(left_group, text="建议", font=("Microsoft YaHei", 20),
                 bg="white", fg="#333").pack(side=tk.LEFT, padx=(0, 6))
        self.advice_var = tk.StringVar(value="⛔ 建议立即卸载")
        self.advice_combo = ttk.Combobox(
            left_group, textvariable=self.advice_var,
            values=["全部", "⛔ 建议立即卸载", "● 可卸载", "● 谨慎卸载", "● 系统组件"],
            state="readonly", font=("Microsoft YaHei", 20), width=16,
        )
        self.advice_combo.pack(side=tk.LEFT)
        self.advice_combo.bind("<<ComboboxSelected>>", lambda e: self._on_search())

        # === 右侧：搜索框 ===
        right_group = tk.Frame(inner, bg="white")
        right_group.pack(side=tk.RIGHT)

        # 搜索框容器（用于放置输入框 + 清空按钮）
        search_container = tk.Frame(right_group, bg="#f5f6f8", highlightthickness=0)
        search_container.pack(side=tk.RIGHT)

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self._on_search())
        self.search_entry = tk.Entry(
            search_container, textvariable=self.search_var,
            font=("Microsoft YaHei", 16),
            relief=tk.FLAT, bg="#f5f6f8", fg="#333",
            insertbackground="#667eea", width=24, bd=0,
        )
        self.search_entry.pack(side=tk.LEFT, ipady=8, padx=(12, 0))
        self._search_placeholder = "搜索程序名、发行商..."
        self.search_entry.insert(0, self._search_placeholder)
        self.search_entry.config(fg="#aaa")
        self.search_entry.bind("<FocusIn>", self._on_search_focus_in)
        self.search_entry.bind("<FocusOut>", self._on_search_focus_out)

        # 清空按钮 ✕
        self.btn_clear = tk.Label(
            search_container, text="✕", font=("Microsoft YaHei", 14),
            bg="#f5f6f8", fg="#aaa", cursor="hand2", padx=8,
        )
        self.btn_clear.pack(side=tk.RIGHT, ipady=2)
        self.btn_clear.bind("<Button-1>", self._on_clear_search)
        self.btn_clear.bind("<Enter>", lambda e: self.btn_clear.config(fg="#e74c3c"))
        self.btn_clear.bind("<Leave>", lambda e: self.btn_clear.config(fg="#aaa"))

    def _build_main_area(self):
        """主内容区 - 左右分栏"""
        self.paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        self.paned.pack(fill=tk.BOTH, expand=True, padx=0, pady=(1, 0))

        # 左侧：程序列表
        self._build_list_panel()

        # 右侧：详情面板
        self._build_detail_panel()

        self.paned.add(self.list_frame, weight=3)
        self.paned.add(self.detail_frame, weight=2)

    def _build_list_panel(self):
        """左侧程序列表"""
        self.list_frame = tk.Frame(self.root, bg="white")

        # Treeview + 滚动条
        tree_container = tk.Frame(self.list_frame, bg="white")
        tree_container.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        columns = ("advice", "name", "version", "publisher", "category")
        self.tree = ttk.Treeview(
            tree_container, columns=columns, show="headings",
            selectmode="browse",
        )

        # 列配置
        self.tree.heading("advice", text="建议",
                          command=lambda: self._sort_by("advice"))
        self.tree.heading("name", text="程序名称",
                          command=lambda: self._sort_by("name"))
        self.tree.heading("version", text="版本",
                          command=lambda: self._sort_by("version"))
        self.tree.heading("publisher", text="发行商",
                          command=lambda: self._sort_by("publisher"))
        self.tree.heading("category", text="分类",
                          command=lambda: self._sort_by("category"))

        self.tree.column("advice", width=70, minwidth=60, anchor=tk.CENTER)
        self.tree.column("name", width=240, minwidth=120)
        self.tree.column("version", width=75, minwidth=60, anchor=tk.CENTER)
        self.tree.column("publisher", width=150, minwidth=80)
        self.tree.column("category", width=85, minwidth=70, anchor=tk.CENTER)

        # 样式
        style = ttk.Style()
        style.configure("Treeview",
                        font=("Microsoft YaHei", 14),
                        rowheight=42,
                        background="white",
                        fieldbackground="white",
                        )
        style.configure("Treeview.Heading",
                        font=("Microsoft YaHei", 13, "bold"),
                        background="#f8f9fc",
                        relief=tk.FLAT,
                        )
        style.map("Treeview",
                  background=[("selected", "#667eea")],
                  foreground=[("selected", "white")],
                  )
        # 行颜色（按建议级别）
        self.tree.tag_configure("danger", background="#fde0e0")
        self.tree.tag_configure("keep", background="#fdeaea")
        self.tree.tag_configure("caution", background="#fef9e7")
        self.tree.tag_configure("safe", background="#eafaf1")

        # 滚动条
        vsb = ttk.Scrollbar(tree_container, orient=tk.VERTICAL,
                            command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)

        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        # 进度条（扫描中显示）
        self.progress = ttk.Progressbar(
            self.list_frame, mode="indeterminate", length=100)
        # 初始隐藏

    def _build_detail_panel(self):
        """右侧详情面板"""
        self.detail_frame = tk.Frame(self.root, bg="white")
        # 在构建时创建 detail_content，稍后在 _update_detail 中使用
        self._build_detail_content()

    def _build_detail_content(self):
        """构建详情内容区域（独立方法，便于重建）"""
        # 清除旧控件
        for w in self.detail_frame.winfo_children():
            w.destroy()

        # 头部
        header = tk.Frame(self.detail_frame, bg="white")
        header.pack(fill=tk.X, padx=16, pady=(16, 8))

        tk.Label(
            header, text="📋 程序详情", font=("Microsoft YaHei", 18, "bold"),
            bg="white", fg="#333"
        ).pack(side=tk.LEFT)

        # === 卸载建议卡片（醒目提示）===
        self.advice_card = tk.Frame(self.detail_frame, bg="#eafaf1",
                                     bd=0, highlightthickness=1,
                                     highlightcolor="#d5d8dc")
        self.advice_card.pack(fill=tk.X, padx=16, pady=(4, 10))

        self.advice_card_icon = tk.Label(
            self.advice_card, text="🟢", font=("Segoe UI", 32),
            bg="#eafaf1"
        )
        self.advice_card_icon.pack(side=tk.LEFT, padx=(18, 14), pady=16)

        advice_text_frame = tk.Frame(self.advice_card, bg="#eafaf1")
        advice_text_frame.pack(side=tk.LEFT, fill=tk.X, expand=True, pady=12)

        self.advice_card_title = tk.Label(
            advice_text_frame, text="可随意卸载",
            font=("Microsoft YaHei", 20, "bold"),
            bg="#eafaf1", fg="#27ae60", justify=tk.LEFT,
        )
        self.advice_card_title.pack(anchor=tk.W)

        self.advice_card_reason = tk.Label(
            advice_text_frame, text="选择左侧程序查看详情",
            font=("Microsoft YaHei", 13),
            bg="#eafaf1", fg="#666", wraplength=280, justify=tk.LEFT,
        )
        self.advice_card_reason.pack(anchor=tk.W, pady=(4, 0))

        # 描述框
        desc_frame = tk.Frame(self.detail_frame, bg="#f0f4ff",
                              highlightthickness=1, highlightcolor="#d5d8dc")
        desc_frame.pack(fill=tk.X, padx=16, pady=(0, 12))

        self.desc_label = tk.Label(
            desc_frame, text="选择左侧程序查看详情",
            font=("Microsoft YaHei", 16),
            bg="#f0f4ff", fg="#333",
            wraplength=350, justify=tk.LEFT,
            padx=14, pady=14,
        )
        self.desc_label.pack(fill=tk.X)

        # 详情字段
        fields_frame = tk.Frame(self.detail_frame, bg="white")
        fields_frame.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 8))

        self.detail_fields = {}
        field_labels = [
            ("name", "名称"),
            ("version", "版本"),
            ("publisher", "发行商"),
            ("architecture", "架构"),
            ("install_date", "安装日期"),
            ("size", "占用空间"),
            ("category", "分类"),
            ("install_location", "安装位置"),
            ("help_link", "帮助链接"),
            ("registry_path", "注册表路径"),
        ]

        for key, label in field_labels:
            row = tk.Frame(fields_frame, bg="white")
            row.pack(fill=tk.X, pady=3)

            tk.Label(
                row, text=label + "：", font=("Microsoft YaHei", 13, "bold"),
                bg="white", fg="#555", width=10, anchor=tk.W,
            ).pack(side=tk.LEFT)

            value_label = tk.Label(
                row, text="", font=("Microsoft YaHei", 13),
                bg="white", fg="#333", anchor=tk.W,
                wraplength=300, justify=tk.LEFT,
            )
            value_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

            self.detail_fields[key] = value_label

    def _build_bottombar(self):
        """底部操作区：用户指引 + 按钮"""
        bar = tk.Frame(self.root, bg="white")
        bar.pack(fill=tk.X, padx=0, pady=(1, 0))

        # === 操作指引（大字）===
        guide_frame = tk.Frame(bar, bg="#fef9e7", highlightthickness=1, highlightcolor="#f0d060")
        guide_frame.pack(fill=tk.X, padx=0, pady=0)

        guide_inner = tk.Frame(guide_frame, bg="#fef9e7")
        guide_inner.pack(fill=tk.X, padx=20, pady=10)

        tk.Label(
            guide_inner, text="💡 操作提示", font=("Microsoft YaHei", 15, "bold"),
            bg="#fef9e7", fg="#856404"
        ).pack(anchor=tk.W)

        tips = [
            "🖱 右键点击列表中的程序 → 选择「卸载」即可打开系统卸载程序",
            "深红底色 = 流氓软件 → 建议立即卸载！",
            "绿色底色 = 普通程序 → 不用的可以卸载",
            "红色底色 = 系统组件 → 不要卸载！",
        ]
        for tip in tips:
            tk.Label(
                guide_inner, text=tip, font=("Microsoft YaHei", 13),
                bg="#fef9e7", fg="#664d03", anchor=tk.W, justify=tk.LEFT,
            ).pack(anchor=tk.W, pady=2)

        # === 按钮栏 ===
        btn_frame = tk.Frame(bar, bg="white")
        btn_frame.pack(fill=tk.X, padx=0, pady=0)

        btn_inner = tk.Frame(btn_frame, bg="white")
        btn_inner.pack(fill=tk.X, padx=20, pady=10)

        btn_style = {
            "font": ("Microsoft YaHei", 14),
            "relief": tk.FLAT,
            "padx": 20,
            "pady": 10,
            "cursor": "hand2",
        }

        self.btn_scan = tk.Button(
            btn_inner, text="🔄 重新扫描", command=self._start_scan,
            bg="#667eea", fg="white", activebackground="#5a6fd6",
            activeforeground="white", **btn_style,
        )
        self.btn_scan.pack(side=tk.LEFT, padx=(0, 8))

        tk.Button(
            btn_inner, text="🌐 导出报告", command=lambda: self._export("html"),
            bg="#f0f2f5", fg="#333", activebackground="#e0e3e8",
            **btn_style,
        ).pack(side=tk.LEFT, padx=(0, 8))

        self.btn_save_unknown = tk.Button(
            btn_inner, text="🏷 未识别列表", command=self._export_unknown,
            bg="#fff3cd", fg="#856404", activebackground="#ffe69c",
            **btn_style,
        )
        self.btn_save_unknown.pack(side=tk.LEFT, padx=(0, 8))

        # 右侧：打开控制面板卸载
        tk.Button(
            btn_inner, text="⚙ 控制面板卸载", command=self._open_control_panel,
            bg="#e8e8e8", fg="#333", activebackground="#d5d5d5",
            **btn_style,
        ).pack(side=tk.RIGHT)

    def _build_statusbar(self):
        """底部状态栏 + 版权信息"""
        footer = tk.Frame(self.root, bg="#f8f9fc", height=36)
        footer.pack(fill=tk.X, side=tk.BOTTOM)
        footer.pack_propagate(False)

        self.statusbar = tk.Label(
            footer, text="就绪",
            font=("Microsoft YaHei", 10), bg="#f8f9fc", fg="#999",
            anchor=tk.W, padx=16, pady=4,
        )
        self.statusbar.pack(side=tk.LEFT)

        tk.Label(
            footer, text="Windows 已安装程序检测工具  V0.2",
            font=("Microsoft YaHei", 14), bg="#f8f9fc", fg="#888",
            pady=4,
        ).pack(side=tk.LEFT, expand=True)

    # ============================================================
    # 事件绑定
    # ============================================================

    def _bind_events(self):
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Double-1>", self._on_tree_double_click)
        # 右键菜单
        if sys.platform == "win32":
            self.tree.bind("<Button-3>", self._on_right_click)
        else:
            self.tree.bind("<Button-2>", self._on_right_click)
        # 键盘
        self.root.bind("<Control-f>", lambda e: self.search_entry.focus_set())
        self.root.bind("<Control-r>", lambda e: self._start_scan())
        self.root.bind("<Control-c>", lambda e: self._copy_selected())
        self.root.bind("<Delete>", lambda e: self._uninstall_selected())

    # ============================================================
    # 搜索相关
    # ============================================================

    def _on_clear_search(self, event=None):
        """清空搜索框"""
        self.search_var.set("")
        self.search_entry.focus_set()

    def _on_search_focus_in(self, event):
        if self.search_entry.get() == self._search_placeholder:
            self.search_entry.delete(0, tk.END)
            self.search_entry.config(fg="#333")

    def _on_search_focus_out(self, event):
        if not self.search_entry.get():
            self.search_entry.insert(0, self._search_placeholder)
            self.search_entry.config(fg="#aaa")

    def _on_search(self):
        """应用过滤条件"""
        query = self.search_var.get().lower().strip()
        if query == self._search_placeholder.lower():
            query = ""

        cat_filter = self.category_var.get()
        advice_filter = self.advice_var.get()

        self.filtered = []
        for prog in self.programs:
            name = (prog.get("DisplayName") or "").lower()
            publisher = (prog.get("Publisher") or "").lower()

            # 搜索过滤
            if query and query not in name and query not in publisher:
                continue

            # 分类过滤
            if cat_filter != "全部":
                if prog.get("_category", "") != cat_filter:
                    continue

            # 建议级别过滤
            if advice_filter != "全部":
                advice_map = {
                    "⛔ 建议立即卸载": ADVICE_DANGER,
                    "● 可卸载": ADVICE_SAFE,
                    "● 谨慎卸载": ADVICE_CAUTION,
                    "● 系统组件": ADVICE_KEEP,
                }
                target = advice_map.get(advice_filter)
                if target and prog.get("_advice") != target:
                    continue

            self.filtered.append(prog)

        self._refresh_tree()
        self._update_stats()

    # ============================================================
    # 扫描逻辑
    # ============================================================

    def _start_scan(self):
        """启动异步扫描"""
        self._set_status("正在扫描注册表...", "scanning")
        self.btn_scan.config(state=tk.DISABLED, text="⏳ 扫描中...")
        self.progress.pack(fill=tk.X, padx=2, pady=(0, 2))
        self.progress.start(10)

        def scan_thread():
            try:
                self._set_status("正在扫描注册表...", "scanning")
                programs = scan_registry()
                self._set_status(f"发现 {len(programs)} 个程序，正在匹配描述...", "scanning")

                # 分类 + 描述匹配 + 卸载建议
                matched = 0
                for prog in programs:
                    name = prog.get("DisplayName", "")
                    publisher = prog.get("Publisher", "")
                    prog["_category"] = classify_program(name, publisher)

                    # 精确匹配（描述和advice）
                    if name in self.db:
                        prog["_description"] = self.db[name]
                        if name in self.db_advice:
                            prog["_db_advice"] = self.db_advice[name]
                        matched += 1
                    else:
                        # 模糊匹配
                        name_lower = name.lower()
                        for db_name, db_desc in self.db.items():
                            if len(db_name) >= 3 and db_name.lower() in name_lower:
                                prog["_description"] = db_desc
                                if db_name in self.db_advice:
                                    prog["_db_advice"] = self.db_advice[db_name]
                                matched += 1
                                break

                    # 计算卸载建议
                    advice, reason = get_uninstall_advice(
                        prog, db_override=prog.get("_db_advice"))
                    prog["_advice"] = advice
                    prog["_advice_reason"] = reason

                self.programs = programs
                self.filtered = list(programs)

                # 更新分类列表
                categories = set(p.get("_category", "其他") for p in programs)
                cat_list = ["全部"] + sorted(categories)
                self.category_combo["values"] = cat_list

                # 回到主线程更新 UI
                self.root.after(0, lambda: self._on_scan_complete(matched))

            except Exception as e:
                self.root.after(0, lambda: self._on_scan_error(str(e)))

        threading.Thread(target=scan_thread, daemon=True).start()

    def _on_scan_complete(self, matched_count):
        """扫描完成回调"""
        self.progress.stop()
        self.progress.pack_forget()
        self.btn_scan.config(state=tk.NORMAL, text="🔄 重新扫描")
        self.scan_indicator.config(text="● 就绪", fg="#a0ffa0")

        self._refresh_tree()
        self._update_stats()
        self._set_status(
            f"扫描完成: {len(self.programs)} 个程序, "
            f"{matched_count} 个已描述, "
            f"{len(self.programs) - matched_count} 个未识别"
        )

        # 选择第一个
        if self.filtered:
            first = self.tree.get_children()[0] if self.tree.get_children() else None
            if first:
                self.tree.selection_set(first)
                self.tree.focus(first)
                self._on_tree_select(None)

    def _on_scan_error(self, error_msg):
        """扫描出错回调"""
        self.progress.stop()
        self.progress.pack_forget()
        self.btn_scan.config(state=tk.NORMAL, text="🔄 重新扫描")
        self.scan_indicator.config(text="● 出错", fg="#ff6b6b")
        self._set_status(f"扫描失败: {error_msg}")
        messagebox.showerror("扫描错误", f"扫描注册表时出错:\n\n{error_msg}")

    # ============================================================
    # Treeview 刷新
    # ============================================================

    def _refresh_tree(self):
        """刷新 Treeview"""
        # 清空
        for item in self.tree.get_children():
            self.tree.delete(item)

        # 填充
        for i, prog in enumerate(self.filtered):
            name = prog.get("DisplayName", "未知")
            version = prog.get("DisplayVersion", "")
            publisher = prog.get("Publisher", "")
            category = prog.get("_category", "其他")
            advice = prog.get("_advice", ADVICE_SAFE)
            advice_icon = ADVICE_INFO[advice]["icon"]

            tag = advice
            self.tree.insert("", tk.END, iid=str(i), values=(
                advice_icon, name, version, publisher, category
            ), tags=(tag,))

    def _update_stats(self):
        """更新统计信息"""
        total = len(self.programs)
        danger_count = sum(1 for p in self.programs if p.get("_advice") == ADVICE_DANGER)
        safe_count = sum(1 for p in self.programs if p.get("_advice") == ADVICE_SAFE)
        caution_count = sum(1 for p in self.programs if p.get("_advice") == ADVICE_CAUTION)
        keep_count = sum(1 for p in self.programs if p.get("_advice") == ADVICE_KEEP)

        self.lbl_total.config(text=f"共 {total} 个程序")
        self.lbl_danger.config(text=f"● 流氓软件: {danger_count}")
        self.lbl_safe.config(text=f"● 可卸载: {safe_count}")
        self.lbl_caution.config(text=f"● 谨慎: {caution_count}")
        self.lbl_keep.config(text=f"● 系统组件: {keep_count}")

        # 总大小
        total_kb = 0
        for p in self.programs:
            size = p.get("EstimatedSize")
            if size:
                try:
                    total_kb += int(size)
                except (ValueError, TypeError):
                    pass
        self.lbl_size.config(text=format_size(total_kb) if total_kb else "")

    # ============================================================
    # 详情面板
    # ============================================================

    def _on_tree_select(self, event):
        """选中 Treeview 行时更新详情"""
        sel = self.tree.selection()
        if not sel:
            return

        idx = int(sel[0])
        if idx >= len(self.filtered):
            return

        prog = self.filtered[idx]
        self.selected_program = prog

        # === 更新卸载建议卡片 ===
        advice = prog.get("_advice", ADVICE_SAFE)
        reason = prog.get("_advice_reason", "")
        info = ADVICE_INFO[advice]
        card_color = info["color"]
        card_bg = info["bg"]

        self.advice_card.configure(bg=card_bg)
        # 用 ● 字符 + 颜色画出彩色圆圈（Tkinter Windows 下 emoji 渲染不可靠）
        self.advice_card_icon.configure(text="●", fg=card_color, bg=card_bg)
        # 标题大字
        self.advice_card_title.configure(
            text=info["label"], bg=card_bg, fg=card_color)
        self.advice_card_reason.configure(
            text=reason, bg=card_bg)
        for child in self.advice_card.winfo_children():
            if isinstance(child, tk.Frame):
                child.configure(bg=card_bg)

        # 描述
        desc = prog.get("_description") or prog.get("Comments") or "暂无说明"
        self.desc_label.config(text=desc)

        # 字段
        fields = {
            "name": prog.get("DisplayName", "未知"),
            "version": prog.get("DisplayVersion", ""),
            "publisher": prog.get("Publisher", ""),
            "architecture": prog.get("Architecture", ""),
            "install_date": format_date(prog.get("InstallDate", "")),
            "size": format_size(prog.get("EstimatedSize")),
            "category": prog.get("_category", "其他"),
            "install_location": prog.get("InstallLocation", ""),
            "help_link": prog.get("HelpLink", ""),
            "registry_path": prog.get("RegistryPath", ""),
        }

        for key, label in self.detail_fields.items():
            val = fields.get(key, "")
            label.config(text=val if val else "—")

    def _on_tree_double_click(self, event):
        """双击复制程序名"""
        self._copy_selected()

    def _copy_selected(self):
        """复制选中程序名到剪贴板"""
        if not self.selected_program:
            return
        name = self.selected_program.get("DisplayName", "")
        if name:
            self.root.clipboard_clear()
            self.root.clipboard_append(name)
            self._set_status(f"已复制: {name}")

    def _on_right_click(self, event):
        """右键菜单"""
        # 先选中点击的行
        item = self.tree.identify_row(event.y)
        if item:
            self.tree.selection_set(item)
            self.tree.focus(item)
            self._on_tree_select(None)

        if not self.selected_program:
            return

        menu = tk.Menu(self.root, tearoff=0, font=("Microsoft YaHei", 14))

        prog = self.selected_program
        name = prog.get("DisplayName", "未知")[:30]
        advice = prog.get("_advice", ADVICE_SAFE)

        # 标题
        menu.add_command(
            label=f"📋 {name}",
            state=tk.DISABLED,
        )
        menu.add_separator()

        # 卸载
        menu.add_command(
            label="🗑  卸载此程序",
            command=self._uninstall_selected,
        )

        # 打开安装目录
        install_loc = prog.get("InstallLocation", "")
        if install_loc:
            menu.add_command(
                label="📂 打开安装目录",
                command=self._open_install_dir,
            )

        # 在控制面板中查找
        menu.add_command(
            label="⚙ 在控制面板中查找",
            command=self._open_control_panel,
        )

        menu.add_separator()

        # 复制
        menu.add_command(
            label="📋 复制程序名",
            command=self._copy_selected,
        )

        # 导出信息
        menu.add_command(
            label="📝 复制完整信息",
            command=self._copy_full_info,
        )

        # 危险提示
        if advice == ADVICE_DANGER:
            menu.add_separator()
            menu.add_command(
                label="⚠ 这是流氓软件，强烈建议卸载！",
                foreground="#c0392b",
                state=tk.DISABLED,
            )
        elif advice == ADVICE_KEEP:
            menu.add_separator()
            menu.add_command(
                label="⚠ 这是系统组件，不建议卸载！",
                foreground="#e74c3c",
                state=tk.DISABLED,
            )

        menu.post(event.x_root, event.y_root)

    def _uninstall_selected(self):
        """卸载选中程序"""
        if not self.selected_program:
            return

        prog = self.selected_program
        name = prog.get("DisplayName", "未知程序")
        advice = prog.get("_advice", ADVICE_SAFE)

        # 警告提示
        if advice == ADVICE_KEEP:
            extra = "\n\n⚠ 警告：这是系统组件/驱动，卸载可能导致系统不稳定或某些程序无法运行！\n确定要继续吗？"
        elif advice == ADVICE_DANGER:
            extra = "\n\n⛔ 这是已知流氓软件/广告软件，强烈建议立即卸载！\n确定要卸载吗？"
        else:
            extra = ""

        ok = messagebox.askyesno(
            "确认卸载",
            f"即将卸载：\n\n{name}{extra}\n\n系统将启动该程序的官方卸载程序。\n是否继续？",
            icon="warning" if advice in [ADVICE_KEEP, ADVICE_DANGER] else "question",
        )
        if not ok:
            return

        # 执行卸载
        self._set_status(f"正在启动卸载: {name}...")
        success, msg = execute_uninstall(prog)

        if success:
            self._set_status(f"已启动卸载: {msg}")
            messagebox.showinfo("卸载", f"{msg}\n\n请按照卸载程序的提示完成操作。\n\n完成后建议点击「🔄 重新扫描」刷新列表。")
        else:
            # 尝试控制面板
            ok2 = messagebox.askyesno(
                "卸载失败",
                f"{msg}\n\n是否打开控制面板「程序和功能」手动卸载？"
            )
            if ok2:
                self._open_control_panel()

    def _open_install_dir(self):
        """打开选中程序的安装目录"""
        if not self.selected_program:
            return
        success, msg = open_install_dir(self.selected_program)
        if success:
            self._set_status(msg)
        else:
            messagebox.showwarning("无法打开", msg)

    def _open_control_panel(self):
        """打开控制面板"""
        import subprocess
        subprocess.Popen("control appwiz.cpl", shell=True)
        self._set_status("已打开控制面板 → 程序和功能")

    def _copy_full_info(self):
        """复制程序完整信息到剪贴板"""
        if not self.selected_program:
            return
        prog = self.selected_program
        info = prog.get("_advice_reason", "")
        lines = [
            f"名称: {prog.get('DisplayName', '未知')}",
            f"版本: {prog.get('DisplayVersion', '')}",
            f"发行商: {prog.get('Publisher', '')}",
            f"架构: {prog.get('Architecture', '')}",
            f"安装日期: {format_date(prog.get('InstallDate', ''))}",
            f"大小: {format_size(prog.get('EstimatedSize'))}",
            f"分类: {prog.get('_category', '其他')}",
            f"描述: {prog.get('_description', '无')}",
            f"建议: {ADVICE_INFO.get(prog.get('_advice', ADVICE_SAFE), {}).get('label', '')}",
            f"原因: {info}",
            f"安装位置: {prog.get('InstallLocation', '')}",
            f"卸载命令: {prog.get('UninstallString', '')}",
        ]
        text = "\n".join(lines)
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self._set_status("已复制完整信息到剪贴板")

    # ============================================================
    # 排序
    # ============================================================

    def _sort_by(self, column):
        """点击列头排序"""
        col_map = {
            "advice": "_advice",
            "name": "DisplayName",
            "version": "DisplayVersion",
            "publisher": "Publisher",
            "category": "_category",
        }
        key = col_map.get(column, column)

        # 获取当前排序方向
        current = getattr(self, "_sort_column", "")
        reverse = False
        if current == column:
            reverse = not getattr(self, "_sort_reverse", False)
        setattr(self, "_sort_column", column)
        setattr(self, "_sort_reverse", reverse)

        self.filtered.sort(
            key=lambda x: (x.get(key, "") or "").lower(),
            reverse=reverse,
        )
        self._refresh_tree()

    # ============================================================
    # 导出
    # ============================================================

    def _export(self, fmt):
        """导出报告"""
        if not self.programs:
            messagebox.showwarning("无数据", "没有程序数据可导出，请先完成扫描。")
            return

        # 输出到用户桌面/文档目录（打包后安装目录可能不可写）
        output_dir = Path.home() / "Documents" / "软件检测报告"
        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            if fmt == "csv":
                path = output_dir / "installed_software.csv"
                generate_csv_report(self.programs, path)
            elif fmt == "json":
                path = output_dir / "installed_software.json"
                generate_json_report(self.programs, path)
            elif fmt == "html":
                path = output_dir / "installed_software.html"
                generate_html_report(self.programs, path)

            self._set_status(f"已导出: {path}")
            messagebox.showinfo("导出成功", f"报告已保存到:\n{path}")
        except Exception as e:
            messagebox.showerror("导出失败", str(e))

    def _export_unknown(self):
        """导出未识别程序列表"""
        unknown = [p.get("DisplayName", "") for p in self.programs
                   if not p.get("_description")]

        if not unknown:
            messagebox.showinfo("提示", "所有程序都已识别，没有未识别程序。")
            return

        output_dir = Path.home() / "Documents" / "软件检测报告"
        output_dir.mkdir(parents=True, exist_ok=True)
        path = output_dir / "unknown_programs.json"

        with open(path, "w", encoding="utf-8") as f:
            json.dump(unknown, f, ensure_ascii=False, indent=2)

        self._set_status(f"已导出 {len(unknown)} 个未识别程序到: {path}")
        messagebox.showinfo(
            "导出成功",
            f"共 {len(unknown)} 个未识别程序\n已保存到:\n{path}\n\n"
            f"可以复制此列表发给 AI 助手获取描述，\n"
            f"然后添加到 software_db.json 中。"
        )

    # ============================================================
    # 状态栏
    # ============================================================

    def _set_status(self, text, mode="normal"):
        """更新状态栏"""
        self.statusbar.config(text=text)
        if mode == "scanning":
            self.statusbar.config(fg="#667eea")
        elif mode == "error":
            self.statusbar.config(fg="#e74c3c")
        else:
            self.statusbar.config(fg="#999")


def launch():
    """启动 GUI — 兼容 Win7 / Win10 / Win11，有网无网均可运行"""
    root = tk.Tk()

    # Combobox 下拉列表字体（保护：低版本 ttk 可能不支持此选项）
    try:
        root.option_add('*TCombobox*Listbox.font', ('Microsoft YaHei', 18))
    except Exception:
        pass

    # DPI 适配（兼容 Win7 / Win8.1+）
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # Win8.1+
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()     # Win7/Vista
            except Exception:
                pass
    except Exception:
        pass

    app = SoftwareDetectorGUI(root)
    root.mainloop()


if __name__ == "__main__":
    launch()
