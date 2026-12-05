"""整理记录窗口：按时间列出历史批次，选中一批看逐首去向，可以撤销任意一批。

窗口是"按需存在"的：打开时才读磁盘、关闭即销毁，主界面不常驻任何历史信息。
"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from .executor import JournalSummary, list_summaries, read_journal, undo_journal

BATCH_COLUMNS = ("time", "files", "size", "state")
BATCH_HEADINGS = {"time": "时间", "files": "文件数", "size": "体积", "state": "状态"}
DETAIL_COLUMNS = ("src", "dst")
DETAIL_HEADINGS = {"src": "文件", "dst": "去向"}


def human_size(size: int) -> str:
    """把字节数写成人能一眼比较的样子。"""
    if size < 1024:
        return f"{size} B"
    for unit in ("KB", "MB", "GB"):
        size /= 1024.0
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}"
    return f"{size:.1f} GB"


def _readable_time(text: str | None) -> str:
    if not text:
        return ""
    return text.replace("T", " ")


class RecordsWindow(tk.Toplevel):
    """一个 Toplevel：上半是批次列表，下半是选中批次里的逐文件去向。"""

    def __init__(self, master: tk.Misc, app, run_task) -> None:
        super().__init__(master)
        self.app = app
        self.folder = Path(app.current_root) if app.current_root else None
        self._run_task = run_task
        self.summaries: list[JournalSummary] = []
        self.details: dict[str, list[tuple[str, str]]] = {}

        name = self.folder.name if self.folder else "当前文件夹"
        self.title(f"整理记录 · {name}")
        self.geometry("780x540")
        self.minsize(660, 440)
        self.transient(master)
        self._build()
        self.reload()

    # ---------- 界面 ----------

    def _build(self) -> None:
        palette = self.app.palette
        outer = ttk.Frame(self, padding=(14, 12, 14, 12))
        outer.pack(fill="both", expand=True)

        head = ttk.Frame(outer)
        head.pack(fill="x", pady=(0, 8))
        self.hint_var = tk.StringVar(value="")
        ttk.Label(head, textvariable=self.hint_var, style="Footer.TLabel").pack(side="left")

        # 按钮先 pack(side="bottom")，表格再怎么长也挤不掉它们
        foot = ttk.Frame(outer)
        foot.pack(side="bottom", fill="x", pady=(10, 0))

        self.close_btn = ttk.Button(foot, text="关闭", width=8, command=self.destroy)
        self.close_btn.pack(side="right")
        self.undo_btn = ttk.Button(
            foot, text="撤销这一批", style="Primary.TButton", command=self.undo_selected
        )
        self.undo_btn.pack(side="right", padx=(0, 8))

        self.status_var = tk.StringVar(value="")
        self.status_label = ttk.Label(foot, textvariable=self.status_var, style="Footer.TLabel")
        self.status_label.pack(side="left", fill="x", expand=True)

        # 批次列表
        batches = ttk.Frame(outer)
        batches.pack(fill="both", expand=True)
        self.batch_tree = ttk.Treeview(batches, columns=BATCH_COLUMNS, show="headings", height=6)
        for col in BATCH_COLUMNS:
            self.batch_tree.heading(col, text=BATCH_HEADINGS[col])
            self.batch_tree.column(
                col,
                width={"time": 190, "files": 90, "size": 110, "state": 240}[col],
                anchor="w" if col in ("time", "state") else "center",
                stretch=col in ("time", "state"),
            )
        scroll = ttk.Scrollbar(batches, orient="vertical", command=self.batch_tree.yview)
        self.batch_tree.configure(yscrollcommand=scroll.set)
        self.batch_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.batch_tree.tag_configure("undone", foreground=palette["muted"])
        self.batch_tree.bind("<<TreeviewSelect>>", self._on_select)
        self._empty_label = ttk.Label(
            batches, text="这个文件夹还没有整理记录。", style="Empty.TLabel", justify="center"
        )

        ttk.Label(outer, text="这一批都去了哪里", style="Hint.TLabel").pack(anchor="w", pady=(12, 4))
        detail_box = ttk.Frame(outer)
        detail_box.pack(fill="both", expand=True)
        self.detail_tree = ttk.Treeview(detail_box, columns=DETAIL_COLUMNS, show="headings", height=7)
        for col in DETAIL_COLUMNS:
            self.detail_tree.heading(col, text=DETAIL_HEADINGS[col])
            self.detail_tree.column(
                col, width=340 if col == "src" else 380, anchor="w", stretch=True
            )
        detail_scroll = ttk.Scrollbar(detail_box, orient="vertical", command=self.detail_tree.yview)
        self.detail_tree.configure(yscrollcommand=detail_scroll.set)
        self.detail_tree.pack(side="left", fill="both", expand=True)
        detail_scroll.pack(side="right", fill="y")

        self.bind("<Escape>", lambda _e: self.destroy())
        self._sync_buttons()

    # ---------- 数据 ----------

    def reload(self) -> None:
        """重读磁盘上的记录；解析结果只活在窗口打开期间。"""
        if self.folder is None:
            self.summaries = []
        else:
            self.summaries = list_summaries(self.folder)
        self.details.clear()

        self.batch_tree.delete(*self.batch_tree.get_children())
        for index, summary in enumerate(self.summaries):
            iid = f"batch{index}"
            state = (
                f"已撤销 · {_readable_time(summary.undone_at)}"
                if summary.undone
                else "可撤销"
            )
            self.batch_tree.insert(
                "",
                "end",
                iid=iid,
                values=(_readable_time(summary.time), summary.files, human_size(summary.size), state),
                tags=("undone",) if summary.undone else (),
            )

        self.detail_tree.delete(*self.detail_tree.get_children())
        undone = sum(1 for s in self.summaries if s.undone)
        if self.summaries:
            self.hint_var.set(f"共 {len(self.summaries)} 批 · 已撤销 {undone} 批")
            self._empty_label.place_forget()
        else:
            self.hint_var.set("还没有执行过整理")
            self._empty_label.place(relx=0.5, rely=0.5, anchor="center")
        self._sync_buttons()

    def _selected_index(self) -> int:
        selection = self.batch_tree.selection()
        if not selection:
            return -1
        try:
            return int(selection[0].replace("batch", ""))
        except ValueError:
            return -1

    def _selected(self) -> JournalSummary | None:
        index = self._selected_index()
        if 0 <= index < len(self.summaries):
            return self.summaries[index]
        return None

    def _on_select(self, _event=None) -> None:
        summary = self._selected()
        self.detail_tree.delete(*self.detail_tree.get_children())
        if summary is None:
            self._sync_buttons()
            return

        moves = self.details.get(str(summary.path))
        if moves is None:
            try:
                moves = self._moves_of(summary.path)
            except (OSError, ValueError) as exc:
                self._say(f"这条记录读不出来：{exc}", error=True)
                moves = []
            self.details[str(summary.path)] = moves
        for index, (src, dst) in enumerate(moves):
            self.detail_tree.insert("", "end", iid=f"move{index}", values=(src, dst))
        self._sync_buttons()

    def _moves_of(self, path: Path) -> list[tuple[str, str]]:
        """把绝对路径折成相对位置，界面上不出现内部字段名。"""
        data = read_journal(path)
        rows: list[tuple[str, str]] = []
        for move in data.get("moves") or []:
            src, dst = Path(move["src"]), Path(move["dst"])
            try:
                dst_text = str(dst.parent.relative_to(self.folder)) or "."
            except (ValueError, TypeError):
                dst_text = str(dst.parent)
            rows.append((src.name, f"{dst_text} / {dst.name}"))
        return rows

    # ---------- 撤销 ----------

    def _sync_buttons(self) -> None:
        summary = self._selected()
        usable = summary is not None and not summary.undone and not self.app.busy
        self.undo_btn.state(["!disabled"] if usable else ["disabled"])

    def _say(self, text: str, error: bool = False) -> None:
        self.status_var.set(text)
        self.status_label.configure(foreground=self.app.palette["danger_fg" if error else "muted"])

    def undo_selected(self) -> None:
        summary = self._selected()
        if summary is None or summary.undone or self.app.busy:
            return
        when = _readable_time(summary.time)
        if not messagebox.askyesno(
            "撤销这一批",
            f"要撤销 {when} 的这批整理吗？\n"
            f"共 {summary.files} 个文件（{human_size(summary.size)}）会搬回原位置。\n\n"
            "落点已不存在或原位置已有同名文件时，那一个会被跳过。",
            parent=self,
        ):
            return

        self.app.busy = True
        self.undo_btn.state(["disabled"])
        self._say(f"正在还原 {summary.files} 个文件…")
        self._run_task(self, lambda: undo_journal(summary.path), self._on_undone, self._on_failed)

    def _on_undone(self, result) -> None:
        self.app.busy = False
        text = f"已还原 {result.restored} 个文件。"
        if result.errors:
            text += f" 有 {len(result.errors)} 个没能还原：{result.errors[0]}"
        index = self._selected_index()
        self.reload()
        # 撤销完仍然停在同一条记录上，别让明细凭空消失
        if 0 <= index < len(self.summaries):
            iid = f"batch{index}"
            self.batch_tree.selection_set(iid)
            self.batch_tree.focus(iid)
            self._on_select()
        self._say(text, error=bool(result.errors))
        # 主表格跟着刷新：文件回了根层，就该重新出现在待分类列表里
        self.app.scan()

    def _on_failed(self, exc: Exception) -> None:
        self.app.busy = False
        self._sync_buttons()
        self._say(f"还原失败：{exc}", error=True)
