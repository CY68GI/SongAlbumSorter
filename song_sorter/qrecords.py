"""整理记录窗口（Qt 版）：按时间列出历史批次，选中一批看逐首去向，可撤销任意一批。

窗口按需存在：打开时才读磁盘、关闭即销毁，主界面不常驻历史信息。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .executor import JournalSummary, human_size, list_summaries, read_journal, undo_journal

BATCH_HEADERS = ("时间", "文件数", "体积", "状态")
DETAIL_HEADERS = ("文件", "去向")


def _readable_time(text: str | None) -> str:
    return text.replace("T", " ") if text else ""


class RecordsDialog(QDialog):
    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.folder = Path(app.current_root)
        self.summaries: list[JournalSummary] = []
        self.details: dict[str, list[tuple[str, str]]] = {}

        self.setWindowTitle(f"整理记录 · {self.folder.name}")
        self.resize(780, 540)
        self.setModal(False)
        self._build()
        self.reload()

        # 阴影只上浮层（对话框），不上表格行，避免卡顿。
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 80))
        self.setGraphicsEffect(shadow)

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        self.hint_label = QLabel("")
        self.hint_label.setObjectName("footerLabel")
        layout.addWidget(self.hint_label)

        # 批次列表
        self.batch_table = QTableWidget(0, len(BATCH_HEADERS))
        self.batch_table.setHorizontalHeaderLabels(BATCH_HEADERS)
        self.batch_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.batch_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.batch_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.batch_table.verticalHeader().setVisible(False)
        header = self.batch_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Interactive)
        for col, width in enumerate((190, 90, 110, 240)):
            self.batch_table.setColumnWidth(col, width)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        self.batch_table.itemSelectionChanged.connect(self._on_select)
        layout.addWidget(self.batch_table, stretch=2)

        layout.addWidget(QLabel("这一批都去了哪里"))
        self.detail_table = QTableWidget(0, len(DETAIL_HEADERS))
        self.detail_table.setHorizontalHeaderLabels(DETAIL_HEADERS)
        self.detail_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.detail_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.detail_table.verticalHeader().setVisible(False)
        dheader = self.detail_table.horizontalHeader()
        for col, width in enumerate((340, 380)):
            self.detail_table.setColumnWidth(col, width)
        dheader.setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.detail_table, stretch=3)

        # 底栏
        foot = QHBoxLayout()
        self.status_label = QLabel("")
        self.status_label.setObjectName("footerLabel")
        foot.addWidget(self.status_label, stretch=1)
        self.close_btn = QPushButton("关闭")
        self.close_btn.clicked.connect(self.accept)
        foot.addWidget(self.close_btn)
        self.undo_btn = QPushButton("撤销这一批")
        self.undo_btn.setObjectName("primaryButton")
        self.undo_btn.clicked.connect(self.undo_selected)
        foot.addWidget(self.undo_btn)
        layout.addLayout(foot)

        self._sync_buttons()

    # ---------- 数据 ----------

    def reload(self) -> None:
        self.summaries = list_summaries(self.folder)
        self.details.clear()
        self.batch_table.setRowCount(len(self.summaries))
        for row, summary in enumerate(self.summaries):
            state = f"已撤销 · {_readable_time(summary.undone_at)}" if summary.undone else "可撤销"
            values = (_readable_time(summary.time), str(summary.files), human_size(summary.size), state)
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col in (1, 2):
                    item.setTextAlignment(Qt.AlignCenter)
                if summary.undone:
                    item.setForeground(QColor(self.app.palette.get("on_surface_variant", "#888888")))
                self.batch_table.setItem(row, col, item)

        self.detail_table.setRowCount(0)
        undone = sum(1 for s in self.summaries if s.undone)
        if self.summaries:
            self.hint_label.setText(f"共 {len(self.summaries)} 批 · 已撤销 {undone} 批")
        else:
            self.hint_label.setText("这个文件夹还没有整理记录。")
        self._sync_buttons()

    def _selected_index(self) -> int:
        return self.batch_table.currentRow()

    def _selected(self) -> JournalSummary | None:
        index = self._selected_index()
        if 0 <= index < len(self.summaries):
            return self.summaries[index]
        return None

    def _on_select(self) -> None:
        summary = self._selected()
        self.detail_table.setRowCount(0)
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
        self.detail_table.setRowCount(len(moves))
        for row, (src, dst) in enumerate(moves):
            self.detail_table.setItem(row, 0, QTableWidgetItem(src))
            self.detail_table.setItem(row, 1, QTableWidgetItem(dst))
        self._sync_buttons()

    def _moves_of(self, path: Path) -> list[tuple[str, str]]:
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
        self.undo_btn.setEnabled(usable)

    def _say(self, text: str, error: bool = False) -> None:
        self.status_label.setText(text)

    def undo_selected(self) -> None:
        summary = self._selected()
        if summary is None or summary.undone or self.app.busy:
            return
        when = _readable_time(summary.time)
        detail = (
            f"要撤销 {when} 的这批整理吗？\n"
            f"共 {summary.files} 个文件（{human_size(summary.size)}）会搬回原位置。\n\n"
            "落点已不存在或原位置已有同名文件时，那一个会被跳过。"
        )
        if QMessageBox.question(self, "撤销这一批", detail, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return

        self.app.busy = True
        self._sync_buttons()
        self._say(f"正在还原 {summary.files} 个文件…")
        self.app._run_task(lambda: undo_journal(summary.path), self._on_undone, self._on_failed)

    def _on_undone(self, result) -> None:
        self.app.busy = False
        text = f"已还原 {result.restored} 个文件。"
        if result.errors:
            text += f" 有 {len(result.errors)} 个没能还原：{result.errors[0]}"
        self.reload()
        self._say(text, error=bool(result.errors))
        # 主表格跟着刷新：文件回了根层，就该重新出现在待分类列表里
        self.app.scan()

    def _on_failed(self, exc: Exception) -> None:
        self.app.busy = False
        self._sync_buttons()
        self._say(f"还原失败：{exc}", error=True)
