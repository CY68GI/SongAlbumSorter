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
from .executor import execute_plan, latest_journal, undo_journal
from .scanner import (
    CONFLICT_LABELS,
    CONFLICT_RENAME,
    CONFLICT_SKIP,
    STATUS_CONFLICT,
    STATUS_MOVE,
    STATUS_SAME,
    STATUS_SKIP,
    STRUCTURE_ALBUM,
    STRUCTURE_ARTIST_ALBUM,
    STRUCTURE_LABELS,
    UNKNOWN_FOLDER,
    UNKNOWN_SKIP,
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
    STATUS_SAME: "已就位",
    STATUS_SKIP: "跳过",
    STATUS_CONFLICT: "冲突",
}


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
        self.busy = False
        self._editor: tk.Entry | None = None
        self._last_toggle: tuple[str | None, float] = (None, 0.0)
        self.theme_name = self.config.get("theme") if self.config.get("theme") in theme.THEME_CHOICES else theme.THEME_LIGHT
        self.palette = theme.palette(self.theme_name)

        root.title(f"{APP_TITLE} {__version__}")
        root.geometry("1180x680")
        root.minsize(880, 520)
        self._setup_style()
        self._build_ui()
        self._apply_config()
        root.protocol("WM_DELETE_WINDOW", self._on_close)

        start = initial_folder or self.config.get("folder") or ""
        if start and Path(start).is_dir():
            self.folder_var.set(str(Path(start)))
            self.root.after(120, self.scan)

    # ---------- 界面搭建 ----------

    def _setup_style(self) -> None:
        style = ttk.Style(self.root)
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            try:
                tkfont.nametofont(name).configure(family=theme.FONT_FAMILY, size=10)
            except tk.TclError:
                pass
        self.palette = theme.apply_theme(self.root, style, self.theme_name)
        theme.set_titlebar_dark(self.root, self.theme_name == theme.THEME_DARK)

    def _apply_tree_tags(self) -> None:
        for tag, options in theme.tree_tags(self.palette).items():
            self.tree.tag_configure(tag, **options)

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=(14, 12, 14, 10))
        outer.pack(fill="both", expand=True)

        # 第一行：文件夹
        top = ttk.Frame(outer)
        top.pack(fill="x")
        ttk.Label(top, text="音乐文件夹").pack(side="left")
        self.folder_var = tk.StringVar()
        self.folder_entry = ttk.Entry(top, textvariable=self.folder_var)
        self.folder_entry.pack(side="left", fill="x", expand=True, padx=8)
        self.folder_entry.bind("<Return>", lambda _e: self.scan())
        self.pick_btn = ttk.Button(top, text="选择…", width=8, command=self.pick_folder)
        self.pick_btn.pack(side="left")
        self.scan_btn = ttk.Button(top, text="扫描", width=8, command=self.scan)
        self.scan_btn.pack(side="left", padx=(6, 0))

        # 第二行：选项
        options = ttk.Frame(outer)
        options.pack(fill="x", pady=(10, 8))
        ttk.Label(options, text="目录结构").pack(side="left")
        self.structure_var = tk.StringVar(value=STRUCTURE_LABELS[STRUCTURE_ALBUM])
        self.structure_box = ttk.Combobox(
            options,
            textvariable=self.structure_var,
            values=list(STRUCTURE_LABELS.values()),
            state="readonly",
            width=16,
        )
        self.structure_box.pack(side="left", padx=(6, 16))
        self.structure_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

        ttk.Label(options, text="同名冲突").pack(side="left")
        self.conflict_var = tk.StringVar(value=CONFLICT_LABELS[CONFLICT_SKIP])
        self.conflict_box = ttk.Combobox(
            options,
            textvariable=self.conflict_var,
            values=list(CONFLICT_LABELS.values()),
            state="readonly",
            width=8,
        )
        self.conflict_box.pack(side="left", padx=(6, 16))
        self.conflict_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

        ttk.Label(options, text="无专辑标签").pack(side="left")
        self.unknown_var = tk.StringVar(value="放进「未知专辑」")
        self.unknown_box = ttk.Combobox(
            options,
            textvariable=self.unknown_var,
            values=["放进「未知专辑」", "保持原地"],
            state="readonly",
            width=16,
        )
        self.unknown_box.pack(side="left", padx=(6, 16))
        self.unknown_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

        self.lyrics_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            options, text="一并移动歌词", variable=self.lyrics_var
        ).pack(side="left")
        self.recursive_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            options, text="含子文件夹", variable=self.recursive_var
        ).pack(side="left", padx=(12, 0))

        self.dark_var = tk.BooleanVar(value=self.theme_name == theme.THEME_DARK)
        self.theme_btn = ttk.Checkbutton(
            options, text="深色模式", variable=self.dark_var, command=self.toggle_theme
        )
        self.theme_btn.pack(side="right")

        # 表格
        table_frame = ttk.Frame(outer)
        table_frame.pack(fill="both", expand=True)

        columns = ("sel", "name", "artist", "album", "target", "note")
        self.tree = ttk.Treeview(
            table_frame, columns=columns, show="headings", selectmode="extended"
        )
        headings = {
            "sel": "移动",
            "name": "文件名",
            "artist": "歌手",
            "album": "专辑（双击可改）",
            "target": "目标文件夹",
            "note": "说明",
        }
        widths = {"sel": 50, "name": 290, "artist": 110, "album": 250, "target": 240, "note": 190}
        anchors = {"sel": "center", "note": "w"}
        for col in columns:
            self.tree.heading(col, text=headings[col])
            self.tree.column(
                col,
                width=widths[col],
                minwidth=50,
                anchor=anchors.get(col, "w"),
                stretch=col in ("name", "album", "target", "note"),
            )

        y_scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        x_scroll = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)

        self.tree.tag_configure("move", background=self.palette["surface"])
        self._apply_tree_tags()

        self.tree.bind("<ButtonRelease-1>", self._on_click)
        self.tree.bind("<Double-Button-1>", self._on_double_click)
        self.tree.bind("<space>", self._toggle_selected)
        self.tree.bind("<Control-a>", self._select_all)

        # 底栏
        bottom = ttk.Frame(outer)
        bottom.pack(fill="x", pady=(10, 0))
        self.summary_var = tk.StringVar(value="还没有扫描。选择一个装音乐的文件夹，点「扫描」。")
        ttk.Label(bottom, textvariable=self.summary_var, style="Summary.TLabel").pack(side="left")

        self.apply_btn = ttk.Button(
            bottom, text="执行移动", width=12, command=self.apply
        )
        self.apply_btn.pack(side="right")
        self.undo_btn = ttk.Button(
            bottom, text="撤销上次", width=10, command=self.undo
        )
        self.undo_btn.pack(side="right", padx=(0, 8))
        self.open_btn = ttk.Button(
            bottom, text="打开文件夹", width=10, command=self.open_folder
        )
        self.open_btn.pack(side="right", padx=(0, 8))
        ttk.Button(bottom, text="全不选", width=8, command=lambda: self.set_all(False)).pack(
            side="right", padx=(0, 8)
        )
        ttk.Button(bottom, text="全选", width=8, command=lambda: self.set_all(True)).pack(
            side="right", padx=(0, 8)
        )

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
        self.recursive_var.set(bool(self.config.get("recursive", False)))
        self.dark_var.set(self.theme_name == theme.THEME_DARK)

    def toggle_theme(self) -> None:
        """浅色 / 深色切换，立刻重刷颜色并记到配置里。"""
        want_dark = bool(self.dark_var.get())
        self.theme_name = theme.THEME_DARK if want_dark else theme.THEME_LIGHT
        self.palette = theme.apply_theme(self.root, ttk.Style(self.root), self.theme_name)
        theme.set_titlebar_dark(self.root, want_dark)
        self._apply_tree_tags()
        self.close_editor()
        self._save_config()

    def _save_config(self) -> None:
        payload = {
            "folder": self.folder_var.get().strip(),
            "structure": self.structure(),
            "conflict": self.conflict(),
            "unknown": self.unknown(),
            "lyrics": self.lyrics_var.get(),
            "recursive": self.recursive_var.get(),
            "theme": self.theme_name,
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

    # ---------- 扫描 ----------

    def pick_folder(self) -> None:
        chosen = filedialog.askdirectory(title="选择音乐文件夹", initialdir=self.folder_var.get() or None)
        if chosen:
            self.folder_var.set(chosen)
            self.scan()

    def scan(self) -> None:
        if self.busy:
            return
        folder = self.folder_var.get().strip()
        if not folder or not Path(folder).is_dir():
            messagebox.showwarning(APP_TITLE, "请先选择一个存在的文件夹。")
            return
        root = Path(folder).resolve()
        recursive = self.recursive_var.get()
        self._set_busy(True, f"正在扫描 {root} …")

        def work():
            return root, scan_folder(root, recursive=recursive)

        _run_task(self.root, work, self._on_scanned, self._on_error)

    def _on_scanned(self, payload) -> None:
        root, tracks = payload
        self.current_root = root
        self.items = make_items(tracks)
        self.refresh()
        self._set_busy(False)
        if not tracks:
            self.summary_var.set("这个文件夹里没有找到音频文件。")
        self._save_config()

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
        self.tree.delete(*self.tree.get_children())
        self.row_items.clear()

        for index, item in enumerate(self.items):
            iid = f"row{index}"
            self.row_items[iid] = item
            self.tree.insert("", "end", iid=iid, values=self._row_values(item), tags=self._row_tags(item))

        self._update_footer()

    def _update_footer(self) -> None:
        stats = summarize(self.items)
        missing = sum(1 for i in self.items if i.track.album == UNKNOWN_ALBUM)
        text = (
            f"共 {stats['total']} 首 · 待移动 {stats['selected']} · 已就位 {stats['same']} · "
            f"跳过 {stats['skip']} · 目标专辑 {stats['albums']} 个 · 随行歌词 {stats['lyrics']} 个"
        )
        if missing:
            text += f" · {missing} 首缺专辑名"
        self.summary_var.set(text)

        undos = latest_journal(self.current_root) if self.current_root else None
        self.undo_btn.state(["!disabled"] if undos and not self.busy else ["disabled"])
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
        if item.status == STATUS_SAME:
            return ("same",)
        if item.track.album == UNKNOWN_ALBUM:
            return ("warn",)
        return ("move",)

    def _update_row(self, iid: str) -> None:
        item = self.row_items.get(iid)
        if item is None:
            return
        self.tree.item(iid, values=self._row_values(item), tags=self._row_tags(item))

    def _on_click(self, event) -> None:
        # 用 Release 而不是 Press：Tk 会把连击的第二下换成 <Double-Button-1>，
        # Release 每次都会触发，再配一个防抖就不会“双重点一下就变回来”。
        if self.tree.identify_column(event.x) != "#1":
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
        if self.tree.identify_column(event.x) != "#4":
            return
        iid = self.tree.identify_row(event.y)
        if iid:
            self._begin_edit(iid)

    def _begin_edit(self, iid: str) -> None:
        self.close_editor()
        bbox = self.tree.bbox(iid, "#4")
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
        for btn in (self.scan_btn, self.pick_btn, self.apply_btn, self.undo_btn):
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
        detail = (
            f"将移动 {len(active)} 首歌曲"
            + (f"（含 {lyrics} 个歌词文件）" if lyrics else "")
            + f"到 {albums} 个专辑文件夹。\n"
            + f"同名冲突处理方式：{self.conflict_var.get()}。\n\n"
            + "确认执行吗？（移动后可用「撤销上次」还原）"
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
        message = f"已移动 {result.moved_tracks} 首歌曲、{result.moved_files} 个文件。"
        if result.errors:
            message += "\n\n有 %d 个问题：\n%s" % (
                len(result.errors),
                "\n".join(result.errors[:8]),
            )
        messagebox.showinfo(APP_TITLE, message)
        self.scan()

    def undo(self) -> None:
        if self.busy or self.current_root is None:
            return
        journal = latest_journal(self.current_root)
        if not journal:
            messagebox.showinfo(APP_TITLE, "这个文件夹里没有可撤销的记录。")
            return
        if not messagebox.askyesno(APP_TITLE, f"要还原最近一次整理吗？\n\n记录：{journal.name}"):
            return
        self._set_busy(True, "正在还原…")
        _run_task(
            self.root,
            lambda: undo_journal(journal),
            self._on_undone,
            self._on_error,
        )

    def _on_undone(self, result) -> None:
        self._set_busy(False)
        message = f"已还原 {result.restored} 个文件。"
        if result.errors:
            message += "\n\n有 %d 个问题：\n%s" % (len(result.errors), "\n".join(result.errors[:8]))
        messagebox.showinfo(APP_TITLE, message)
        self.scan()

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
