"""整理记录对话框：无边框双栏，左批次右明细，可撤销任意一批。

窗口按需存在：打开时才读磁盘、关闭即销毁，主界面不常驻历史信息。
绘制一律走 ``m3widgets`` 的控件与 ``qtheme`` 的色板，不出现系统消息框。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import (
    QStyle,
    QAbstractItemView,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import qtheme
from .executor import JournalSummary, human_size, list_summaries, read_journal, undo_journal
from .m3widgets import M3Button, M3DialogHost, M3IconButton, track, ui_font

SIDEBAR_WIDTH = 240
LIST_ROW = 64
DETAIL_HEADERS = ("文件", "去向")


def _readable_time(text: str | None) -> str:
    if not text:
        return ""
    return text.replace("T", " ")[:16]


class BatchDelegate(QStyledItemDelegate):
    """批次行：时间一行、体积与状态一行；已撤销的降透明度。"""

    def __init__(self, palette: dict[str, str], parent=None):
        super().__init__(parent)
        self.map = palette
        self.base = palette["surface_container_low"]
        self.hover_row = -1

    def set_palette(self, palette: dict[str, str]) -> None:
        self.map = palette
        self.base = palette["surface_container_low"]

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(option.rect.width() if option.rect.width() > 0 else SIDEBAR_WIDTH, LIST_ROW)

    def paint(self, painter: QPainter, option, index) -> None:  # noqa: N802
        summary: JournalSummary = index.data(Qt.UserRole)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(option.rect).adjusted(4, 2, -4, -2)
        selected = bool(option.state & QStyle.State_Selected)
        hovered = index.row() == self.hover_row and not selected
        if selected:
            painter.setBrush(QColor(qtheme.state(self.base, self.map["primary"], 0.12)))
        elif hovered:
            painter.setBrush(
                QColor(qtheme.state(self.base, self.map["on_surface"], qtheme.STATE["hover"]))
            )
        else:
            painter.setBrush(Qt.NoBrush)
        painter.setPen(Qt.NoPen)
        if selected or hovered:
            painter.drawRoundedRect(rect, 8.0, 8.0)

        muted = self.map["on_surface_variant"]
        if summary.undone:
            muted = qtheme.state(self.base, self.map["on_surface_variant"], 0.5)
        text_role = self.map["on_surface"]
        if summary.undone:
            text_role = qtheme.state(self.base, self.map["on_surface"], 0.55)

        painter.setPen(QColor(text_role))
        painter.setFont(ui_font("body_large"))
        painter.drawText(
            rect.adjusted(12, 10, -12, 0),
            int(Qt.AlignLeft | Qt.AlignTop),
            _readable_time(summary.time),
        )

        meta = f"{summary.files} 个文件 · {human_size(summary.size)}"
        if summary.undone:
            meta += " · 已撤销"
        painter.setPen(QColor(muted))
        painter.setFont(ui_font("body_small"))
        metrics = QFontMetrics(ui_font("body_small"))
        painter.drawText(
            rect.adjusted(12, 30, -12, 0),
            int(Qt.AlignLeft | Qt.AlignTop),
            metrics.elidedText(meta, Qt.ElideRight, int(rect.width()) - 24),
        )
        painter.restore()


class _DragHeader(QWidget):
    """无边框窗口的拖动区：按住头部即可移动。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(64)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.LeftButton:
            return
        window = self.window()
        handle = window.windowHandle() if window is not None else None
        if handle is not None and hasattr(handle, "startSystemMove"):
            handle.startSystemMove()


class RecordsDialog(QDialog):
    def __init__(
        self, app, parent=None, palette: dict[str, str] | None = None
    ):
        super().__init__(parent)
        self.app = app
        self.folder = Path(app.current_root)
        self.summaries: list[JournalSummary] = []
        self.details: dict[str, list[tuple[str, str]]] = {}
        # 不再从主窗口的 palette 属性上偷：显式传入，不给就取当前主题（设计 D3）。
        self.palette = palette if palette is not None else qtheme.current_palette()

        self.setWindowTitle(f"整理记录 · {self.folder.name}")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(False)
        self.resize(880, 600)
        self._build()
        self.reload()

    # ---------- 结构 ----------

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(0)

        self.card = QFrame()
        self.card.setObjectName("recordsCard")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(32)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 96))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)

        body = QVBoxLayout(self.card)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        header = _DragHeader()
        header_row = QHBoxLayout(header)
        header_row.setContentsMargins(24, 8, 12, 8)
        header_row.setSpacing(8)
        title = QLabel("整理记录")
        title.setObjectName("titleLarge")
        header_row.addWidget(title)
        self.hint_label = QLabel("")
        self.hint_label.setObjectName("bodySmall")
        header_row.addWidget(self.hint_label, 0, Qt.AlignBottom)
        header_row.addStretch(1)
        close_btn = M3IconButton("close", "关闭记录")
        close_btn.clicked.connect(self.reject)
        header_row.addWidget(close_btn)
        body.addWidget(header)

        content = QHBoxLayout()
        content.setContentsMargins(16, 0, 16, 0)
        content.setSpacing(16)

        self.batch_list = QListWidget()
        self.batch_list.setObjectName("recordsList")
        self.batch_list.setFixedWidth(SIDEBAR_WIDTH)
        self.batch_list.setFrameShape(QFrame.NoFrame)
        self.batch_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.batch_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.batch_list.setItemDelegate(BatchDelegate(self.palette, self.batch_list))
        self.batch_list.setMouseTracking(True)
        self.batch_list.entered.connect(self._on_hover)
        self.batch_list.currentRowChanged.connect(lambda _r: self._on_select())
        content.addWidget(self.batch_list)

        right = QVBoxLayout()
        right.setSpacing(8)
        self.detail_title = QLabel("这一批都去了哪里")
        self.detail_title.setObjectName("bodyMedium")
        right.addWidget(self.detail_title)
        self.detail_table = QTableWidget(0, len(DETAIL_HEADERS))
        self.detail_table.setHorizontalHeaderLabels(DETAIL_HEADERS)
        for column in range(len(DETAIL_HEADERS)):
            self.detail_table.horizontalHeaderItem(column).setTextAlignment(
                int(Qt.AlignLeft | Qt.AlignVCenter)
            )
        self.detail_table.setFrameShape(QFrame.NoFrame)
        self.detail_table.setShowGrid(False)
        self.detail_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.detail_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.detail_table.verticalHeader().setVisible(False)
        self.detail_table.verticalHeader().setDefaultSectionSize(qtheme.METRICS["row"])
        header_view = self.detail_table.horizontalHeader()
        header_view.setHighlightSections(False)
        header_view.setFixedHeight(40)
        header_view.setSectionResizeMode(QHeaderView.Stretch)
        right.addWidget(self.detail_table, 1)
        content.addLayout(right, 1)
        body.addLayout(content, 1)

        foot = QHBoxLayout()
        foot.setContentsMargins(24, 8, 24, 20)
        foot.setSpacing(8)
        self.status_label = QLabel("")
        self.status_label.setObjectName("bodySmall")
        foot.addWidget(self.status_label, 1)
        self.undo_btn = M3Button("撤销这一批", "tonal")
        self.undo_btn.clicked.connect(self.undo_selected)
        foot.addWidget(self.undo_btn)
        self.close_btn = M3Button("关闭", "text")
        self.close_btn.clicked.connect(self.reject)
        foot.addWidget(self.close_btn)
        body.addLayout(foot)

        self.dialogs = M3DialogHost(self.card)
        # 这个窗口是独立顶层窗口，主窗口的 findChildren 看不到它；自己登记进来，
        # 主题切换时由组件层的登记表统一重刷（设计 D3）。
        track(self)
        self.set_palette(self.palette)
        self._sync_buttons()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)

    # ---------- 数据 ----------

    def _delegate(self) -> BatchDelegate:
        return self.batch_list.itemDelegate()

    def reload(self) -> None:
        self.summaries = list_summaries(self.folder)
        self.details.clear()
        self.batch_list.clear()
        for summary in self.summaries:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, summary)
            self.batch_list.addItem(item)
        if self.summaries:
            self.batch_list.setCurrentRow(0)
        undone = sum(1 for s in self.summaries if s.undone)
        if self.summaries:
            self.hint_label.setText(f"共 {len(self.summaries)} 批 · 已撤销 {undone} 批")
        else:
            self.hint_label.setText("这个文件夹还没有整理记录。")
            self.detail_table.setRowCount(0)
        self._sync_buttons()

    def _selected(self) -> JournalSummary | None:
        row = self.batch_list.currentRow()
        if 0 <= row < len(self.summaries):
            return self.summaries[row]
        return None

    def _on_hover(self, index) -> None:
        delegate = self._delegate()
        if delegate.hover_row != index.row():
            delegate.hover_row = index.row()
            self.batch_list.viewport().update()

    def _on_select(self) -> None:
        summary = self._selected()
        self.detail_table.setRowCount(0)
        if summary is not None:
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
        right = "可撤销" if usable else ("已撤销" if summary is not None and summary.undone else "")
        self.detail_title.setText(
            "这一批都去了哪里" + (f" · {right}" if right else "")
        )

    def _say(self, text: str, error: bool = False) -> None:
        self.status_label.setText(text)

    def undo_selected(self) -> None:
        summary = self._selected()
        if summary is None or summary.undone or self.app.busy:
            return
        detail = (
            f"要撤销 {_readable_time(summary.time)} 的这批整理吗？\n"
            f"共 {summary.files} 个文件（{human_size(summary.size)}）会搬回原位置。\n"
            "落点已不存在或原位置已有同名文件时，那一个会被跳过。"
        )
        if not self.dialogs.ask("撤销这一批", detail, "撤销", "取消", danger=True):
            return

        # 走主窗口的忙碌态：进度条、按钮禁用、表格一起跟着变。
        self.app._set_busy(True, f"正在还原 {summary.files} 个文件…")
        self._sync_buttons()
        self.app._run_task(lambda: undo_journal(summary.path), self._on_undone, self._on_failed)

    def _on_undone(self, result) -> None:
        self.app._set_busy(False)
        text = f"已还原 {result.restored} 个文件。"
        if result.errors:
            text += f" 有 {len(result.errors)} 个没能还原：{result.errors[0]}"
        self.reload()
        self._say(text, error=bool(result.errors))
        # 主表格跟着刷新：文件回了根层，就该重新出现在待分类列表里
        self.app.scan()

    def _on_failed(self, exc: Exception) -> None:
        self.app._set_busy(False)
        self._sync_buttons()
        self._say(f"还原失败：{exc}", error=True)

    def set_palette(self, palette: dict[str, str]) -> None:
        self.palette = dict(palette)
        self._delegate().set_palette(palette)
        # 撤销 / 关闭按钮与对话框宿主不随样式表变色，得自己把新色板递下去。
        for widget in (self.undo_btn, self.close_btn, self.dialogs):
            setter = getattr(widget, "set_palette", None)
            if setter is not None:
                setter(palette)
        self.batch_list.viewport().update()
