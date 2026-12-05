"""图形界面：先预览一张表，改完再动手。"""

from __future__ import annotations

import json
import os
import queue
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__, theme
from .executor import execute_plan
from .records import RecordsWindow, human_size
from .scanner import (
    CONFLICT_LABELS,
    CONFLICT_RENAME,
    CONFLICT_SKIP,
    STATUS_CONFLICT,
    STATUS_MOVE,
    STATUS_SKIP,
    STRUCTURE_ALBUM,
    STRUCTURE_ARTIST_ALBUM,
    STRUCTURE_LABELS,
    UNKNOWN_FOLDER,
    UNKNOWN_SKIP,
    count_audio,
    count_subfolders,
    make_items,
    refresh_plan,
    scan_folder,
    summarize,
)
from .naming import UNKNOWN_ALBUM

APP_TITLE = "专辑整理器"
CHECKED, UNCHECKED = "☑", "☐"

CONFIG_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "SongAlbumSorter"
CONFIG_FILE = CONFIG_DIR / "config.json"

STATUS_TEXT = {
    STATUS_MOVE: "待移动",
    STATUS_SKIP: "跳过",
    STATUS_CONFLICT: "冲突",
}

# 列标识：界面、测试、就地编辑都用名字定位，不依赖 "#n" 这种顺序编码。
COLUMNS = ("sel", "name", "artist", "album", "target", "note")
COL_SELECT, COL_NAME, COL_ARTIST, COL_ALBUM, COL_TARGET, COL_NOTE = COLUMNS
COLUMN_HEADINGS = {
    COL_SELECT: "移动",
    COL_NAME: "文件名",
    COL_ARTIST: "歌手",
    COL_ALBUM: "专辑（双击可改）",
    COL_TARGET: "目标文件夹",
    COL_NOTE: "说明",
}
COLUMN_WIDTHS = {
    COL_SELECT: 50,
    COL_NAME: 320,
    COL_ARTIST: 110,
    COL_ALBUM: 240,
    COL_TARGET: 220,
    COL_NOTE: 180,
}
COLUMN_ANCHORS = {COL_SELECT: "center", COL_NOTE: "w"}

BANNER_SECONDS = 6

# 每批处理数量：默认 200，用户可改，硬上限 1000。
BATCH_DEFAULT = 200
BATCH_MIN = 1
BATCH_MAX = 1000

# 超过这个行数就按帧分批插入，避免一次重绘把窗口卡住。
RENDER_BATCH_THRESHOLD = 400
RENDER_CHUNK = 100


def parse_batch_limit(raw: str) -> tuple[int, bool]:
    """解析每批数量，返回 (生效值, 是否回落)。

    只认半角阿拉伯数字：全角数字在 ``isdigit()`` 下算“数字”，但用户看到的是
    一个正常的“200”，回落到默认值反而让人莫名其妙，所以这里统一走回落分支。
    """
    text = (raw or "").strip()
    if text.isascii() and text.isdigit():
        value = int(text)
        if BATCH_MIN <= value <= BATCH_MAX:
            return value, False
    return BATCH_DEFAULT, True


def _run_task(widget: tk.Misc, func, on_done, on_error) -> None:
    """在后台线程跑 func，结果回到 Tk 主线程处理。"""
    result_queue: queue.Queue = queue.Queue()

    def work() -> None:
        try:
            result_queue.put((True, func()))
        except Exception as exc:  # noqa: BLE001 - 需要把异常带回界面
            result_queue.put((False, exc))

    threading.Thread(target=work, daemon=True).start()

    def poll() -> None:
        try:
            ok, payload = result_queue.get_nowait()
        except queue.Empty:
            widget.after(60, poll)
            return
        if ok:
            on_done(payload)
        else:
            on_error(payload)

    widget.after(60, poll)


class App:
    def __init__(self, root: tk.Tk, initial_folder: str | None = None):
        self.root = root
        self.config = self._load_config()
        self.items = []
        self.row_items: dict[str, object] = {}
        self.current_root: Path | None = None
        self.root_total: int | None = None
        self._empty_batches = 0
        self._auto_scan = False
        self.busy = False
        self._editor: tk.Entry | None = None
        self._records: object | None = None
        self._last_toggle: tuple[str | None, float] = (None, 0.0)
        self.theme_name = self.config.get("theme") if self.config.get("theme") in theme.THEME_CHOICES else theme.THEME_LIGHT
        self.palette = theme.palette(self.theme_name)

        root.title(f"{APP_TITLE} {__version__}")
        root.geometry("1180x680")
        root.minsize(1000, 560)
        self._apply_dpi_scaling()
        self._setup_style()
        self._build_ui()
        self._apply_config()
        root.protocol("WM_DELETE_WINDOW", self._on_close)

        start = initial_folder or self.config.get("folder") or ""
        if start and Path(start).is_dir():
            self.folder_var.set(str(Path(start)))
            self.root.after(120, self.scan)

    # ---------- 界面搭建 ----------

    def _apply_dpi_scaling(self) -> None:
        """把 tk 的缩放系数定在系统 DPI 上，并记下相对 100% 的倍数。

        字体由 tk scaling 带动，但 Treeview 的 rowheight 与各 style 的 padding
        是像素值，得自己乘；不乘的话 150% 下 10 号字会被压进 26 px 里截断。
        100% 屏上 96/72 就是 tk 的默认值，这里等于空操作。
        """
        try:
            self.root.tk.call("tk", "scaling", self.root.winfo_fpixels("1i") / 72.0)
            self.scale = self.root.winfo_fpixels("1i") / 96.0
        except tk.TclError:
            self.scale = 1.0

    def _scale_styles(self) -> None:
        """按缩放系数刷新固定像素尺寸；apply_theme 后必须重跑一次。"""
        if abs(self.scale - 1.0) < 0.01:
            return
        style = ttk.Style(self.root)
        s = self.scale
        style.configure("Treeview", rowheight=int(round(26 * s)))
        style.configure("TButton", padding=(int(round(10 * s)), int(round(4 * s))))
        style.configure("Ghost.TButton", padding=(int(round(8 * s)), int(round(3 * s))))
        style.configure("Primary.TButton", padding=(int(round(14 * s)), int(round(5 * s))))
        style.configure("Banner.TLabel", padding=(int(round(10 * s)), int(round(6 * s))))

    def _setup_style(self) -> None:
        style = ttk.Style(self.root)
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            try:
                tkfont.nametofont(name).configure(family=theme.FONT_FAMILY, size=10)
            except tk.TclError:
                pass
        self.palette = theme.apply_theme(self.root, style, self.theme_name)
        self._scale_styles()
        theme.set_titlebar_dark(self.root, self.theme_name == theme.THEME_DARK)

    def _apply_tree_tags(self) -> None:
        for tag, options in theme.tree_tags(self.palette).items():
            self.tree.tag_configure(tag, **options)

    def _build_ui(self) -> None:
        """六个横区：标题 / 细线 / 路径 / 选项 / 表格 / （提示条）+ 底栏。"""
        outer = ttk.Frame(self.root, padding=(16, 14, 16, 12))
        outer.pack(fill="both", expand=True)

        # ① 标题区：应用名 + 版本 + 主题按钮
        header = ttk.Frame(outer)
        header.pack(fill="x")
        ttk.Label(header, text=APP_TITLE, style="Header.TLabel").pack(side="left")
        ttk.Label(header, text=f"v{__version__}", style="Hint.TLabel").pack(
            side="left", padx=(8, 0), pady=(6, 0)
        )
        self.theme_btn = ttk.Button(header, text="", style="Ghost.TButton", command=self.toggle_theme)
        self.theme_btn.pack(side="right")

        # ② 细分隔线（ttk 里唯一便宜的分隔手段）
        hairline = ttk.Frame(outer, height=1, style="Hairline.TFrame")
        hairline.pack(fill="x", pady=(10, 12))
        hairline.pack_propagate(False)

        # ③ 路径行
        toolbar = ttk.Frame(outer)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="音乐文件夹", style="Hint.TLabel").pack(side="left")
        self.folder_var = tk.StringVar()
        self.folder_entry = ttk.Entry(toolbar, textvariable=self.folder_var)
        self.folder_entry.pack(side="left", fill="x", expand=True, padx=8)
        self.folder_entry.bind("<Return>", lambda _e: self.scan())
        self.pick_btn = ttk.Button(toolbar, text="选择…", width=8, command=self.pick_folder)
        self.pick_btn.pack(side="left")
        self.scan_btn = ttk.Button(toolbar, text="扫描", width=8, command=self.scan)
        self.scan_btn.pack(side="left", padx=(6, 0))

        # ④ 选项行：常驻，不折叠
        options = ttk.Frame(outer)
        options.pack(fill="x", pady=(10, 10))

        ttk.Label(options, text="目录结构").pack(side="left")
        self.structure_var = tk.StringVar(value=STRUCTURE_LABELS[STRUCTURE_ALBUM])
        self.structure_box = ttk.Combobox(
            options,
            textvariable=self.structure_var,
            values=list(STRUCTURE_LABELS.values()),
            state="readonly",
            width=14,
        )
        self.structure_box.pack(side="left", padx=(6, 12))
        self.structure_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

        ttk.Label(options, text="同名冲突").pack(side="left")
        self.conflict_var = tk.StringVar(value=CONFLICT_LABELS[CONFLICT_SKIP])
        self.conflict_box = ttk.Combobox(
            options,
            textvariable=self.conflict_var,
            values=list(CONFLICT_LABELS.values()),
            state="readonly",
            width=7,
        )
        self.conflict_box.pack(side="left", padx=(6, 12))
        self.conflict_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

        ttk.Label(options, text="无专辑标签").pack(side="left")
        self.unknown_var = tk.StringVar(value="放进「未知专辑」")
        self.unknown_box = ttk.Combobox(
            options,
            textvariable=self.unknown_var,
            values=["放进「未知专辑」", "保持原地"],
            state="readonly",
            width=13,
        )
        self.unknown_box.pack(side="left", padx=(6, 12))
        self.unknown_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

        self.lyrics_var = tk.BooleanVar(value=True)
        self.lyrics_check = ttk.Checkbutton(options, text="移动歌词", variable=self.lyrics_var)
        self.lyrics_check.pack(side="left")

        # 每批数量贴着歌词放在同一行右侧，不占额外高度。
        # pack(side="right") 是“从右往左堆”，所以最右的「首」先 pack。
        self.batch_var = tk.StringVar(value=str(BATCH_DEFAULT))
        ttk.Label(options, text="首").pack(side="right")
        self.batch_entry = ttk.Entry(options, textvariable=self.batch_var, width=5, justify="center")
        self.batch_entry.pack(side="right", padx=(4, 4))
        self.batch_entry.bind("<Return>", self._on_batch_commit)
        self.batch_entry.bind("<FocusOut>", self._on_batch_commit)
        ttk.Label(options, text="每批").pack(side="right")

        # ⑤ 表格：主角，只有竖向滚动条
        table = ttk.Frame(outer)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table, columns=COLUMNS, show="headings", selectmode="extended")
        for col in COLUMNS:
            width = COLUMN_WIDTHS[col]
            self.tree.heading(col, text=COLUMN_HEADINGS[col])
            self.tree.column(
                col,
                width=width,
                minwidth=max(40, int(width * 0.6)),
                anchor=COLUMN_ANCHORS.get(col, "w"),
                stretch=col in (COL_NAME, COL_ALBUM, COL_TARGET, COL_NOTE),
            )

        y_scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=y_scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)

        self.empty_label = ttk.Label(
            table, text="", style="Empty.TLabel", justify="center", wraplength=560
        )

        self._apply_tree_tags()
        self.tree.bind("<ButtonRelease-1>", self._on_click)
        self.tree.bind("<Double-Button-1>", self._on_double_click)
        self.tree.bind("<space>", self._toggle_selected)
        self.tree.bind("<Control-a>", self._select_all)

        # ⑥ 底栏（先占住底部，提示条才能插在它与表格之间）
        footer = ttk.Frame(outer)
        footer.pack(fill="x", side="bottom", pady=(10, 0))

        self.apply_btn = ttk.Button(footer, text="执行移动", style="Primary.TButton", command=self.apply)
        self.apply_btn.pack(side="right")
        self.records_btn = ttk.Button(footer, text="记录…", width=8, command=self.open_records)
        self.records_btn.pack(side="right", padx=(0, 8))
        self.open_btn = ttk.Button(footer, text="打开", width=8, command=self.open_folder)
        self.open_btn.pack(side="right", padx=(0, 8))

        # 统计文字最后 pack，占剩下的宽度；太长就自己截掉，不去挤按钮。
        self.summary_var = tk.StringVar(value="还没有扫描。选择一个装音乐的文件夹，点「扫描」。")
        self.summary_label = ttk.Label(
            footer, textvariable=self.summary_var, style="Footer.TLabel", anchor="w"
        )
        self.summary_label.pack(side="left", fill="x", expand=True)

        # 提示条：默认不存在，show_banner() 才 pack 上来
        self.banner_var = tk.StringVar(value="")
        self.banner = ttk.Label(outer, textvariable=self.banner_var, style="Banner.TLabel")
        self._banner_job: str | None = None

        self._sync_theme_button()

    # ---------- 提示条 / 空状态 ----------

    def show_banner(self, text: str, seconds: int = BANNER_SECONDS) -> None:
        """非阻断提示：出现在表格与底栏之间，几秒后自己消失。"""
        self.banner_var.set(text)
        if not self.banner.winfo_manager():
            self.banner.pack(side="bottom", fill="x", pady=(10, 0))
        if self._banner_job is not None:
            try:
                self.root.after_cancel(self._banner_job)
            except tk.TclError:
                pass
        self._banner_job = self.root.after(seconds * 1000, self.clear_banner)

    def clear_banner(self) -> None:
        self._banner_job = None
        self.banner_var.set("")
        self.banner.pack_forget()

    def _show_empty(self, text: str) -> None:
        self.empty_label.configure(text=text)
        self.empty_label.place(relx=0.5, rely=0.45, anchor="center")

    def _hide_empty(self) -> None:
        self.empty_label.place_forget()

    # ---------- 配置 ----------

    def _load_config(self) -> dict:
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _apply_config(self) -> None:
        structure = self.config.get("structure", STRUCTURE_ALBUM)
        if structure in STRUCTURE_LABELS:
            self.structure_var.set(STRUCTURE_LABELS[structure])
        conflict = self.config.get("conflict", CONFLICT_SKIP)
        if conflict in CONFLICT_LABELS:
            self.conflict_var.set(CONFLICT_LABELS[conflict])
        if self.config.get("unknown") == UNKNOWN_SKIP:
            self.unknown_var.set("保持原地")
        self.lyrics_var.set(bool(self.config.get("lyrics", True)))
        self.batch_var.set(str(self.config.get("batch_limit", BATCH_DEFAULT)))
        self._sync_theme_button()

    def set_theme(self, name: str) -> None:
        """切到指定主题。幂等，不读任何 tk.Variable，可被脚本直接调用。"""
        self.theme_name = name if name in theme.THEME_CHOICES else theme.THEME_LIGHT
        dark = self.theme_name == theme.THEME_DARK
        self.palette = theme.apply_theme(self.root, ttk.Style(self.root), self.theme_name)
        self._scale_styles()
        theme.set_titlebar_dark(self.root, dark)
        self._apply_tree_tags()
        self._sync_theme_button()
        self.close_editor()
        self.close_records()
        self._save_config()

    def toggle_theme(self) -> None:
        """在浅色与深色之间切换。"""
        self.set_theme(theme.THEME_LIGHT if self.theme_name == theme.THEME_DARK else theme.THEME_DARK)

    def _sync_theme_button(self) -> None:
        target = "浅色" if self.theme_name == theme.THEME_DARK else "深色"
        self.theme_btn.configure(text=f"切到{target}")

    def _save_config(self) -> None:
        payload = {
            "folder": self.folder_var.get().strip(),
            "structure": self.structure(),
            "conflict": self.conflict(),
            "unknown": self.unknown(),
            "lyrics": self.lyrics_var.get(),
            "theme": self.theme_name,
            "batch_limit": self.batch_limit(),
        }
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            CONFIG_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    # ---------- 选项取值 ----------

    def structure(self) -> str:
        label = self.structure_var.get()
        for key, text in STRUCTURE_LABELS.items():
            if text == label:
                return key
        return STRUCTURE_ALBUM

    def conflict(self) -> str:
        label = self.conflict_var.get()
        for key, text in CONFLICT_LABELS.items():
            if text == label:
                return key
        return CONFLICT_SKIP

    def unknown(self) -> str:
        return UNKNOWN_SKIP if self.unknown_var.get() == "保持原地" else UNKNOWN_FOLDER

    def batch_limit(self) -> int:
        """读每批数量。非法就回落到 200，把输入框改回去，并挂一条提示条。"""
        value, fell_back = parse_batch_limit(self.batch_var.get())
        if fell_back:
            self.batch_var.set(str(value))
            self.show_banner(f"每批数量需要 1–{BATCH_MAX} 的整数，已按 {value} 处理")
        return value

    def _on_batch_commit(self, _event=None) -> str:
        """回车或失焦时标准化输入；只影响下一次取批，不碰表格里已有的行。"""
        self.batch_limit()
        self._save_config()
        return "break"

    # ---------- 扫描 ----------

    def pick_folder(self) -> None:
        chosen = filedialog.askdirectory(title="选择音乐文件夹", initialdir=self.folder_var.get() or None)
        if chosen:
            self.folder_var.set(chosen)
            self.scan()

    def scan(self) -> None:
        """用户主动扫描：空批计数归零，从根层第一组开始取。"""
        self._empty_batches = 0
        self._scan_current(auto=False)

    def next_batch(self) -> None:
        """自动续批：上一批搬完后再取一批，空批计数沿用。"""
        self._scan_current(auto=True)

    def _scan_current(self, auto: bool) -> None:
        if self.busy:
            return
        folder = self.folder_var.get().strip()
        if not folder or not Path(folder).is_dir():
            if auto:
                return
            messagebox.showwarning(APP_TITLE, "请先选择一个存在的文件夹。")
            return
        root = Path(folder).resolve()
        limit = self.batch_limit()
        self._auto_scan = auto
        self._hide_empty()
        if not auto:
            self.clear_banner()
        self._set_busy(True, f"正在扫描 {root} …")

        def work():
            # 只读这一批的标签，同时数一下根层总数，用来说“本批 200 / 根层共 450”。
            return root, scan_folder(root, limit=limit), count_audio(root)

        _run_task(self.root, work, self._on_scanned, self._on_error)

    def _on_scanned(self, payload) -> None:
        root, tracks, total = payload
        self.current_root = root
        self.root_total = max(total, len(tracks))
        self.items = make_items(tracks)
        self.refresh()
        self._set_busy(False)
        if not tracks:
            self._explain_empty(root)
        self._save_config()
        if self._auto_scan:
            self._after_batch_scan()

    def _after_batch_scan(self) -> None:
        """自动续批的收尾：还有活就接着干，连续三次没活才说“整理完了”。"""
        if any(i.status == STATUS_MOVE for i in self.items):
            self._empty_batches = 0
            return
        self._empty_batches += 1
        if self._empty_batches >= 3:
            self._empty_batches = 0
            self.show_banner("本层没有未分类的音乐了")
            return
        self.root.after(200, self.next_batch)

    def _explain_empty(self, root: Path) -> None:
        """空结果必须说清楚：不是没找到歌，而是子文件夹里的歌已经算分好类了。"""
        subfolders = count_subfolders(root)
        if subfolders:
            text = (
                f"本层没有未分类的音乐。子文件夹里有 {subfolders} 个文件夹，"
                "按「在文件夹里 = 已分类」跳过了；要整理其中的歌，请先移到这一层再扫描。"
            )
            self.summary_var.set(f"共 0 首 · 子文件夹 {subfolders} 个已跳过")
        else:
            text = "这个文件夹是空的，没有音频文件。"
            self.summary_var.set("共 0 首 · 没有音频文件")
        self._show_empty(text)

    def _on_error(self, exc: Exception) -> None:
        self._set_busy(False)
        messagebox.showerror(APP_TITLE, f"出错了：{exc}")

    # ---------- 表格 ----------

    def refresh(self) -> None:
        if self.current_root is None:
            return
        refresh_plan(
            self.items,
            self.current_root,
            structure=self.structure(),
            conflict=self.conflict(),
            unknown=self.unknown(),
        )
        self._render()

    def _render(self) -> None:
        self.close_editor()
        # 每次重排都换一个令牌：旧的分批链在下一帧发现自己过期就自己退出。
        self._render_token = getattr(self, "_render_token", 0) + 1
        self.tree.delete(*self.tree.get_children())
        self.row_items.clear()

        if len(self.items) > RENDER_BATCH_THRESHOLD:
            self._render_chunk(0, self._render_token)
        else:
            self._insert_rows(0, len(self.items))
            self._finish_render()

    def _insert_rows(self, start: int, stop: int) -> None:
        for index in range(start, stop):
            item = self.items[index]
            iid = f"row{index}"
            self.row_items[iid] = item
            self.tree.insert("", "end", iid=iid, values=self._row_values(item), tags=self._row_tags(item))

    def _render_chunk(self, start: int, token: int) -> None:
        if token != self._render_token:
            return
        stop = min(start + RENDER_CHUNK, len(self.items))
        self._insert_rows(start, stop)
        if stop < len(self.items):
            self.root.after(1, self._render_chunk, stop, token)
        else:
            self._finish_render()

    def _finish_render(self) -> None:
        if self.items:
            self._hide_empty()
        self._update_footer()

    def _update_footer(self) -> None:
        stats = summarize(self.items)
        missing = sum(1 for i in self.items if i.track.album == UNKNOWN_ALBUM)
        head = f"共 {stats['total']} 首"
        if self.root_total and self.root_total > stats["total"]:
            head = f"本批 {stats['total']} / 根层共 {self.root_total} 首"
        text = (
            f"{head} · 待移动 {stats['selected']} · "
            f"跳过 {stats['skip']} · 目标专辑 {stats['albums']} 个 · 随行歌词 {stats['lyrics']} 个"
        )
        if missing:
            text += f" · {missing} 首缺专辑名"
        self.summary_var.set(text)

        # 记录窗口按需打开，关闭即销毁；主题变了就关掉重画。
        self.records_btn.state(["disabled"] if self.busy or self.current_root is None else ["!disabled"])
        can_apply = any(i.enabled and i.status == STATUS_MOVE for i in self.items) and not self.busy
        self.apply_btn.state(["!disabled"] if can_apply else ["disabled"])

    def _row_values(self, item) -> tuple:
        flag = CHECKED if item.enabled else UNCHECKED
        target = ""
        if item.target_dir is not None and self.current_root is not None:
            try:
                target = str(item.target_dir.relative_to(self.current_root)) or "."
            except ValueError:
                target = str(item.target_dir)
        return (flag, item.name, item.artist, item.album, target, item.note)

    def _row_tags(self, item) -> tuple:
        if item.status == STATUS_CONFLICT:
            return ("conflict",)
        if item.status == STATUS_SKIP:
            return ("warn",) if item.track.album == UNKNOWN_ALBUM else ("skip",)
        if item.track.album == UNKNOWN_ALBUM:
            return ("warn",)
        return ("move",)

    def _update_row(self, iid: str) -> None:
        item = self.row_items.get(iid)
        if item is None:
            return
        self.tree.item(iid, values=self._row_values(item), tags=self._row_tags(item))

    def _column_of(self, x: int) -> str | None:
        """把 identify_column 的 "#n" 换成列标识，版面一变也不会错位。"""
        ident = self.tree.identify_column(x)
        if not ident.startswith("#"):
            return None
        try:
            index = int(ident[1:]) - 1
        except ValueError:
            return None
        return COLUMNS[index] if 0 <= index < len(COLUMNS) else None

    def column_value(self, iid: str, column: str) -> str:
        """按列名取一行的值，避免测试和调用方写死 values[i]。"""
        item = self.row_items.get(iid)
        if item is None or column not in COLUMNS:
            return ""
        return self._row_values(item)[COLUMNS.index(column)]

    def _on_click(self, event) -> None:
        # 用 Release 而不是 Press：Tk 会把连击的第二下换成 <Double-Button-1>，
        # Release 每次都会触发，再配一个防抖就不会“双重点一下就变回来”。
        if self._column_of(event.x) != COL_SELECT:
            return
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        now = time.monotonic()
        last_iid, last_time = self._last_toggle
        self._last_toggle = (iid, now)
        if iid == last_iid and now - last_time < 0.25:
            return
        item = self.row_items.get(iid)
        if item is not None and item.status == STATUS_MOVE:
            item.enabled = not item.enabled
            self._update_row(iid)
            self._update_footer()

    def _toggle_selected(self, _event=None) -> str:
        for iid in self.tree.selection():
            item = self.row_items.get(iid)
            if item is not None and item.status == STATUS_MOVE:
                item.enabled = not item.enabled
            self._update_row(iid)
        self._update_footer()
        return "break"

    def _select_all(self, _event=None) -> str:
        self.set_all(True)
        return "break"

    def set_all(self, enabled: bool) -> None:
        for item in self.items:
            item.enabled = enabled
        self.refresh()

    # ---------- 编辑专辑名 ----------

    def _on_double_click(self, event):
        if self._column_of(event.x) != COL_ALBUM:
            return
        iid = self.tree.identify_row(event.y)
        if iid:
            self._begin_edit(iid)

    def _begin_edit(self, iid: str) -> None:
        self.close_editor()
        bbox = self.tree.bbox(iid, COL_ALBUM)
        if not bbox:
            return
        x, y, width, height = bbox
        item = self.row_items[iid]
        p = self.palette
        editor = tk.Entry(
            self.tree,
            borderwidth=1,
            relief="solid",
            background=p["surface"],
            foreground=p["text"],
            insertbackground=p["text"],
            highlightthickness=1,
            highlightbackground=p["accent"],
            highlightcolor=p["accent"],
        )
        editor.insert(0, item.album if item.album != UNKNOWN_ALBUM else "")
        editor.select_range(0, "end")
        editor.place(x=x, y=y, width=width, height=height)
        editor.focus_set()
        self._editor = editor
        self._editing_iid = iid

        editor.bind("<Return>", lambda _e: self._commit_edit())
        editor.bind("<Escape>", lambda _e: self.close_editor())
        editor.bind("<FocusOut>", lambda _e: self._commit_edit())

    def _commit_edit(self) -> None:
        if self._editor is None:
            return
        value = self._editor.get().strip()
        iid = getattr(self, "_editing_iid", None)
        self.close_editor()
        item = self.row_items.get(iid) if iid else None
        if item is None:
            return
        item.album = value or UNKNOWN_ALBUM
        item.enabled = True
        self.refresh()

    def close_editor(self) -> None:
        if self._editor is not None:
            editor = self._editor
            self._editor = None
            try:
                editor.destroy()
            except tk.TclError:
                pass

    # ---------- 执行 / 撤销 ----------

    def _set_busy(self, busy: bool, text: str | None = None) -> None:
        self.busy = busy
        for btn in (self.scan_btn, self.pick_btn, self.apply_btn, self.records_btn):
            btn.state(["disabled"] if busy else ["!disabled"])
        if text:
            self.summary_var.set(text)
        self.root.update_idletasks()

    def apply(self) -> None:
        if self.busy or self.current_root is None:
            return
        active = [i for i in self.items if i.enabled and i.status == STATUS_MOVE]
        if not active:
            messagebox.showinfo(APP_TITLE, "没有需要移动的文件。")
            return
        albums = len({i.target_dir for i in active})
        lyrics = sum(len(i.companion_targets) for i in active) if self.lyrics_var.get() else 0
        size = 0
        for item in active:
            files = [item.track.path] if item.status == STATUS_MOVE else []
            if self.lyrics_var.get():
                files += [companion for companion, _target in item.companion_targets]
            for path in files:
                try:
                    size += path.stat().st_size
                except OSError:
                    continue
        detail = (
            f"这一批的 {len(active)} 首歌曲，约 {human_size(size)}"
            + (f"（含 {lyrics} 个歌词文件）" if lyrics else "")
            + f"，将分到 {albums} 个专辑文件夹。\n"
            + f"同名冲突处理方式：{self.conflict_var.get()}。\n\n"
            + "确认执行吗？移动后可在「记录…」里按批次撤销。"
        )
        if not messagebox.askyesno(APP_TITLE, detail):
            return

        items = active
        conflict = self.conflict()
        move_lyrics = self.lyrics_var.get()
        self._set_busy(True, "正在移动文件…")

        _run_task(
            self.root,
            lambda: execute_plan(items, self.current_root, conflict=conflict, move_lyrics=move_lyrics),
            self._on_applied,
            self._on_error,
        )

    def _on_applied(self, result) -> None:
        self._set_busy(False)
        if result.errors:
            messagebox.showinfo(
                APP_TITLE,
                f"已移动 {result.moved_tracks} 首歌曲、{result.moved_files} 个文件。\n\n"
                "有 %d 个问题：\n%s" % (len(result.errors), "\n".join(result.errors[:8])),
            )
        else:
            self.show_banner(
                f"已移动 {result.moved_tracks} 首，继续下一批…" if result.moved_tracks else "这一批没有可移动的文件。"
            )
        if result.moved_tracks:
            self.next_batch()
        else:
            self._empty_batches = 0

    def open_records(self) -> None:
        """打开记录窗口；已经开着就抬到前面，而不是再开一个。"""
        if self.current_root is None:
            messagebox.showinfo(APP_TITLE, "先扫描一个文件夹。")
            return
        if self._records is not None and self._records.winfo_exists():
            self._records.lift()
            self._records.focus_set()
            return
        self._records = RecordsWindow(self.root, self, _run_task)
        self._records.bind("<Destroy>", lambda _e: setattr(self, "_records", None))

    def close_records(self) -> None:
        window = self._records
        self._records = None
        if window is not None and window.winfo_exists():
            window.destroy()

    def open_folder(self) -> None:
        target = self.current_root or (Path(self.folder_var.get()) if self.folder_var.get() else None)
        if not target or not Path(target).is_dir():
            return
        try:
            os.startfile(str(target))  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"打不开文件夹：{exc}")

    def _on_close(self) -> None:
        self._save_config()
        self.root.destroy()


def run_gui(folder: str | None = None) -> int:
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    App(root, initial_folder=folder)
    root.mainloop()
    return 0
